from dataclasses import fields

from django.db import models

from apps.bot.messages import BOT_MESSAGES, MessageTemplate
from apps.core.models import TimeStampedModel


def _registry_keys() -> list[str]:
    keys = []
    for group_field in fields(BOT_MESSAGES):
        group = getattr(BOT_MESSAGES, group_field.name)
        for f in fields(group):
            template = getattr(group, f.name)
            if isinstance(template, MessageTemplate):
                keys.append(template.key)
    return keys


def _auto_label(key: str) -> str:
    namespace, _, name = key.partition(".")
    return f"{namespace.replace('_', ' ').capitalize()}: {name.replace('_', ' ')}"


def _with_registry_keys(choices: tuple) -> tuple:
    labeled = {key for key, _label in choices}
    return choices + tuple(
        (key, _auto_label(key)) for key in _registry_keys() if key not in labeled
    )


class BotMessage(TimeStampedModel):
    """Mensagens configuráveis do bot."""

    KEY_CHOICES = (
        ("welcome", "Boas-vindas / Menu (legado)"),
        ("login_prompt", "Solicitar Login (legado)"),
        ("login_prompt_ra", "Solicitar RA (legado)"),
        ("login_prompt_email", "Solicitar Email (legado)"),
        ("login_success", "Login com Sucesso (legado)"),
        ("logout_success", "Logout com Sucesso (legado)"),
        ("course_selection", "Seleção de Curso (legado)"),
        ("term_selection", "Seleção de Termo (legado)"),
        ("no_results", "Sem Resultados (legado)"),
        ("unknown_command", "Comando Desconhecido (legado)"),
        ("error_generic", "Erro Genérico (legado)"),
        ("auth.login_already_registered", "Auth: já cadastrado"),
        ("auth.login_prompt_ra", "Auth: solicitar RA"),
        ("auth.login_ra_invalid", "Auth: RA inválido"),
        ("auth.login_ra_is_email", "Auth: e-mail digitado no passo do RA"),
        ("auth.login_prompt_email", "Auth: solicitar e-mail"),
        ("auth.login_flow_error", "Auth: erro de fluxo"),
        ("auth.login_email_invalid", "Auth: e-mail inválido"),
        ("auth.login_waiting_confirmation", "Auth: aguardando confirmação"),
        ("auth.login_resend_success", "Auth: reenvio sucesso"),
        ("auth.login_resend_error", "Auth: reenvio erro"),
        ("auth.login_waiting_status", "Auth: status confirmação"),
        ("auth.logout_success", "Auth: logout sucesso"),
        ("auth.privacy_consent", "Privacidade: texto de consentimento (LGPD)"),
        ("auth.privacy_consent_accepted", "Privacidade: aceite registrado"),
        ("auth.privacy_consent_declined", "Privacidade: recusa"),
        ("menu.weekly_review_opt_out", "Resumo semanal: parar"),
        ("menu.weekly_review_opt_in", "Resumo semanal: retomar"),
        ("menu.main_authenticated", "Menu: principal autenticado"),
        ("menu.main_unauthenticated", "Menu: principal não autenticado"),
        ("menu.company_onboarding_menu", "Menu: onboarding empresas"),
        ("menu.company_onboarding_signup", "Menu: cadastro empresa"),
        ("menu.company_onboarding_publish", "Menu: publicar vaga"),
        ("menu.unknown_command", "Menu: comando desconhecido"),
        ("search.auth_required", "Busca: autenticação necessária"),
        ("search.no_courses", "Busca: sem cursos"),
        ("search.selection_intro", "Busca: seleção de curso"),
        ("search.invalid_course_non_numeric", "Busca: curso não numérico"),
        ("search.invalid_course_number", "Busca: curso inválido"),
        ("search.missing_course", "Busca: curso ausente"),
        ("search.no_terms_for_course", "Busca: curso sem termos"),
        ("search.term_selection_intro", "Busca: seleção de termo"),
        ("search.invalid_term_non_numeric", "Busca: termo não numérico"),
        ("search.invalid_term_number", "Busca: termo inválido"),
        ("search.searching_jobs", "Busca: buscando vagas"),
        ("search.no_jobs", "Busca: sem vagas"),
        ("search.results_header", "Busca: cabeçalho de resultados"),
        ("review.missing_course", "Review: curso ausente"),
        ("review.searching_review", "Review: buscando review"),
        ("review.review_error", "Review: erro ao buscar"),
        ("review.no_jobs", "Review: sem vagas"),
        ("review.weekly_header", "Review: cabeçalho semanal"),
        ("review.weekly_summary", "Review: resumo semanal"),
        ("review.weekly_footer", "Review: rodapé semanal"),
        ("review.weekly_local_header", "Review: cabeçalho semanal (local)"),
        ("review.weekly_local_summary", "Review: resumo semanal (local)"),
        ("review.weekly_no_local_jobs", "Review: aviso sem vagas locais"),
        ("local_jobs.no_course", "Vagas do curso: sem curso definido"),
        ("local_jobs.list_intro", "Vagas do curso: lista"),
        ("local_jobs.empty", "Vagas do curso: lista vazia"),
        ("local_jobs.invalid_selection", "Vagas do curso: seleção inválida"),
        ("local_jobs.job_unavailable", "Vagas do curso: vaga indisponível"),
        ("local_jobs.detail", "Vagas do curso: detalhe da vaga"),
        ("local_jobs.apply_coming_soon", "Vagas do curso: candidatura em breve"),
        ("application.already_applied", "Candidatura: já candidatado"),
        ("application.prompt_periodo", "Candidatura: perguntar período"),
        ("application.prompt_skills", "Candidatura: perguntar skills"),
        ("application.prompt_link", "Candidatura: perguntar link"),
        ("application.invalid_field", "Candidatura: campo inválido"),
        ("application.invalid_link", "Candidatura: link inválido"),
        ("application.confirm", "Candidatura: confirmação"),
        ("application.success", "Candidatura: sucesso"),
        ("application.error", "Candidatura: erro"),
        ("application.job_unavailable", "Candidatura: vaga indisponível"),
        ("system.action_cancelled", "Sistema: ação cancelada"),
        ("system.portal_unavailable", "Sistema: portal indisponível"),
        ("system.webhook_error", "Sistema: erro webhook"),
        ("system.processing_error", "Sistema: falha ao processar mensagem"),
        ("system.method_not_allowed", "Sistema: método não permitido"),
        ("tasks.alert_subject_offline", "Tasks: assunto alerta offline"),
        ("tasks.alert_offline_intro", "Tasks: introdução alerta"),
        ("tasks.alert_status_line", "Tasks: linha de status"),
        ("tasks.alert_error_line", "Tasks: linha de erro"),
        ("tasks.alert_reconnect_line", "Tasks: linha de reconexão"),
        ("tasks.confirm_email_subject", "Tasks: assunto confirmação"),
        ("tasks.confirm_email_greeting", "Tasks: saudação confirmação"),
    )
    # Toda mensagem do registro (apps/bot/messages.py) fica editável no admin,
    # mesmo sem rótulo escrito à mão acima.
    KEY_CHOICES = _with_registry_keys(KEY_CHOICES)

    key = models.CharField(
        max_length=50,
        choices=KEY_CHOICES,
        unique=True,
        help_text="Chave identificadora da mensagem",
    )
    text = models.TextField(
        help_text="Conteúdo da mensagem. Use {variaveis} para interpolação se necessário."
    )
    description = models.CharField(
        max_length=255, blank=True, help_text="Descrição do uso desta mensagem"
    )

    class Meta:
        verbose_name = "Mensagem do Bot"
        verbose_name_plural = "Mensagens do Bot"
        ordering = ["key"]

    def __str__(self):
        return f"{self.get_key_display()}"
