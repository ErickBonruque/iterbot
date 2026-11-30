import re
import uuid
from datetime import timedelta

import structlog
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.users.models import UserProfile
from apps.users.validators import normalize_ra
from infra.waha.protocols import EmailConfirmationDispatcher

logger = structlog.get_logger(__name__)


class EmailEmUsoError(Exception):
    """O e-mail @alunos já está vinculado a outro número de WhatsApp."""


TEST_ALIAS_FIRST_NUMBER = 100


def _test_alias_parts() -> tuple[str, str] | None:
    """(parte local, domínio) de ``STUDENT_TEST_ALIAS``, ou None se desligado."""
    alias = settings.STUDENT_TEST_ALIAS
    if not alias or "@" not in alias:
        return None
    local, domain = alias.split("@", 1)
    return local, domain


def is_student_test_alias(email: str | None) -> bool:
    """O e-mail digitado é o e-mail de teste único (``STUDENT_TEST_ALIAS``)."""
    return (
        bool(email)
        and _test_alias_parts() is not None
        and (email.strip().lower() == settings.STUDENT_TEST_ALIAS)
    )


def is_student_test_email(email: str | None) -> bool:
    """E-mail de aluno fictício aceito sem o link de confirmação.

    Vale para os listados em ``STUDENT_TEST_EMAILS`` e, com ``STUDENT_TEST_ALIAS``
    ligado, para as contas numeradas que o bot distribui a partir dele
    (``iterbot.teste100@...``). Nenhum e-mail é enviado a esses endereços;
    esvaziar as variáveis desliga o atalho.
    """
    if not email:
        return False
    normalized = email.strip().lower()
    if normalized in settings.STUDENT_TEST_EMAILS:
        return True
    parts = _test_alias_parts()
    if parts is None:
        return False
    local, domain = parts
    return re.fullmatch(rf"{re.escape(local)}\d+@{re.escape(domain)}", normalized) is not None


def student_test_email_q() -> Q:
    """Filtro de ``UserProfile`` equivalente a ``is_student_test_email``."""
    query = Q(email__in=settings.STUDENT_TEST_EMAILS)
    if (parts := _test_alias_parts()) is not None:
        local, domain = parts
        query |= Q(email__iregex=rf"^{re.escape(local)}[0-9]+@{re.escape(domain)}$")
    return query


def _allocate_test_email(existing: UserProfile | None) -> str:
    """Conta numerada para quem digitou o e-mail de teste único.

    O mesmo número de WhatsApp recebe de volta a conta que já tem; um número novo
    recebe a primeira livre a partir de ``TEST_ALIAS_FIRST_NUMBER``. As mensagens
    são processadas uma a uma pelo worker (concurrency=1), então dois alunos não
    disputam a mesma conta.
    """
    if existing and existing.email and is_student_test_email(existing.email):
        return existing.email.lower()
    local, domain = _test_alias_parts()  # type: ignore[misc]
    used = {
        e.lower()
        for e in UserProfile.objects.filter(email__istartswith=local).values_list(
            "email", flat=True
        )
    }
    number = TEST_ALIAS_FIRST_NUMBER
    while f"{local}{number}@{domain}" in used:
        number += 1
    return f"{local}{number}@{domain}"


class UTFPRAuthService:
    """Cadastro de aluno: RA + e-mail @alunos confirmado por link."""

    def __init__(self, email_dispatcher: EmailConfirmationDispatcher | None = None) -> None:
        self.email_dispatcher = email_dispatcher

    def link_user(self, phone_number: str, ra: str, email: str | None = None) -> UserProfile | None:
        """Vincula RA e e-mail @alunos ao número de telefone.

        Não há senha: a prova de que a pessoa é aluna é o link de confirmação
        enviado ao e-mail institucional. Se o usuário já foi verificado com o
        mesmo e-mail, autentica direto sem reenviar o link; caso contrário,
        gera novo token (o envio do e-mail fica a cargo de quem chama).
        """
        existing = UserProfile.objects.filter(phone_number=phone_number).first()
        if is_student_test_alias(email):
            email = _allocate_test_email(existing)
        normalized_email = email.lower() if email else None
        existing_email = existing.email.lower() if existing and existing.email else None
        normalized_ra = normalize_ra(ra)
        if normalized_ra is None:
            raise ValueError("RA fora do formato a1234567")
        # RA gravado antes da validação pode estar como "ra: a1234567".
        existing_ra = (
            normalize_ra(existing.ra) or existing.ra.strip().lower()
            if existing and existing.ra
            else None
        )

        already_verified_same_account = (
            existing is not None
            and existing.email_verified
            and normalized_email is not None
            and existing_email == normalized_email
            and (existing_ra is None or existing_ra == normalized_ra)
        )

        if already_verified_same_account:
            existing.ra = normalized_ra
            existing.is_authenticated_utfpr = True
            existing.save(update_fields=["ra", "is_authenticated_utfpr", "updated_at"])
            logger.info("user_relogged_in_without_email_verification", user_id=existing.id)
            return existing

        # E-mail é único: sem esta checagem o update_or_create estoura
        # IntegrityError quando outro número já usa o mesmo endereço.
        if (
            normalized_email
            and UserProfile.objects.filter(email__iexact=normalized_email)
            .exclude(phone_number=phone_number)
            .exists()
        ):
            raise EmailEmUsoError(normalized_email)

        if is_student_test_email(normalized_email):
            user, _created = UserProfile.objects.update_or_create(
                phone_number=phone_number,
                defaults={
                    "ra": normalized_ra,
                    "email": normalized_email,
                    "is_authenticated_utfpr": True,
                    "email_verified": True,
                    "email_confirmation_token": None,
                    "email_confirmation_sent_at": None,
                },
            )
            logger.info("student_test_email_linked", user_id=user.id)
            return user

        token = str(uuid.uuid4())
        user, _created = UserProfile.objects.update_or_create(
            phone_number=phone_number,
            defaults={
                "ra": normalized_ra,
                "email": email,
                "is_authenticated_utfpr": False,
                "email_verified": False,
                "email_confirmation_token": token,
                "email_confirmation_sent_at": timezone.now(),
            },
        )
        return user

    def confirm_email(self, token: str) -> UserProfile | None:
        """Confirm user email using the confirmation token."""
        try:
            user = UserProfile.objects.get(email_confirmation_token=token)
            if user.email_confirmation_sent_at:
                expiration = user.email_confirmation_sent_at + timedelta(hours=24)
                if timezone.now() > expiration:
                    logger.warning("email_confirmation_token_expired", user_id=user.id)
                    return None

            user.is_authenticated_utfpr = True
            user.email_verified = True
            user.email_confirmation_token = None
            user.save()

            logger.info("email_confirmed", user_id=user.id)
            return user
        except UserProfile.DoesNotExist:
            logger.warning("email_confirmation_token_invalid", token=token[:8])
            return None

    def resend_confirmation(self, phone_number: str) -> bool:
        """Reenvia e-mail de confirmação ao aluno.

        Curto-circuita se o usuário já está com `email_verified=True`. Sem esse
        gate, uma chamada acidental (race condition, admin tweak) regeneraria o
        token e sobrescreveria o ``email_confirmation_token=None`` deixado por
        ``confirm_email()``, reabrindo o fluxo de verificação para um aluno já
        autenticado. O dispatcher final ainda tem guard próprio, mas o token
        ficaria em estado inconsistente.
        """
        try:
            user = UserProfile.objects.get(phone_number=phone_number)
            if user.email_verified:
                logger.info("resend_confirmation_skipped_already_verified", user_id=user.id)
                return False

            token = str(uuid.uuid4())
            user.email_confirmation_token = token
            user.email_confirmation_sent_at = timezone.now()
            user.save(update_fields=["email_confirmation_token", "email_confirmation_sent_at"])

            if self.email_dispatcher is None:
                logger.warning("email_dispatcher_missing", user_id=user.id)
                return False

            self.email_dispatcher.dispatch_confirmation_email(user.id)
            return True
        except UserProfile.DoesNotExist:
            return False

    def logout(self, phone_number: str) -> bool:
        """Encerra a sessão do aluno preservando o vínculo já verificado.

        Mantém ``email``, ``email_verified`` e ``ra`` para
        permitir re-login sem nova verificação por e-mail. Apenas o flag
        ``is_authenticated_utfpr`` é desligado.
        """
        try:
            user = UserProfile.objects.get(phone_number=phone_number)
            user.is_authenticated_utfpr = False
            user.save(update_fields=["is_authenticated_utfpr", "updated_at"])
            return True
        except UserProfile.DoesNotExist:
            return False
