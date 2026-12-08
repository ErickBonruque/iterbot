"""Admin em português e lista com seleção que funciona.

O Unfold 0.90 vem sem catálogo pt-BR: os textos dele ("Select action",
"Search apps and models...") ficavam em inglês. A tradução fica em
``locale/pt_BR`` (``LOCALE_PATHS``).
"""

import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import translation

from apps.jobs.models import Company, CompanyStatus

CSS_ADMIN = Path(settings.BASE_DIR) / "static" / "css" / "admin_custom.css"


class TraducaoUnfoldTests(TestCase):
    def test_textos_do_unfold_saem_em_portugues(self):
        with translation.override("pt-br"):
            self.assertEqual(translation.gettext("Select action"), "Escolha uma ação")
            self.assertEqual(
                translation.gettext("Search apps and models..."), "Buscar no painel..."
            )
            self.assertEqual(translation.gettext("Welcome back to"), "Boas-vindas ao")
            # O catálogo do projeto não pode estragar o que o Django já traduz.
            self.assertEqual(translation.gettext("Save"), "Salvar")

    def test_lista_de_empresas_sem_ingles_do_unfold(self):
        admin = User.objects.create_superuser("adm", "adm@example.com", "x")
        Company.objects.create(
            nome="Empresa X",
            cnpj="11222333000181",
            email="x@example.com",
            status=CompanyStatus.APPROVED,
        )
        self.client.force_login(admin)

        html = self.client.get("/admin/jobs/company/").content.decode()

        self.assertIn("Escolha uma ação", html)
        self.assertIn("Digite para buscar", html)
        for ingles in ("Select action", "Search apps and models", "Type to search"):
            self.assertNotIn(ingles, html)


class CssDoAdminTests(TestCase):
    def test_module_nao_ganha_transform_no_hover(self):
        """transform num ancestral prende o position:fixed nele: a barra de ações
        do Unfold caía sobre as linhas da lista e a caixa de seleção não
        desmarcava."""
        css = CSS_ADMIN.read_text()
        for seletores, corpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            alvo = [s.strip() for s in seletores.split(",")]
            if ".module:hover" in alvo:
                self.assertNotIn("transform", corpo, seletores.strip())
