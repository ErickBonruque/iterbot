"""Indicadores da gestão: quem conta como aluno, funil, consultas e planilha."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.bot.models import BotActionLog, InteractionLog
from apps.core.indicadores import get_indicadores_context, linhas_csv
from apps.courses.models import Course, SearchTerm
from apps.jobs.models import Company, DailyJob, Job, JobApplication
from apps.users.models import UserProfile


@override_settings(
    STUDENT_TEST_EMAILS=frozenset({"iterbot.teste01@alunos.utfpr.edu.br"}),
    STUDENT_TEST_ALIAS="iterbot.teste@alunos.utfpr.edu.br",
)
class IndicadoresTests(TestCase):
    def setUp(self):
        self.curso = Course.objects.create(name="Curso Teste", is_active=True)
        self.termo = SearchTerm.objects.create(
            course=self.curso, term="estágio", scope=SearchTerm.SCOPE_REGIONAL
        )

    def _aluno(self, numero: str, email: str | None, **extra) -> UserProfile:
        campos = {
            "privacy_consent_at": timezone.now(),
            "email_verified": email is not None,
            "is_authenticated_utfpr": email is not None,
            "ra": "a1234567" if email else None,
        }
        return UserProfile.objects.create(
            phone_number=f"{numero}@lid", email=email, **{**campos, **extra}
        )

    def _msg(self, user, tipo, texto):
        return InteractionLog.objects.create(
            user=user, message_type=tipo, message_content=texto, session_id="t"
        )

    def test_empty_database_has_no_division_error(self):
        ctx = get_indicadores_context(days=30)
        self.assertEqual(ctx["alunos_cadastrados"], 0)
        self.assertIsNone(ctx["alunos_ativos_pct"])
        self.assertTrue(linhas_csv(ctx))

    def test_web_profiles_and_company_numbers_are_not_students(self):
        self._aluno("1", "real@alunos.utfpr.edu.br")
        UserProfile.objects.create(phone_number="web_1", email="admin@x.br", email_verified=True)
        empresa = Company.objects.create(cnpj="1", nome="E", email="e@x.br", telefone="1")
        UserProfile.objects.create(phone_number="9@lid", company=empresa, email_verified=True)
        self.assertEqual(get_indicadores_context()["alunos_cadastrados"], 1)

    def test_test_accounts_can_be_left_out(self):
        self._aluno("1", "real@alunos.utfpr.edu.br")
        self._aluno("2", "iterbot.teste01@alunos.utfpr.edu.br")
        self._aluno("3", "iterbot.teste104@alunos.utfpr.edu.br")
        self._aluno("4", None)  # sem e-mail: não é conta de teste, só não concluiu
        todas = get_indicadores_context()
        reais = get_indicadores_context(incluir_teste=False)
        self.assertEqual(todas["alunos_cadastrados"], 3)
        self.assertEqual(todas["contas_teste"], 2)
        self.assertEqual(reais["alunos_cadastrados"], 1)
        self.assertEqual(reais["funil"][0]["valor"], 2)

    def test_funnel_and_queries_come_from_what_students_did(self):
        ana = self._aluno("1", "ana@alunos.utfpr.edu.br", course=self.curso)
        self._aluno("2", "bia@alunos.utfpr.edu.br")
        self._aluno("3", None)
        self._msg(ana, "RECEIVED", "1")
        self._msg(ana, "SENT", "🔎 Buscando vagas para: *Estágios na região*... Aguarde.")
        self._msg(ana, "SENT", "🔎 Buscando vagas para você... Aguarde um momento.")
        self._msg(ana, "SENT", "📍 *Vagas locais para Curso Teste*:\n\n*1*) Vaga")
        self._msg(ana, "SENT", "🌟 *IterBot* | menu")

        ctx = get_indicadores_context(days=7)

        self.assertEqual([e["valor"] for e in ctx["funil"]], [3, 3, 2, 1, 1, 0])
        self.assertEqual(ctx["consultas"], 3)
        self.assertEqual([r["valor"] for r in ctx["uso_por_recurso"]], [1, 1, 1])
        self.assertEqual(ctx["alunos_ativos"], 1)
        self.assertEqual(ctx["alunos_ativos_pct"], 50.0)
        self.assertEqual(sum(b["valor"] for b in ctx["mensagens_periodo"]), 1)
        self.assertEqual(len(ctx["mensagens_periodo"]), 7)

    def test_period_leaves_old_activity_out(self):
        ana = self._aluno("1", "ana@alunos.utfpr.edu.br")
        antiga = self._msg(ana, "RECEIVED", "oi")
        InteractionLog.objects.filter(pk=antiga.pk).update(
            created_at=timezone.now() - timedelta(days=40)
        )
        self.assertEqual(get_indicadores_context(days=30)["mensagens"], 0)
        self.assertEqual(get_indicadores_context(days=90)["mensagens"], 1)
        self.assertEqual(get_indicadores_context(days=365)["mensagens"], 1)

    def test_online_jobs_are_counted_once_per_link(self):
        hoje = timezone.localdate()
        for dia in (hoje, hoje - timedelta(days=1)):
            DailyJob.objects.create(
                search_term=self.termo,
                fetched_date=dia,
                title="Estágio",
                company="Empresa A",
                location="Toledo, PR",
                job_url="https://x.br/1",
                source="indeed",
            )
        self._aluno("1", "ana@alunos.utfpr.edu.br", course=self.curso)
        ctx = get_indicadores_context()
        self.assertEqual(ctx["vagas_online"], 1)
        self.assertEqual(ctx["vagas_regionais"], 1)
        linha = next(c for c in ctx["por_curso"] if c["curso"] == "Curso Teste")
        self.assertEqual((linha["alunos"], linha["online"]), (1, 1))

    def test_market_groups_different_spellings(self):
        for i, (empresa, local) in enumerate(
            (
                ("Alpha Estágio", "São Paulo, SP, Brazil"),
                ("Alpha estágio", "São Paulo, Estado de São Paulo"),
                ("Alpha Estágio", "Brazil"),
                ("Beta", "Remoto, Brazil"),
                ("Gama", ""),
            )
        ):
            DailyJob.objects.create(
                search_term=self.termo,
                fetched_date=timezone.localdate(),
                title="E",
                company=empresa,
                location=local,
                job_url=f"https://x.br/{i}",
            )
        ctx = get_indicadores_context()
        empresas = {b["rotulo"]: b["valor"] for b in ctx["vagas_empresa"]}
        locais = {b["rotulo"]: b["valor"] for b in ctx["vagas_local"]}
        self.assertEqual(empresas, {"Alpha Estágio": 3, "Beta": 1, "Gama": 1})
        self.assertEqual(locais, {"São Paulo": 2, "Remoto (Brasil)": 2})

    def test_applications_and_quality(self):
        ana = self._aluno("1", "ana@alunos.utfpr.edu.br", course=self.curso)
        empresa = Company.objects.create(
            cnpj="1", nome="E", email="e@x.br", telefone="1", status="approved"
        )
        vaga = Job.objects.create(
            company=empresa, titulo="V", descricao="d", tipo="Estágio", status="approved"
        )
        JobApplication.objects.create(user=ana, job=vaga, status="vista")
        BotActionLog.objects.create(user=ana, action_type="MENU", duration_ms=1500)
        BotActionLog.objects.create(user=ana, action_type="MENU", status="ERROR")
        ctx = get_indicadores_context()
        self.assertEqual(ctx["candidaturas"], 1)
        self.assertEqual(ctx["candidaturas_vistas_pct"], 100.0)
        self.assertEqual(ctx["vagas_locais_publicadas"], 1)
        self.assertEqual(ctx["respostas_ok_pct"], 50.0)
        self.assertEqual(ctx["tempo_resposta_s"], 1.5)

    def test_spreadsheet_neutralizes_formulas_and_has_no_personal_data(self):
        self._aluno("1", "ana@alunos.utfpr.edu.br")
        DailyJob.objects.create(
            search_term=self.termo,
            fetched_date=timezone.localdate(),
            title="E",
            company="=cmd()",
            job_url="https://x.br/2",
        )
        celulas = [str(c) for linha in linhas_csv(get_indicadores_context()) for c in linha]
        self.assertIn("'=cmd()", celulas)
        self.assertFalse(any("ana@" in c or "a1234567" in c or "@lid" in c for c in celulas))

    def test_page_and_spreadsheet_open_for_staff(self):
        self.client.force_login(User.objects.create_superuser("chefe", "c@x.br", "x"))
        for query in ("", "?days=7&contas=reais", "?days=365", "?days=abc"):
            with self.subTest(query=query):
                resposta = self.client.get(f"/admin/metricas-negocio/{query}")
                self.assertEqual(resposta.status_code, 200)
                self.assertContains(resposta, "Alunos cadastrados")
        planilha = self.client.get("/admin/metricas-negocio/?formato=csv")
        self.assertEqual(planilha["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("Seção;Indicador;Valor", planilha.content.decode("utf-8-sig"))
