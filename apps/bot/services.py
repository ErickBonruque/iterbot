"""Refactored bot service using handler pattern and separation of concerns."""

import re
import time
from typing import ClassVar

import structlog
from django.conf import settings

from apps.bot.handlers import (
    ApplicationHandler,
    AuthenticationHandler,
    CompanyAuthHandler,
    ConsentOutcome,
    JobReviewHandler,
    JobSearchHandler,
    LocalJobsHandler,
    MenuHandler,
    PrivacyConsentHandler,
)
from apps.bot.messages import BOT_MESSAGES
from apps.bot.models import BotConfiguration, ConversationState, InteractionLog
from apps.bot.state_machine import (
    ROUTE_COMPANY,
    STATE_COMPANY_LOGIN_PASSWORD,
    STATE_COMPANY_ONBOARDING_SELECTION,
    STATE_IDLE,
    apply_state_transition,
    has_active_flow,
    is_waiting_confirmation,
    normalize_current_action,
    route_for_action,
)
from apps.bot.tasks import CeleryEmailConfirmationDispatcher
from apps.companies.company_auth_service import CompanyAuthService
from apps.users.models import UserProfile
from apps.users.services import UTFPRAuthService
from infra.waha.client import WahaClient
from infra.waha.protocols import (
    Authenticator,
    EmailConfirmationDispatcher,
    MessageSender,
)

logger = structlog.get_logger(__name__)

# Estados em que a próxima mensagem do usuário é um segredo (senha do portal da
# empresa). O conteúdo dela nunca vai para o InteractionLog.
SENSITIVE_INPUT_STATES = frozenset({STATE_COMPANY_LOGIN_PASSWORD})
SENSITIVE_INPUT_PLACEHOLDER = "[conteúdo sensível omitido]"


_KEYCAP = re.compile(r"[\ufe0f\u20e3]")
_NUMBERED_OPTION = re.compile(r"\W*(?:op[cç][aã]o\s*)?(\d{1,2})\W*", re.IGNORECASE)


def normalize_menu_input(text: str) -> str:
    """Lê "1️⃣", "1.", "*1*" e "opção 1" como "1", e "Cancelar!" como "cancelar".

    Só vale para roteamento: textos livres (mini-perfil, senha da empresa) seguem
    pelo texto original.
    """
    plain = _KEYCAP.sub("", text).strip()
    if match := _NUMBERED_OPTION.fullmatch(plain):
        return match.group(1)
    return plain.strip(" .!?*") or plain


class BotService:
    """Orchestrates bot conversation flow using specialized handlers."""

    def __init__(
        self,
        auth_service: Authenticator | None = None,
        waha_client: MessageSender | None = None,
        email_dispatcher: EmailConfirmationDispatcher | None = None,
    ) -> None:
        waha_settings = BotConfiguration.get_active()
        self.email_dispatcher = email_dispatcher or CeleryEmailConfirmationDispatcher()
        self.auth_service = auth_service or UTFPRAuthService(email_dispatcher=self.email_dispatcher)
        self.company_auth_service = CompanyAuthService()
        self.waha_client = waha_client or WahaClient(settings=waha_settings)

        self.auth_handler = AuthenticationHandler(
            self.waha_client,
            self.auth_service,
            self.email_dispatcher,
        )
        self.company_auth_handler = CompanyAuthHandler(
            self.waha_client,
            self.company_auth_service,
            self.email_dispatcher,
        )
        self.job_handler = JobSearchHandler(self.waha_client)
        self.menu_handler = MenuHandler(self.waha_client)
        self.privacy_handler = PrivacyConsentHandler(self.waha_client)
        self.review_handler = JobReviewHandler(self.waha_client)
        self.application_handler = ApplicationHandler(self.waha_client)
        self.local_jobs_handler = LocalJobsHandler(
            self.waha_client, application_handler=self.application_handler
        )

    def process_message(self, chat_id: str, message: str, from_me: bool) -> None:
        if from_me:
            return

        if not message or not message.strip():
            return

        raw_text = message.strip()
        text = normalize_menu_input(raw_text.lower())
        start = time.time()

        try:
            user = UserProfile.objects.select_related("company").get(phone_number=chat_id)
        except UserProfile.DoesNotExist:
            user = UserProfile.objects.create(phone_number=chat_id)
            logger.info("new_user_created", chat_id=chat_id)

        conversation_state = self._get_conversation_state(user)
        if normalize_current_action(conversation_state.current_action) in SENSITIVE_INPUT_STATES:
            self._log_received(user, SENSITIVE_INPUT_PLACEHOLDER)
        else:
            self._log_received(user, message)

        try:
            self._dispatch(user, chat_id, text, conversation_state, raw_text=raw_text)

            from apps.bot.models.bot_action_log import BotActionLog

            BotActionLog.objects.create(
                # user.pk vira None quando quem recusou a privacidade é apagado.
                user=user if user.pk else None,
                action_type="MENU",
                status="SUCCESS",
                duration_ms=int((time.time() - start) * 1000),
            )
        except Exception as e:
            from apps.bot.models.bot_action_log import BotActionLog

            BotActionLog.objects.create(
                user=user if user.pk else None,
                action_type="MENU",
                status="ERROR",
                error_type="EXCEPTION",
                error_message=str(e),
                duration_ms=int((time.time() - start) * 1000),
            )
            logger.error("process_message_exception", chat_id=chat_id, error=str(e), exc_info=True)
            raise

    _GREETINGS = frozenset(
        {
            "menu",
            "inicio",
            "início",
            "start",
            "começar",
            "oi",
            "ola",
            "olá",
            "bom dia",
            "boa tarde",
            "boa noite",
        }
    )

    def _dispatch(
        self,
        user: UserProfile,
        chat_id: str,
        text: str,
        conversation_state: ConversationState,
        raw_text: str | None = None,
    ) -> None:
        # Portão LGPD: nada acontece antes do aceite do texto de privacidade.
        if self.privacy_handler.needs_consent(user):
            outcome = self.privacy_handler.process(user, chat_id, text)
            if outcome is ConsentOutcome.ACCEPTED:
                self.menu_handler.send_menu(user, chat_id)
            return

        if self._is_greeting(text, conversation_state):
            self._reset_state(user)
            self.menu_handler.send_menu(user, chat_id)
        elif text in self._ALIAS_WEEKLY_REVIEW:
            self._set_weekly_review_opt_out(user, chat_id, opt_out=self._ALIAS_WEEKLY_REVIEW[text])
        elif text in {"cancelar", "voltar"}:
            self._reset_state(user)
            self.waha_client.send_message(
                chat_id,
                self.auth_handler.resolve_message(
                    "system.action_cancelled",
                    BOT_MESSAGES.system.action_cancelled.text,
                ),
            )
            self.menu_handler.send_menu(user, chat_id)
        elif text == "sair":
            self._handle_sair(user, chat_id)
        elif text == "aluno":
            self._handle_switch_to_student(user, chat_id)
        elif is_waiting_confirmation(conversation_state.current_action):
            self.auth_handler.handle_login_waiting_confirmation(user, chat_id, text)
        elif has_active_flow(conversation_state.current_action) and self._handle_pending_action(
            user, chat_id, text, raw_text=raw_text
        ):
            pass
        else:
            self._handle_main_menu_command(user, chat_id, text)

    def _is_greeting(self, text: str, conversation_state: ConversationState) -> bool:
        """Saudação isolada ("Oi!") ou, fora de um fluxo, no começo da frase."""
        words = " ".join(re.sub(r"[^\w\s]", " ", text).split())
        if words in self._GREETINGS:
            return True
        if has_active_flow(conversation_state.current_action):
            return False
        return any(words.startswith(f"{greeting} ") for greeting in self._GREETINGS)

    # palavra → opt_out ("parar" desliga o resumo semanal, "retomar" religa)
    _ALIAS_WEEKLY_REVIEW: ClassVar[dict[str, bool]] = {
        "parar": True,
        "parar resumo": True,
        "parar avisos": True,
        "retomar": False,
        "retomar resumo": False,
        "voltar a receber": False,
    }
    _ALIAS_FEEDBACK = frozenset({"opinião", "opiniao", "feedback"})
    _ALIAS_LOGIN = frozenset({"cadastrar", "login", "entrar"})
    _ALIAS_COMPANY = frozenset({"empresa", "sou empresa", "cadastrar vaga", "publicar vaga"})
    _ALIAS_LOGOUT = frozenset({"logout", "deslogar", "sair da conta"})
    _ALIAS_SEARCH = frozenset({"vagas", "buscar", "cursos"})
    _ALIAS_REVIEW = frozenset({"review", "vagas da semana"})
    _ALIAS_CHANGE_COURSE = frozenset({"trocar curso", "mudar curso", "alterar curso"})
    _ALIAS_LOCAL_JOBS = frozenset({"minhas vagas", "vagas do curso", "vagas do meu curso"})

    def _set_weekly_review_opt_out(self, user: UserProfile, chat_id: str, *, opt_out: bool) -> None:
        """'parar' / 'retomar': liga/desliga o resumo semanal (revogação simples, LGPD)."""
        user.weekly_review_opt_out = opt_out
        user.save(update_fields=["weekly_review_opt_out", "updated_at"])
        template = (
            BOT_MESSAGES.menu.weekly_review_opt_out
            if opt_out
            else BOT_MESSAGES.menu.weekly_review_opt_in
        )
        self.waha_client.send_message(
            chat_id, self.menu_handler.resolve_message(template.key, template.text)
        )
        logger.info("weekly_review_opt_out_changed", user_id=user.id, opt_out=opt_out)

    def _send_feedback_link(self, chat_id: str) -> None:
        """'opinião': link do formulário de opinião (FEEDBACK_FORM_URL)."""
        url = settings.FEEDBACK_FORM_URL
        template = (
            BOT_MESSAGES.menu.feedback_link if url else BOT_MESSAGES.menu.feedback_unavailable
        )
        self.waha_client.send_message(
            chat_id,
            self.menu_handler.resolve_message(template.key, template.text, feedback_url=url),
        )

    def _handle_sair(self, user: UserProfile, chat_id: str) -> None:
        """'sair' desloga a sessão ativa: empresa tem prioridade, depois aluno."""
        fresh = UserProfile.objects.select_related("company").get(pk=user.pk)
        if fresh.is_company_authenticated:
            self.company_auth_service.logout_company(chat_id)
            self.waha_client.send_message(
                chat_id,
                self.menu_handler.resolve_message(
                    BOT_MESSAGES.menu.company_logout_success.key,
                    BOT_MESSAGES.menu.company_logout_success.text,
                ),
            )
            self._reset_state(user)
            self.menu_handler.send_menu(user, chat_id)
        elif fresh.is_authenticated_utfpr:
            self.auth_handler.handle_logout(user, chat_id)
        else:
            self._reset_state(user)
            self.menu_handler.send_menu(user, chat_id)

    def _handle_switch_to_student(self, user: UserProfile, chat_id: str) -> None:
        """Switch explícito para modo aluno (útil quando os dois modos estão ativos)."""
        fresh = UserProfile.objects.get(pk=user.pk)
        if fresh.is_authenticated_utfpr:
            # Temporariamente desloga empresa para exibir menu de aluno.
            if fresh.is_company_authenticated:
                self.company_auth_service.logout_company(chat_id)
            self._reset_state(user)
            # Recarrega user para send_menu pegar is_company_authenticated=False.
            user_reloaded = UserProfile.objects.select_related("company").get(pk=user.pk)
            self.menu_handler.send_menu(user_reloaded, chat_id)
        else:
            self.menu_handler.send_unknown_command(user, chat_id)

    def _handle_main_menu_command(self, user: UserProfile, chat_id: str, text: str) -> None:
        if self._handle_text_alias(user, chat_id, text):
            return

        fresh = UserProfile.objects.select_related("company").get(pk=user.pk)

        if fresh.is_company_authenticated:
            handled = self._handle_numeric_company(fresh, chat_id, text)
        elif fresh.is_authenticated_utfpr:
            handled = self._handle_numeric_authenticated(fresh, chat_id, text)
        else:
            handled = self._handle_numeric_unauthenticated(fresh, chat_id, text)

        if not handled:
            self.menu_handler.send_unknown_command(user, chat_id)

    def _handle_text_alias(self, user: UserProfile, chat_id: str, text: str) -> bool:
        if text in self._ALIAS_FEEDBACK:
            self._send_feedback_link(chat_id)
            return True
        if text in self._ALIAS_LOGIN:
            self.auth_handler.start_login_flow(user, chat_id)
            return True
        if text in self._ALIAS_COMPANY:
            self._start_company_onboarding(user, chat_id)
            return True
        if text in self._ALIAS_LOGOUT:
            self._handle_sair(user, chat_id)
            return True
        if text in self._ALIAS_SEARCH:
            self.job_handler.start_course_selection(user, chat_id)
            return True
        if text in self._ALIAS_REVIEW:
            self.review_handler.send_review(user, chat_id)
            return True
        if text in self._ALIAS_LOCAL_JOBS:
            self.local_jobs_handler.send_local_jobs_list(user, chat_id)
            return True
        if text in self._ALIAS_CHANGE_COURSE:
            self.job_handler.start_course_change(user, chat_id)
            return True
        return False

    def _handle_numeric_company(self, user: UserProfile, chat_id: str, text: str) -> bool:
        """Menu empresa autenticada: 1=Vagas | 2=Portal | 3=Nova vaga | 0=Sair."""
        if text == "1":
            self.menu_handler.send_company_jobs(user, chat_id)
            return True
        if text == "2":
            self.menu_handler.send_company_portal_link(user, chat_id, settings.PORTAL_BASE_URL)
            return True
        if text == "3":
            self.menu_handler.send_company_new_job_link(user, chat_id, settings.PORTAL_BASE_URL)
            return True
        if text == "0":
            self._handle_sair(user, chat_id)
            return True
        return False

    def _handle_numeric_authenticated(self, user: UserProfile, chat_id: str, text: str) -> bool:
        # Menu autenticado: 1=Buscar | 2=Review | 3=Vagas do meu curso | 4=Logout |
        # 5=Trocar Curso | 6=Empresa (se vinculada)
        if text == "1":
            self.job_handler.start_course_selection(user, chat_id)
            return True
        if text == "2":
            self.review_handler.send_review(user, chat_id)
            return True
        if text == "3":
            self.local_jobs_handler.send_local_jobs_list(user, chat_id)
            return True
        if text == "4":
            self.auth_handler.handle_logout(user, chat_id)
            return True
        if text == "5":
            self.job_handler.start_course_change(user, chat_id)
            return True
        if text == "6" and user.company is not None:
            # Switch para modo empresa (re-autentica empresa sem e-mail)
            self.company_auth_service.reauth_company(user.phone_number)
            self._reset_state(user)
            user_reloaded = UserProfile.objects.select_related("company").get(pk=user.pk)
            company_name = user_reloaded.company.nome if user_reloaded.company else "Empresa"
            self.waha_client.send_message(
                chat_id,
                self.menu_handler.resolve_message(
                    BOT_MESSAGES.menu.company_reauth_success.key,
                    BOT_MESSAGES.menu.company_reauth_success.text,
                    company_name=company_name,
                ),
            )
            self.menu_handler.send_menu(user_reloaded, chat_id)
            return True
        return False

    def _handle_numeric_unauthenticated(self, user: UserProfile, chat_id: str, text: str) -> bool:
        # Menu não autenticado: 1=Cadastro/Login de aluno | 2=Cadastro/Login de empresa
        if text == "1":
            self.auth_handler.start_login_flow(user, chat_id)
            return True
        if text == "2":
            self._start_company_onboarding(user, chat_id)
            return True
        return False

    def _start_company_onboarding(self, user: UserProfile, chat_id: str) -> None:
        fresh = UserProfile.objects.select_related("company").get(pk=user.pk)

        # Já autenticado → mostra menu empresa diretamente.
        if fresh.is_company_authenticated:
            self._reset_state(user)
            self.menu_handler.send_menu(fresh, chat_id)
            return

        # Empresa vinculada mas sessão encerrada → exige email + senha novamente.
        if fresh.company is not None:
            self.company_auth_handler.start_company_login_flow(user, chat_id)
            return

        # Primeiro acesso → fluxo de onboarding (criar conta ou entrar).
        conversation_state = self._get_conversation_state(user)
        apply_state_transition(
            conversation_state=conversation_state,
            next_state=STATE_COMPANY_ONBOARDING_SELECTION,
            clear_flow_data=True,
        )
        self.menu_handler.send_company_onboarding_menu(user, chat_id)

    def _handle_pending_action(
        self, user: UserProfile, chat_id: str, text: str, raw_text: str | None = None
    ) -> bool:
        for handler in (
            self.auth_handler,
            self.company_auth_handler,
            self.job_handler,
            self.local_jobs_handler,
        ):
            # Senha da empresa diferencia maiúsculas: vai o texto como foi digitado.
            typed = (raw_text or text) if handler is self.company_auth_handler else text
            if handler.handle(user, chat_id, typed):
                return True

        # ApplicationHandler recebe o texto original (sem lower) para preservar
        # a grafia dos campos livres do mini-perfil (skills, período, link).
        if self.application_handler.handle(user, chat_id, text, raw_text=raw_text):
            return True

        return self._handle_company_onboarding_selection(user, chat_id, text)

    def _handle_company_onboarding_selection(
        self, user: UserProfile, chat_id: str, text: str
    ) -> bool:
        conversation_state = self._get_conversation_state(user)
        if route_for_action(conversation_state.current_action) != ROUTE_COMPANY:
            return False
        if normalize_current_action(conversation_state.current_action) != (
            STATE_COMPANY_ONBOARDING_SELECTION
        ):
            return False

        if text == "1":
            sent = self.menu_handler.send_company_onboarding_signup_link(
                user, chat_id, settings.PORTAL_BASE_URL
            )
            if not sent:
                self.waha_client.send_message(
                    chat_id,
                    self.auth_handler.resolve_message(
                        "system.portal_unavailable",
                        BOT_MESSAGES.system.portal_unavailable.text,
                    ),
                )
            self._reset_state(user)
            return True

        if text == "2":
            self.company_auth_handler.start_company_login_flow(user, chat_id)
            return True

        self.menu_handler.send_company_onboarding_menu(user, chat_id)
        return True

    def _reset_state(self, user: UserProfile) -> None:
        conversation_state = self._get_conversation_state(user)
        apply_state_transition(
            conversation_state=conversation_state,
            next_state=STATE_IDLE,
            clear_flow_data=True,
        )

    def _get_conversation_state(self, user: UserProfile) -> ConversationState:
        conversation_state, _ = ConversationState.objects.get_or_create(user=user)
        return conversation_state

    def _session_name(self) -> str:
        settings_obj = getattr(self.waha_client, "settings", None)
        return getattr(settings_obj, "session_name", "unknown")

    def _log_received(self, user: UserProfile, message: str) -> None:
        try:
            InteractionLog.objects.create(
                user=user,
                message_content=message,
                message_type="RECEIVED",
                session_id=self._session_name(),
            )
        except Exception as e:
            logger.error(
                "failed_to_log_received_message",
                user_id=user.id,
                error=str(e),
            )
