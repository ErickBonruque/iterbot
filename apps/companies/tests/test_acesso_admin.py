"""Empresa cadastrada pela UTFPR no admin: login criado e link para a empresa criar a senha."""

import re
from unittest.mock import patch

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth.models import User

from apps.companies.acesso import AcessoEmpresaError, enviar_acesso
from apps.jobs.models import Company, CompanyStatus
from apps.users.models import UserProfile

DADOS = {
    "nome": "Empresa TESTE Admin",
    "cnpj": "11.222.333/0001-81",
    "email": "rh@empresa-teste.example",
    "telefone": "(45) 99999-0000",
    "endereco": "",
    "descricao": "",
    "contato_nome": "Fulana",
    "contato_cargo": "RH",
    "status": CompanyStatus.APPROVED,
}


ENVIADOS: list[tuple[str, str]] = []


@pytest.fixture(autouse=True)
def _email_em_memoria(settings):
    """Guarda (destinatário, corpo) de cada e-mail no lugar de mandar."""
    settings.PORTAL_BASE_URL = "https://gosh.example"
    ENVIADOS.clear()

    def enviar(**kwargs):
        ENVIADOS.append((kwargs["recipient_list"][0], kwargs["message"]))
        return {"status": "sent"}

    with patch("apps.users.adapters.send_transactional_email", side_effect=enviar):
        yield


@pytest.fixture
def staff_client(client, db):
    user = User.objects.create_superuser("chefe", "chefe@iterbot.local", "x")
    client.force_login(user)
    return client


@pytest.mark.django_db
class TestCadastrarEmpresaPeloAdmin:
    def test_formulario_novo_ja_vem_aprovado_e_sem_campo_de_login(self, staff_client):
        response = staff_client.get("/admin/jobs/company/add/")

        assert response.status_code == 200
        form = response.context["adminform"].form
        assert form.initial["status"] == CompanyStatus.APPROVED
        assert "user" not in form.fields

    def test_salvar_cria_login_verificado_e_manda_link(self, staff_client):
        with patch("apps.users.adapters.send_transactional_email") as send:
            send.return_value = {"status": "sent"}
            response = staff_client.post("/admin/jobs/company/add/", DADOS, follow=True)

        company = Company.objects.get(cnpj__contains="11")
        assert company.status == CompanyStatus.APPROVED
        assert company.user.email == DADOS["email"]
        assert not company.user.has_usable_password()
        assert EmailAddress.objects.filter(
            user=company.user, email=DADOS["email"], verified=True, primary=True
        ).exists()
        send.assert_called_once()
        kwargs = send.call_args.kwargs
        assert kwargs["recipient_list"] == [DADOS["email"]]
        assert "https://gosh.example/accounts/password/reset/key/" in kwargs["message"]
        mensagens = [str(m) for m in response.context["messages"]]
        assert any("link para criar a senha enviado" in m for m in mensagens)

    def test_email_que_ja_e_login_de_outra_empresa_e_barrado(self, staff_client):
        outro = User.objects.create_user("x", DADOS["email"], "x")
        Company.objects.create(
            user=outro, nome="Outra", cnpj="45.678.912/0001-55", email=DADOS["email"]
        )

        response = staff_client.post("/admin/jobs/company/add/", DADOS)

        assert response.status_code == 200
        assert "já tem uma conta no IterBot" in response.content.decode()
        assert not Company.objects.filter(cnpj__contains="11").exists()

    def test_falha_no_email_ainda_mostra_o_link(self, staff_client):
        with patch("apps.users.adapters.send_transactional_email") as send:
            send.return_value = {"status": "error"}
            response = staff_client.post("/admin/jobs/company/add/", DADOS, follow=True)

        mensagens = " ".join(str(m) for m in response.context["messages"])
        assert "falhou" in mensagens
        assert "/accounts/password/reset/key/" in mensagens


@pytest.mark.django_db
class TestEmpresaCriaSenhaEEntra:
    def test_link_do_email_define_senha_e_libera_o_portal(self, client, settings):
        company = Company.objects.create(
            nome="Empresa TESTE", cnpj="11.222.333/0001-81", email=DADOS["email"],
            status=CompanyStatus.APPROVED,
        )  # fmt: skip
        enviar_acesso(company)
        link = re.search(r"https://gosh\.example(\S+)", ENVIADOS[-1][1]).group(1)

        response = client.get(link, follow=True)
        form_url = response.redirect_chain[-1][0] if response.redirect_chain else link
        assert response.status_code == 200
        client.post(form_url, {"password1": "SenhaNova#2026x", "password2": "SenhaNova#2026x"})

        response = client.post(
            "/empresas/login/", {"login": DADOS["email"], "password": "SenhaNova#2026x"}
        )
        assert response.status_code == 302
        assert client.get("/empresas/painel/").status_code == 200

    def test_acao_em_lote_cria_login_para_empresa_antiga_sem_login(self, client):
        admin = User.objects.create_superuser("chefe", "chefe@iterbot.local", "x")
        client.force_login(admin)
        company = Company.objects.create(
            nome="Antiga", cnpj="11.222.333/0001-81", email="antiga@example.com"
        )

        client.post(
            "/admin/jobs/company/",
            {"action": "send_portal_access", "_selected_action": [company.pk]},
        )

        company.refresh_from_db()
        assert company.user is not None
        assert company.user.email == "antiga@example.com"
        assert [d for d, _ in ENVIADOS] == ["antiga@example.com"]

    def test_email_de_aluno_nao_vira_login_de_empresa(self):
        UserProfile.objects.create(phone_number="5545@c.us", email="aluno@alunos.utfpr.edu.br")
        company = Company.objects.create(
            nome="X", cnpj="11.222.333/0001-81", email="aluno@alunos.utfpr.edu.br"
        )

        with pytest.raises(AcessoEmpresaError):
            enviar_acesso(company)
        assert not User.objects.filter(email="aluno@alunos.utfpr.edu.br").exists()


@pytest.mark.django_db
def test_assunto_do_email_leva_o_nome_do_iterbot():
    company = Company.objects.create(nome="X", cnpj="11.222.333/0001-81", email="x@example.com")
    with patch("apps.users.adapters.send_transactional_email") as send:
        send.return_value = {"status": "sent"}
        enviar_acesso(company)
    assunto = send.call_args.kwargs["subject"]
    assert assunto.startswith("[IterBot UTFPR] ")
    assert "example.com" not in assunto


@pytest.mark.django_db
class TestNaoEntregaContaQueJaExiste:
    """O link de senha nunca pode servir para tomar a conta de quem já entra no portal."""

    def test_empresa_que_ja_criou_senha_nao_recebe_link_pelo_admin(self, client):
        admin = User.objects.create_superuser("chefe", "chefe@iterbot.local", "x")
        client.force_login(admin)
        dona = User.objects.create_user("dona", "dona@example.com", "SenhaDaEmpresa#1")
        company = Company.objects.create(
            user=dona, nome="Ativa", cnpj="11.222.333/0001-81", email="dona@example.com"
        )

        response = client.post(
            "/admin/jobs/company/",
            {"action": "send_portal_access", "_selected_action": [company.pk]},
            follow=True,
        )

        mensagens = " ".join(str(m) for m in response.context["messages"])
        assert "já tem senha" in mensagens
        assert "/accounts/password/reset/key/" not in mensagens
        assert ENVIADOS == []

    def test_conta_existente_com_o_mesmo_email_nao_e_reaproveitada(self):
        User.objects.create_user("alguem", "alguem@example.com", "x")
        company = Company.objects.create(
            nome="Nova", cnpj="11.222.333/0001-81", email="alguem@example.com"
        )

        with pytest.raises(AcessoEmpresaError):
            enviar_acesso(company)
        company.refresh_from_db()
        assert company.user is None
        assert ENVIADOS == []

    def test_cadastro_proprio_sem_confirmar_nao_vira_verificado(self):
        dono = User.objects.create_user("auto", "auto@example.com", "SenhaPropria#1")
        company = Company.objects.create(
            user=dono, nome="Auto", cnpj="11.222.333/0001-81", email="auto@example.com"
        )

        with pytest.raises(AcessoEmpresaError):
            enviar_acesso(company)
        assert not EmailAddress.objects.filter(user=dono, verified=True).exists()
