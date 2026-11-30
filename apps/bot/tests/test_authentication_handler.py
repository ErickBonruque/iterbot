from unittest.mock import MagicMock

from django.test import TestCase, override_settings

from apps.bot.models import ConversationState
from apps.bot.services import BotService
from apps.users.models import UserProfile


class AuthenticationHandlerStartLoginTests(TestCase):
    def setUp(self):
        self.waha_client = MagicMock()
        self.waha_client.settings = MagicMock(session_name="test-session")
        self.service = BotService(waha_client=self.waha_client)

    def _authenticate_user(self, chat_id: str) -> UserProfile:
        user = UserProfile.objects.create(phone_number=chat_id, is_authenticated_utfpr=True)
        ConversationState.objects.get_or_create(user=user)
        return user

    def test_unauthenticated_user_option_1_enters_login_step_ra(self):
        chat_id = "5511111111111@c.us"
        self.service.process_message(chat_id, "1", from_me=False)
        user = UserProfile.objects.get(phone_number=chat_id)
        self.assertEqual(user.conversation_state.current_action, "login_step_ra")

    def test_authenticated_user_register_alias_shows_already_registered(self):
        """O alias textual 'cadastrar' (e 'login'/'entrar') ainda ativa o gate
        de 'já cadastrado' no start_login_flow para usuário autenticado.

        Observação: a opção numérica '1' no menu autenticado agora é Buscar
        Vagas (não cadastro), mas as palavras-chave continuam roteando para
        start_login_flow para preservar UX de usuários que digitarem por nome.
        """
        chat_id = "5511222222222@c.us"
        self._authenticate_user(chat_id)
        self.service.process_message(chat_id, "cadastrar", from_me=False)
        sent_text = self.waha_client.send_message.call_args[0][1]
        self.assertIn("já está cadastrado", sent_text.lower())

    def test_login_step_ra_too_short_asks_again(self):
        chat_id = "5511333333333@c.us"
        user = UserProfile.objects.create(phone_number=chat_id)
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_ra"
        state.save(update_fields=["current_action", "updated_at"])
        self.service.process_message(chat_id, "ab", from_me=False)
        self.assertTrue(self.waha_client.send_message.called)

    def test_from_me_true_does_not_process(self):
        chat_id = "5511444444444@c.us"
        self.service.process_message(chat_id, "1", from_me=True)
        self.assertFalse(self.waha_client.send_message.called)


class AuthenticationHandlerLoginStepRaTests(TestCase):
    """Testes para o fluxo de login no step de RA."""

    def setUp(self):
        self.waha_client = MagicMock()
        self.waha_client.settings = MagicMock(session_name="test-session")
        self.service = BotService(waha_client=self.waha_client)

    def test_valid_ra_advances_straight_to_email_step(self):
        """RA válido (≥5) vai direto para o e-mail: o bot não pede mais senha."""
        chat_id = "5511555555555@c.us"
        user = UserProfile.objects.create(phone_number=chat_id)
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_ra"
        state.save(update_fields=["current_action", "updated_at"])
        self.service.process_message(chat_id, "a1234567", from_me=False)
        user = UserProfile.objects.get(phone_number=chat_id)
        self.assertEqual(user.conversation_state.current_action, "login_step_email")
        self.assertEqual(user.conversation_state.flow_data.get("temp_ra"), "a1234567")
        sent_texts = [c.args[1] for c in self.waha_client.send_message.call_args_list]
        self.assertIn("e-mail institucional", sent_texts[-1].lower())
        self.assertFalse(any("senha" in t.lower() for t in sent_texts))

    def test_verified_user_still_asked_for_email_after_ra(self):
        """Mesmo com e-mail verificado antes, o bot pede o e-mail após o RA.

        Evita autenticar só pelo número do WhatsApp (sem confirmar o e-mail nem
        conferir se o RA bate) e permite trocar de e-mail ou usar conta de teste.
        """
        chat_id = "5511666666666@c.us"
        user = UserProfile.objects.create(
            phone_number=chat_id,
            ra="a1234567",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=True,
            is_authenticated_utfpr=False,
        )
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_ra"
        state.save(update_fields=["current_action", "updated_at"])

        self.service.process_message(chat_id, "a0000001", from_me=False)

        user.refresh_from_db()
        self.assertFalse(user.is_authenticated_utfpr)
        self.assertEqual(user.ra, "a1234567")
        self.assertEqual(user.conversation_state.current_action, "login_step_email")
        self.assertEqual(user.conversation_state.flow_data.get("temp_ra"), "a0000001")
        sent_texts = [c.args[1] for c in self.waha_client.send_message.call_args_list]
        self.assertIn("e-mail institucional", sent_texts[-1].lower())

    def test_ra_too_short_keeps_login_step_ra(self):
        """RA com menos de 5 caracteres deve manter current_action como login_step_ra."""
        chat_id = "5511666666666@c.us"
        user = UserProfile.objects.create(phone_number=chat_id)
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_ra"
        state.save(update_fields=["current_action", "updated_at"])
        self.service.process_message(chat_id, "ab", from_me=False)
        user = UserProfile.objects.get(phone_number=chat_id)
        self.assertEqual(user.conversation_state.current_action, "login_step_ra")


class AuthenticationHandlerLoginEmailTests(TestCase):
    """Passo de e-mail: vincula RA + e-mail e dispara a confirmação por link."""

    def setUp(self):
        self.waha_client = MagicMock()
        self.waha_client.settings = MagicMock(session_name="test-session")
        self.dispatcher = MagicMock()
        self.service = BotService(waha_client=self.waha_client, email_dispatcher=self.dispatcher)

    def _user_in_state(self, chat_id: str, action: str, flow_data: dict) -> UserProfile:
        user = UserProfile.objects.create(phone_number=chat_id)
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = action
        state.flow_data = flow_data
        state.save(update_fields=["current_action", "flow_data", "updated_at"])
        return user

    def test_email_step_links_ra_and_dispatches_confirmation(self):
        chat_id = "5511777777777@c.us"
        user = self._user_in_state(chat_id, "login_step_email", {"temp_ra": "a1234567"})

        self.service.process_message(chat_id, "aluno@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertEqual(user.ra, "a1234567")
        self.assertEqual(user.email, "aluno@alunos.utfpr.edu.br")
        self.assertFalse(user.email_verified)
        self.assertEqual(user.conversation_state.current_action, "login_step_waiting_confirmation")
        self.dispatcher.dispatch_confirmation_email.assert_called_once_with(user.id)

    @override_settings(STUDENT_TEST_EMAILS=frozenset({"iterbot.teste01@alunos.utfpr.edu.br"}))
    def test_test_email_authenticates_without_sending_link(self):
        chat_id = "5511777777770@c.us"
        user = self._user_in_state(chat_id, "login_step_email", {"temp_ra": "a1234567"})

        self.service.process_message(chat_id, "iterbot.teste01@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertTrue(user.is_authenticated_utfpr)
        self.assertIsNone(user.conversation_state.current_action)
        self.dispatcher.dispatch_confirmation_email.assert_not_called()
        sent_text = self.waha_client.send_message.call_args[0][1]
        self.assertIn("Conta de teste", sent_text)

    @override_settings(STUDENT_TEST_ALIAS="iterbot.teste@alunos.utfpr.edu.br")
    def test_test_alias_shows_the_account_the_bot_assigned(self):
        chat_id = "5511777777772@c.us"
        user = self._user_in_state(chat_id, "login_step_email", {"temp_ra": "a0000001"})

        self.service.process_message(chat_id, "iterbot.teste@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertEqual(user.email, "iterbot.teste100@alunos.utfpr.edu.br")
        self.assertTrue(user.is_authenticated_utfpr)
        self.dispatcher.dispatch_confirmation_email.assert_not_called()
        sent_text = self.waha_client.send_message.call_args[0][1]
        self.assertIn("Conta de teste", sent_text)
        self.assertIn("iterbot.teste100@alunos.utfpr.edu.br", sent_text)

    def test_relogin_with_same_ra_and_verified_email_authenticates_directly(self):
        chat_id = "5511777777773@c.us"
        user = UserProfile.objects.create(
            phone_number=chat_id,
            ra="a1234567",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=True,
            is_authenticated_utfpr=False,
        )
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_email"
        state.flow_data = {"temp_ra": "a1234567"}
        state.save(update_fields=["current_action", "flow_data", "updated_at"])

        self.service.process_message(chat_id, "aluno@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertTrue(user.is_authenticated_utfpr)
        self.assertIsNone(user.conversation_state.current_action)
        self.dispatcher.dispatch_confirmation_email.assert_not_called()
        sent_text = self.waha_client.send_message.call_args[0][1]
        self.assertIn("Bem-vindo de volta", sent_text)

    def test_relogin_with_different_ra_requires_new_confirmation(self):
        chat_id = "5511777777774@c.us"
        user = UserProfile.objects.create(
            phone_number=chat_id,
            ra="a2587246",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=True,
            is_authenticated_utfpr=False,
        )
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_email"
        state.flow_data = {"temp_ra": "a0000001"}
        state.save(update_fields=["current_action", "flow_data", "updated_at"])

        self.service.process_message(chat_id, "aluno@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertFalse(user.is_authenticated_utfpr)
        self.assertFalse(user.email_verified)
        self.assertEqual(user.conversation_state.current_action, "login_step_waiting_confirmation")
        self.dispatcher.dispatch_confirmation_email.assert_called_once_with(user.id)

    @override_settings(STUDENT_TEST_ALIAS="iterbot.teste@alunos.utfpr.edu.br")
    def test_verified_user_can_switch_to_test_alias_after_logout(self):
        chat_id = "5511777777775@c.us"
        user = UserProfile.objects.create(
            phone_number=chat_id,
            ra="a2587246",
            email="aluno@alunos.utfpr.edu.br",
            email_verified=True,
            is_authenticated_utfpr=False,
        )
        state, _ = ConversationState.objects.get_or_create(user=user)
        state.current_action = "login_step_ra"
        state.save(update_fields=["current_action", "updated_at"])

        self.service.process_message(chat_id, "a0000001", from_me=False)
        self.service.process_message(chat_id, "iterbot.teste@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertEqual(user.ra, "a0000001")
        self.assertEqual(user.email, "iterbot.teste100@alunos.utfpr.edu.br")
        self.assertTrue(user.is_authenticated_utfpr)
        self.dispatcher.dispatch_confirmation_email.assert_not_called()

    def test_email_already_linked_to_other_number_asks_another(self):
        UserProfile.objects.create(
            phone_number="5511000000000@c.us", email="aluno@alunos.utfpr.edu.br"
        )
        chat_id = "5511777777771@c.us"
        user = self._user_in_state(chat_id, "login_step_email", {"temp_ra": "a1234567"})

        self.service.process_message(chat_id, "aluno@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertIsNone(user.email)
        self.assertEqual(user.conversation_state.current_action, "login_step_email")
        self.dispatcher.dispatch_confirmation_email.assert_not_called()
        sent_text = self.waha_client.send_message.call_args[0][1]
        self.assertIn("outro número", sent_text)

    def test_email_step_without_temp_ra_sends_flow_error(self):
        chat_id = "5511888888888@c.us"
        user = self._user_in_state(chat_id, "login_step_email", {})

        self.service.process_message(chat_id, "aluno@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertIsNone(user.conversation_state.current_action)
        self.dispatcher.dispatch_confirmation_email.assert_not_called()

    def test_legacy_password_state_is_handled_as_email_step(self):
        """Quem ficou parado no antigo passo de senha recebe o pedido de e-mail.

        O texto que a pessoa digitar é tratado como e-mail (inválido se for uma
        senha) — nunca é guardado como senha.
        """
        chat_id = "5511999888777@c.us"
        user = self._user_in_state(chat_id, "login_step_password", {"temp_ra": "a1234567"})

        self.service.process_message(chat_id, "aluno@alunos.utfpr.edu.br", from_me=False)

        user.refresh_from_db()
        self.assertEqual(user.conversation_state.current_action, "login_step_waiting_confirmation")
        self.dispatcher.dispatch_confirmation_email.assert_called_once_with(user.id)

    def _last_sent(self) -> str:
        return self.waha_client.send_message.call_args[0][1]

    def test_email_typed_in_the_ra_step_is_refused_with_explanation(self):
        """Caso real de 30/11/2026: o e-mail virava RA e o cadastro travava mudo."""
        user = self._user_in_state("5511900000001@c.us", "login_step_ra", {})

        self.service.process_message(
            user.phone_number, "a0000001@alunos.utfpr.edu.br", from_me=False
        )

        user.refresh_from_db()
        self.assertEqual(user.conversation_state.current_action, "login_step_ra")
        self.assertNotIn("temp_ra", user.conversation_state.flow_data)
        self.assertIn("parece um e-mail", self._last_sent())

    def test_text_that_is_not_an_ra_is_refused(self):
        user = self._user_in_state("5511900000002@c.us", "login_step_ra", {})
        for typed in ("joao da silva", "12345", "a123456789"):
            self.service.process_message(user.phone_number, typed, from_me=False)
            user.refresh_from_db()
            self.assertEqual(user.conversation_state.current_action, "login_step_ra")
            self.assertIn("não parece um RA", self._last_sent())

    def test_ra_is_stored_in_canonical_form(self):
        user = self._user_in_state("5511900000003@c.us", "login_step_ra", {})
        self.service.process_message(user.phone_number, "RA: A2576864", from_me=False)
        user.refresh_from_db()
        self.assertEqual(user.conversation_state.flow_data["temp_ra"], "a2576864")

    def test_conversation_stuck_with_bad_ra_goes_back_to_ra_step(self):
        """Quem já estava parado com um RA inválido guardado volta a conseguir andar."""
        user = self._user_in_state(
            "5511900000004@c.us", "login_step_email", {"temp_ra": "a0000001@alunos.utfpr.edu.br"}
        )

        self.service.process_message(
            user.phone_number, "iterbot.teste@alunos.utfpr.edu.br", from_me=False
        )

        user.refresh_from_db()
        self.assertEqual(user.conversation_state.current_action, "login_step_ra")
        self.assertIn("não parece um RA", self._last_sent())

    def test_email_is_extracted_from_the_message(self):
        user = self._user_in_state(
            "5511900000005@c.us", "login_step_email", {"temp_ra": "a1234567"}
        )
        self.service.process_message(
            user.phone_number, "Meu e-mail: aluno@alunos.utfpr.edu.br", from_me=False
        )
        user.refresh_from_db()
        self.assertEqual(user.email, "aluno@alunos.utfpr.edu.br")

    def test_ra_typed_in_the_email_step_is_refused(self):
        user = self._user_in_state(
            "5511900000006@c.us", "login_step_email", {"temp_ra": "a1234567"}
        )
        for typed in ("a1234567", "fulano@gmail.com", "fulano@", "@alunos.utfpr.edu.br"):
            self.service.process_message(user.phone_number, typed, from_me=False)
            user.refresh_from_db()
            self.assertIsNone(user.email)
            self.assertEqual(user.conversation_state.current_action, "login_step_email")

    def test_wrong_email_can_be_corrected_while_waiting_confirmation(self):
        user = self._user_in_state(
            "5511900000007@c.us", "login_step_email", {"temp_ra": "a1234567"}
        )
        self.service.process_message(
            user.phone_number, "iternot@alunos.utfpr.edu.br", from_me=False
        )
        self.service.process_message(
            user.phone_number, "iterbot@alunos.utfpr.edu.br", from_me=False
        )
        user.refresh_from_db()
        self.assertEqual(user.email, "iterbot@alunos.utfpr.edu.br")
        self.assertEqual(user.conversation_state.current_action, "login_step_waiting_confirmation")
        self.assertEqual(self.dispatcher.dispatch_confirmation_email.call_count, 2)


class SloppyMenuInputTests(TestCase):
    """Menu tolera emoji de número, pontuação e 'opção 1'."""

    def setUp(self):
        self.waha_client = MagicMock()
        self.waha_client.settings = MagicMock(session_name="test-session")
        self.service = BotService(waha_client=self.waha_client, email_dispatcher=MagicMock())

    def test_number_variants_select_the_option(self):
        for i, typed in enumerate(("1", "1️⃣", "1.", "1)", "*1*", "opção 1", "Opcao 1", " 1 - ")):
            with self.subTest(typed=typed):
                chat_id = f"55119100000{i:02d}@c.us"
                self.service.process_message(chat_id, typed, from_me=False)
                user = UserProfile.objects.get(phone_number=chat_id)
                self.assertEqual(user.conversation_state.current_action, "login_step_ra")

    def test_greetings_with_punctuation_open_the_menu(self):
        for i, typed in enumerate(("Oi!", "menu.", "Olá, tudo bem?", "bom dia!!", "Menu 👍")):
            with self.subTest(typed=typed):
                self.service.process_message(f"55119200000{i:02d}@c.us", typed, from_me=False)
                self.assertIn("Menu Principal", self.waha_client.send_message.call_args[0][1])

    def test_ra_digits_are_not_mistaken_for_a_menu_option(self):
        chat_id = "5511930000001@c.us"
        self.service.process_message(chat_id, "1", from_me=False)
        self.service.process_message(chat_id, "2576864", from_me=False)
        user = UserProfile.objects.get(phone_number=chat_id)
        self.assertEqual(user.conversation_state.flow_data["temp_ra"], "a2576864")
