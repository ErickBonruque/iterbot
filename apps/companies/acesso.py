"""Acesso ao portal para empresas cadastradas pela UTFPR no admin.

Quem cadastra a empresa no admin (PRAE, equipe) não define senha: o sistema
cria o login com o e-mail da empresa, já verificado, e manda a ela um link para
criar a senha. O link é o mesmo do "Esqueci a senha" do allauth e vale por
``PASSWORD_RESET_TIMEOUT`` (3 dias); depois disso, reenviar pelo admin ou usar
"Esqueci a senha" na tela de entrada.
"""

from dataclasses import dataclass

import structlog
from allauth.account.adapter import get_adapter
from allauth.account.forms import default_token_generator
from allauth.account.models import EmailAddress
from allauth.account.utils import user_pk_to_url_str
from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.urls import reverse

from apps.core.portal_links import build_portal_url
from apps.jobs.models import Company
from apps.users.models import UserProfile

logger = structlog.get_logger(__name__)

TEMPLATE_EMAIL = "companies/email/acesso"


class AcessoEmpresaError(Exception):
    """O e-mail da empresa não pode virar login (já usado por outra conta)."""


@dataclass
class AcessoEnviado:
    link: str
    email_enviado: bool


def conflito_de_email(email: str) -> str | None:
    """Motivo pelo qual ``email`` não pode virar um login novo de empresa; None se pode.

    Nunca reaproveitamos uma conta que já existe: ligar a empresa a ela e mandar o
    link de senha entregaria a conta de outra pessoa a quem recebe o link.
    """
    if User.objects.filter(email__iexact=email).exists():
        return (
            "Este e-mail já tem uma conta no IterBot (empresa, equipe ou aluno). "
            "Use outro e-mail; se a empresa já tem login, ela entra pelo portal."
        )
    # O signal de User cria um perfil com o mesmo e-mail, que é único entre perfis.
    if UserProfile.objects.filter(email__iexact=email).exists():
        return "Este e-mail já está cadastrado como aluno no bot."
    return None


@transaction.atomic
def garantir_login(company: Company) -> User:
    """Login do portal ainda sem senha para ``company``: cria um novo ou devolve o vinculado.

    Só serve para o primeiro acesso. Se a empresa já criou a senha (ou se cadastrou
    sozinha pelo portal), recusa: quem esqueceu usa "Esqueci a senha", que prova
    que a pessoa tem acesso à caixa de e-mail.
    """
    if company.user_id is None:
        motivo = conflito_de_email(company.email)
        if motivo:
            raise AcessoEmpresaError(motivo)
        user = User(username=company.email, email=company.email)
        user.set_unusable_password()
        user.save()
        company.user = user
        company.save(update_fields=["user", "updated_at"])
    user = company.user
    if user.is_staff or user.is_superuser:
        raise AcessoEmpresaError("O login desta empresa é uma conta da equipe.")
    if user.has_usable_password():
        raise AcessoEmpresaError(
            'A empresa já tem senha. Se esqueceu, ela usa "Esqueci a senha" na tela de entrada.'
        )
    # Conta criada pela UTFPR, ainda sem senha: o link vai ao e-mail da empresa e
    # dispensa a confirmação do allauth.
    EmailAddress.objects.update_or_create(
        user=user,
        email__iexact=user.email,
        defaults={"email": user.email, "verified": True, "primary": True},
    )
    return user


def enviar_acesso(company: Company, request=None) -> AcessoEnviado:
    """Manda à empresa o e-mail com o link para criar a senha (só no primeiro acesso)."""
    user = garantir_login(company)
    key = default_token_generator.make_token(user)
    path = reverse(
        "account_reset_password_from_key",
        kwargs={"uidb36": user_pk_to_url_str(user), "key": key},
    )
    link = build_portal_url(settings.PORTAL_BASE_URL, path)
    login_url = build_portal_url(settings.PORTAL_BASE_URL, reverse("companies:login"))
    if link is None and request is not None:
        link = request.build_absolute_uri(path)
        login_url = request.build_absolute_uri(reverse("companies:login"))
    context = {"user": user, "company": company, "link": link, "login_url": login_url, "key": key}
    result = get_adapter(request).send_mail(TEMPLATE_EMAIL, user.email, context)
    enviado = isinstance(result, dict) and result.get("status") == "sent"
    logger.info("company_access_sent", company_id=company.pk, email_sent=enviado)
    return AcessoEnviado(link=link or path, email_enviado=enviado)
