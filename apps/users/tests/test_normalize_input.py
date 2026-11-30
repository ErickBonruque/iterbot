"""Leitura tolerante de RA e e-mail digitados no WhatsApp."""

from django.test import SimpleTestCase

from apps.users.validators import extract_email, normalize_ra


class NormalizeRaTests(SimpleTestCase):
    def test_accepts_the_ways_people_type_an_ra(self):
        for typed in (
            "a2576864",
            "A2576864",
            " a2576864 ",
            "2576864",
            "RA: a2576864",
            "ra 2576864",
            "meu RA é a2576864",
            "*a2576864*",
            "a2576864.",
            "a 2576864",
        ):
            with self.subTest(typed=typed):
                self.assertEqual(normalize_ra(typed), "a2576864")

    def test_rejects_what_is_not_an_ra(self):
        for typed in (
            None,
            "",
            "ab",
            "joao silva",
            "a0000001@alunos.utfpr.edu.br",
            "a0000001 @alunos.utfpr.edu.br",
            "a000000",
            "a00000012",
            "b2576864",
            "45998482007",
            "a2576864 ou a2576865",
        ):
            with self.subTest(typed=typed):
                self.assertIsNone(normalize_ra(typed))


class ExtractEmailTests(SimpleTestCase):
    def test_finds_the_address_inside_the_message(self):
        for typed in (
            "iterbot.teste@alunos.utfpr.edu.br",
            "E-mail de teste: iterbot.teste@alunos.utfpr.edu.br",
            "IterBot.Teste@alunos.utfpr.edu.br.",
            "iterbot.teste @ alunos.utfpr.edu.br",
            "<iterbot.teste@alunos.utfpr.edu.br>",
        ):
            with self.subTest(typed=typed):
                self.assertEqual(extract_email(typed), "iterbot.teste@alunos.utfpr.edu.br")

    def test_keeps_other_domains_so_the_caller_can_refuse_them(self):
        self.assertEqual(extract_email("fulano@gmail.com"), "fulano@gmail.com")

    def test_returns_none_without_exactly_one_address(self):
        for typed in (None, "", "a0000001", "fulano@", "a@b.com e c@d.com"):
            with self.subTest(typed=typed):
                self.assertIsNone(extract_email(typed))
