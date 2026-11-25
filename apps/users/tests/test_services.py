"""Testes do UTFPRAuthService — fluxo de link_user e logout no bot.

Garante que:
- Usuário novo passa pelo fluxo completo de verificação por e-mail.
- Usuário previamente verificado faz re-login direto, sem novo token/e-mail.
- Logout preserva o vínculo verificado para permitir re-login sem reenvio.
"""

from django.test import TestCase, override_settings

from apps.users.models import UserProfile
from apps.users.services import EmailEmUsoError, UTFPRAuthService


class _StubDispatcher:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def dispatch_confirmation_email(self, user_id: int) -> None:
        self.calls.append(user_id)


class LinkUserTests(TestCase):
    def setUp(self):
        self.dispatcher = _StubDispatcher()
        self.service = UTFPRAuthService(email_dispatcher=self.dispatcher)
        self.phone = "5599999999999@c.us"
        self.email = "aluno@alunos.utfpr.edu.br"

    def test_first_signup_generates_token_and_keeps_unverified(self):
        user = self.service.link_user(self.phone, "a1234567", self.email)

        self.assertIsNotNone(user)
        self.assertFalse(user.is_authenticated_utfpr)
        self.assertFalse(user.email_verified)
        self.assertIsNotNone(user.email_confirmation_token)

    @override_settings(STUDENT_TEST_EMAILS=frozenset({"iterbot.teste01@alunos.utfpr.edu.br"}))
    def test_test_email_is_verified_without_token(self):
        user = self.service.link_user(self.phone, "a1234567", "IterBot.Teste01@alunos.utfpr.edu.br")

        self.assertTrue(user.email_verified)
        self.assertTrue(user.is_authenticated_utfpr)
        self.assertIsNone(user.email_confirmation_token)
        self.assertEqual(user.email, "iterbot.teste01@alunos.utfpr.edu.br")
        self.assertEqual(self.dispatcher.calls, [])

    @override_settings(STUDENT_TEST_ALIAS="iterbot.teste@alunos.utfpr.edu.br")
    def test_test_alias_gives_each_number_its_own_account(self):
        first = self.service.link_user(self.phone, "a0000001", "IterBot.Teste@alunos.utfpr.edu.br")
        second = self.service.link_user(
            "5500000000001@c.us", "a0000001", "iterbot.teste@alunos.utfpr.edu.br"
        )

        self.assertEqual(first.email, "iterbot.teste100@alunos.utfpr.edu.br")
        self.assertEqual(second.email, "iterbot.teste101@alunos.utfpr.edu.br")
        for user in (first, second):
            self.assertTrue(user.email_verified)
            self.assertTrue(user.is_authenticated_utfpr)
        self.assertEqual(self.dispatcher.calls, [])

    @override_settings(STUDENT_TEST_ALIAS="iterbot.teste@alunos.utfpr.edu.br")
    def test_test_alias_same_number_keeps_its_account(self):
        self.service.link_user(self.phone, "a0000001", "iterbot.teste@alunos.utfpr.edu.br")
        self.service.logout(self.phone)

        again = self.service.link_user(self.phone, "a0000001", "iterbot.teste@alunos.utfpr.edu.br")

        self.assertEqual(again.email, "iterbot.teste100@alunos.utfpr.edu.br")
        self.assertTrue(again.is_authenticated_utfpr)
        self.assertEqual(UserProfile.objects.filter(email__startswith="iterbot.teste").count(), 1)

    @override_settings(STUDENT_TEST_ALIAS="iterbot.teste@alunos.utfpr.edu.br")
    def test_test_alias_skips_accounts_already_taken(self):
        UserProfile.objects.create(
            phone_number="5500000000002@c.us", email="iterbot.teste100@alunos.utfpr.edu.br"
        )

        user = self.service.link_user(self.phone, "a0000001", "iterbot.teste@alunos.utfpr.edu.br")

        self.assertEqual(user.email, "iterbot.teste101@alunos.utfpr.edu.br")

    def test_test_alias_disabled_is_an_ordinary_email(self):
        user = self.service.link_user(self.phone, "a0000001", "iterbot.teste@alunos.utfpr.edu.br")

        self.assertEqual(user.email, "iterbot.teste@alunos.utfpr.edu.br")
        self.assertFalse(user.email_verified)
        self.assertIsNotNone(user.email_confirmation_token)

    def test_email_of_another_number_raises_instead_of_integrity_error(self):
        self.service.link_user("5500000000000@c.us", "a1111111", self.email)

        with self.assertRaises(EmailEmUsoError):
            self.service.link_user(self.phone, "a1234567", self.email)
        self.assertFalse(UserProfile.objects.filter(phone_number=self.phone).exists())

    def test_relogin_after_verification_skips_token_regeneration(self):
        # Primeiro cadastro
        user = self.service.link_user(self.phone, "a1234567", self.email)
        original_token = user.email_confirmation_token

        # Simula confirmação manual do e-mail
        user.is_authenticated_utfpr = True
        user.email_verified = True
        user.save()

        # Aluno desloga
        self.service.logout(self.phone)
        user.refresh_from_db()
        self.assertFalse(user.is_authenticated_utfpr)
        # Logout deve preservar dados de identidade
        self.assertEqual(user.email, self.email)
        self.assertTrue(user.email_verified)

        # Aluno tenta logar de novo com mesmo e-mail
        relogged = self.service.link_user(self.phone, "a1234567", self.email)

        self.assertIsNotNone(relogged)
        self.assertTrue(relogged.is_authenticated_utfpr)
        self.assertTrue(relogged.email_verified)
        # Token NÃO deve ter sido regenerado
        self.assertEqual(relogged.email_confirmation_token, original_token)

    def test_relogin_with_different_email_triggers_new_verification(self):
        user = self.service.link_user(self.phone, "a1234567", self.email)
        user.is_authenticated_utfpr = True
        user.email_verified = True
        user.save()

        new_email = "outro@alunos.utfpr.edu.br"
        result = self.service.link_user(self.phone, "a1234567", new_email)

        self.assertIsNotNone(result)
        self.assertFalse(result.is_authenticated_utfpr)
        self.assertFalse(result.email_verified)
        self.assertEqual(result.email, new_email)

    def test_relogin_with_different_ra_triggers_new_verification(self):
        user = self.service.link_user(self.phone, "a2587246", self.email)
        user.is_authenticated_utfpr = True
        user.email_verified = True
        user.save()

        result = self.service.link_user(self.phone, "a0000001", self.email)

        self.assertIsNotNone(result)
        self.assertFalse(result.is_authenticated_utfpr)
        self.assertFalse(result.email_verified)
        self.assertEqual(result.ra, "a0000001")
        self.assertIsNotNone(result.email_confirmation_token)

    def test_service_has_no_password_authentication(self):
        """Não existe validação de senha do portal: a prova é o link no e-mail."""
        self.assertFalse(hasattr(self.service, "authenticate"))

    def test_userprofile_does_not_store_portal_password(self):
        field_names = {f.name for f in UserProfile._meta.get_fields()}
        self.assertNotIn("utfpr_password", field_names)


class ResendConfirmationTests(TestCase):
    """Garante que resend_confirmation respeita o estado de verificação."""

    def setUp(self):
        self.dispatcher = _StubDispatcher()
        self.service = UTFPRAuthService(email_dispatcher=self.dispatcher)
        self.phone = "5577777777777@c.us"

    def test_resend_skipped_when_already_verified(self):
        """Usuário verificado não deve gerar novo token nem disparar e-mail."""
        user = UserProfile.objects.create(
            phone_number=self.phone,
            ra="a1234567",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=True,
            is_authenticated_utfpr=True,
            email_confirmation_token=None,
        )

        result = self.service.resend_confirmation(self.phone)

        self.assertFalse(result)
        self.assertEqual(self.dispatcher.calls, [])
        user.refresh_from_db()
        self.assertIsNone(user.email_confirmation_token)

    def test_resend_dispatches_for_unverified_user(self):
        UserProfile.objects.create(
            phone_number=self.phone,
            ra="a1234567",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=False,
            is_authenticated_utfpr=False,
        )

        result = self.service.resend_confirmation(self.phone)

        self.assertTrue(result)
        self.assertEqual(len(self.dispatcher.calls), 1)


class LogoutTests(TestCase):
    def setUp(self):
        self.service = UTFPRAuthService()
        self.phone = "5588888888888@c.us"
        self.user = UserProfile.objects.create(
            phone_number=self.phone,
            ra="a1234567",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=True,
            is_authenticated_utfpr=True,
        )

    def test_logout_preserves_verified_email_and_ra(self):
        self.assertTrue(self.service.logout(self.phone))

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_authenticated_utfpr)
        # Dados preservados para permitir re-login sem nova verificação
        self.assertEqual(self.user.email, "aluno@alunos.utfpr.edu.br")
        self.assertTrue(self.user.email_verified)
        self.assertEqual(self.user.ra, "a1234567")

    def test_logout_returns_false_for_unknown_user(self):
        self.assertFalse(self.service.logout("inexistente@c.us"))
