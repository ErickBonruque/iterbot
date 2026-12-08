"""Botões "Aprovar Vaga" e "Rejeitar Vaga" no formulário da vaga (admin).

O Unfold salva o formulário antes de rodar o botão: o motivo digitado pelo
PRAE vai junto com a recusa e aparece para a empresa no portal.
"""

from django.contrib.auth.models import User
from django.test import TestCase

from apps.jobs.models import JobStatus
from apps.jobs.tests.factories import JobFactory


class BotoesDaVagaNoAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("adm", "adm@example.com", "x"))
        self.job = JobFactory(status=JobStatus.PENDING)

    def _enviar(self, botao, **campos):
        dados = {
            "company": self.job.company_id,
            "titulo": self.job.titulo,
            "descricao": self.job.descricao,
            "requisitos": self.job.requisitos,
            "salario": self.job.salario,
            "tipo": self.job.tipo,
            "status": self.job.status,
            "rejection_reason": "",
            botao: "1",
            **campos,
        }
        resposta = self.client.post(f"/admin/jobs/job/{self.job.pk}/change/", dados)
        self.assertEqual(resposta.status_code, 302, resposta.content.decode()[:2000])
        self.job.refresh_from_db()

    def test_rejeitar_grava_o_motivo_digitado(self):
        self._enviar("jobs_job_reject_job", rejection_reason="Bolsa abaixo do mínimo.")

        self.assertEqual(self.job.status, JobStatus.REJECTED)
        self.assertEqual(self.job.rejection_reason, "Bolsa abaixo do mínimo.")

    def test_aprovar_limpa_motivo_antigo(self):
        self._enviar("jobs_job_approve_job", rejection_reason="Motivo antigo")

        self.assertEqual(self.job.status, JobStatus.APPROVED)
        self.assertEqual(self.job.rejection_reason, "")
