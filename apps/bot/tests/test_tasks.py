"""Testes para apps/bot/tasks.py apos refatoracao para wrappers thin."""

from unittest.mock import MagicMock, patch

import pytest


class TestBeatScheduleRegistration:
    def test_check_waha_health_in_beat_schedule(self):
        import os

        import django

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "waha_bot.settings")
        django.setup()
        from django.conf import settings

        assert "check-waha-health" in settings.CELERY_BEAT_SCHEDULE
        entry = settings.CELERY_BEAT_SCHEDULE["check-waha-health"]
        assert entry["task"] == "apps.bot.tasks.check_waha_health"

    def test_check_waha_health_schedule_is_5_minutes(self):
        from django.conf import settings

        entry = settings.CELERY_BEAT_SCHEDULE["check-waha-health"]
        schedule = entry["schedule"]
        assert hasattr(schedule, "_orig_minute")
        assert str(schedule._orig_minute) == "*/5"

    def test_clean_old_health_checks_schedule_is_daily(self):
        from django.conf import settings

        entry = settings.CELERY_BEAT_SCHEDULE["clean-old-health-checks"]
        schedule = entry["schedule"]
        # daily = no day_of_week restriction (runs every day)
        assert str(schedule._orig_hour) == "2"
        assert str(schedule._orig_minute) == "0"
        # daily schedule has no day_of_week filter — uses default "*"
        assert str(schedule._orig_day_of_week) == "*"


class TestCheckWahaHealthTask:
    @patch("apps.bot.health.BotHealthMonitor")
    def test_task_delegates_to_check_and_reconnect(self, mock_monitor_cls):
        mock_monitor = MagicMock()
        mock_monitor.check_and_reconnect.return_value = {
            "status": "online",
            "session_status": "WORKING",
            "prev_was_ok": True,
            "curr_is_ok": True,
        }
        mock_monitor_cls.return_value = mock_monitor

        from apps.bot.tasks import check_waha_health

        result = check_waha_health()

        mock_monitor.check_and_reconnect.assert_called_once()
        assert result["status"] == "online"


class TestHealthMonitorReconnectFlow:
    @patch("apps.bot.tasks.attempt_waha_reconnect")
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    def test_attempt_reconnect_schedules_celery_retry_instead_of_sleep(
        self, mock_config, mock_client_cls, mock_reconnect_task
    ):
        """Verifica que attempt_reconnect usa Celery countdown em vez de time.sleep."""
        from apps.bot.health import BotHealthMonitor

        mock_config.get_active.return_value = MagicMock()
        mock_client = MagicMock()
        mock_client.get_session_status.return_value = "FAILED"
        mock_client.restart_session.return_value = False
        mock_client_cls.return_value = mock_client

        monitor = BotHealthMonitor()
        result = monitor.attempt_reconnect(attempt=1)

        assert result is False
        # Deve agendar próxima tentativa via Celery, não bloquear com sleep
        mock_reconnect_task.apply_async.assert_called_once_with(
            kwargs={"attempt": 2},
            countdown=30,
        )

    @patch("apps.bot.tasks.attempt_waha_reconnect")
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    def test_attempt_reconnect_returns_true_on_success(
        self, mock_config, mock_client_cls, mock_reconnect_task
    ):
        from apps.bot.health import BotHealthMonitor

        mock_config.get_active.return_value = MagicMock()
        mock_client = MagicMock()
        mock_client.get_session_status.return_value = "FAILED"
        mock_client.restart_session.return_value = True
        mock_client_cls.return_value = mock_client

        monitor = BotHealthMonitor()
        result = monitor.attempt_reconnect(attempt=1)

        assert result is True
        mock_reconnect_task.apply_async.assert_not_called()

    @patch("apps.bot.tasks.attempt_waha_reconnect")
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    def test_attempt_reconnect_last_attempt_does_not_schedule_more(
        self, mock_config, mock_client_cls, mock_reconnect_task
    ):
        from apps.bot.health import BotHealthMonitor

        mock_config.get_active.return_value = MagicMock()
        mock_client = MagicMock()
        mock_client.get_session_status.return_value = "FAILED"
        mock_client.restart_session.return_value = False
        mock_client_cls.return_value = mock_client

        monitor = BotHealthMonitor()
        # attempt=3 is the last one (reconnect_backoff has 3 entries)
        result = monitor.attempt_reconnect(attempt=3)

        assert result is False
        mock_reconnect_task.apply_async.assert_not_called()

    @patch("apps.bot.health.send_offline_alert_email")
    @patch("apps.bot.health.BotHealthMonitor.attempt_reconnect", return_value=False)
    @patch("apps.bot.health.BotHealthMonitor.check_bot_status")
    @patch("apps.bot.health.cache")
    def test_check_and_reconnect_alerts_after_two_failures(
        self, mock_cache, mock_check_status, _mock_reconnect, mock_alert
    ):
        from apps.bot.health import BotHealthMonitor

        offline_status = {"status": "offline"}
        mock_cache.get.side_effect = lambda key: (
            None if key == "waha_alert_sent" else offline_status
        )
        mock_check_status.return_value = {
            "status": "offline",
            "session_status": "STOPPED",
            "error_message": "Conexao recusada",
            "response_time": None,
        }

        monitor = BotHealthMonitor(session_name="default")
        monitor.check_and_reconnect()

        mock_alert.assert_called_once()


class TestReconnectRespectsSessionState:
    """A recuperação só reinicia sessões quebradas: reiniciar durante o
    pareamento invalidaria o QR que o operador está escaneando."""

    def _monitor_with_status(self, mock_config, mock_client_cls, status):
        from apps.bot.health import BotHealthMonitor

        mock_config.get_active.return_value = MagicMock()
        mock_client = MagicMock()
        mock_client.get_session_status.return_value = status
        mock_client.restart_session.return_value = True
        mock_client_cls.return_value = mock_client
        return BotHealthMonitor(), mock_client

    @patch("apps.bot.tasks.attempt_waha_reconnect")
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    def test_failed_session_is_restarted(self, mock_config, mock_client_cls, mock_task):
        monitor, client = self._monitor_with_status(mock_config, mock_client_cls, "FAILED")
        assert monitor.attempt_reconnect(attempt=1) is True
        client.restart_session.assert_called_once()
        client.start_session.assert_not_called()

    @patch("apps.bot.tasks.attempt_waha_reconnect")
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    def test_working_session_is_left_alone(self, mock_config, mock_client_cls, mock_task):
        monitor, client = self._monitor_with_status(mock_config, mock_client_cls, "WORKING")
        assert monitor.attempt_reconnect(attempt=1) is True
        client.restart_session.assert_not_called()

    @pytest.mark.parametrize("status", ["SCAN_QR_CODE", "STARTING"])
    @patch("apps.bot.tasks.attempt_waha_reconnect")
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    def test_pairing_or_starting_session_is_not_restarted(
        self, mock_config, mock_client_cls, mock_task, status
    ):
        monitor, client = self._monitor_with_status(mock_config, mock_client_cls, status)
        assert monitor.attempt_reconnect(attempt=1) is False
        client.restart_session.assert_not_called()
        mock_task.apply_async.assert_not_called()


class TestOfflineAlertOncePerOutage:
    """A chave de alerta dura 24h (ver test_health.TestAlertThrottle) e some quando o bot volta."""

    @patch("apps.bot.health.send_offline_alert_email")
    @patch("apps.bot.health.BotHealthMonitor.check_bot_status")
    @patch("apps.bot.health.cache")
    def test_recovery_clears_alert_flag(self, mock_cache, mock_check, mock_alert):
        from apps.bot.health import ALERT_THROTTLE_KEY, BotHealthMonitor

        mock_cache.get.return_value = {"status": "offline"}
        mock_check.return_value = {"status": "online", "session_status": "WORKING"}

        BotHealthMonitor().check_and_reconnect()

        mock_cache.delete.assert_called_once_with(ALERT_THROTTLE_KEY)
        mock_alert.assert_not_called()


class TestSendConfirmationTask:
    @patch("apps.bot.email_service.send_confirmation_email_to_user")
    def test_send_confirmation_email_delegates_to_service(self, mock_service):
        mock_service.return_value = {"status": "sent", "user_id": 10, "email": "x@utfpr.edu"}

        from apps.bot.tasks import send_confirmation_email

        result = send_confirmation_email(user_id=10)

        mock_service.assert_called_once_with(10)
        assert result["status"] == "sent"


class TestNotifyStudentConfirmedWhatsapp:
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    @patch("apps.bot.models.ConversationState")
    @patch("apps.users.models.UserProfile")
    def test_sends_message_when_student_confirmed(
        self, mock_profile_cls, mock_conv_cls, mock_config_cls, mock_client_cls
    ):
        mock_profile = MagicMock()
        mock_profile.pk = 1
        mock_profile.phone_number = "5541999999999@c.us"
        mock_profile.email = "aluno@alunos.utfpr.edu.br"
        mock_profile.is_authenticated_utfpr = True
        mock_profile.email_verified = True
        mock_profile_cls.objects.get.return_value = mock_profile

        mock_conv = MagicMock()
        mock_conv_cls.objects.get_or_create.return_value = (mock_conv, False)

        mock_config_cls.get_active.return_value = MagicMock()
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client

        from apps.bot.tasks import notify_student_confirmed_whatsapp

        result = notify_student_confirmed_whatsapp(user_profile_id=1)

        mock_client.send_message.assert_called_once()
        assert result["status"] == "sent"
        assert result["user_id"] == 1

    @patch("apps.users.models.UserProfile")
    def test_skips_when_not_confirmed(self, mock_profile_cls):
        mock_profile = MagicMock()
        mock_profile.is_authenticated_utfpr = False
        mock_profile.email_verified = False
        mock_profile_cls.objects.get.return_value = mock_profile

        from apps.bot.tasks import notify_student_confirmed_whatsapp

        result = notify_student_confirmed_whatsapp(user_profile_id=1)

        assert result["status"] == "skipped"
        assert result["reason"] == "not_confirmed"


class TestEmailService:
    @patch("apps.bot.email_service.send_transactional_email")
    def test_offline_alert_delegates_to_transactional_email(self, mock_send):
        mock_send.return_value = {"status": "sent", "provider": "resend", "message_id": "test-id"}

        from apps.bot.email_service import send_offline_alert_email

        send_offline_alert_email(
            session_name="default",
            current_status="offline",
            reconnect_attempted=True,
            reconnect_success=False,
        )

        mock_send.assert_called_once()
        assert mock_send.call_args.kwargs.get("event_type") == "offline_alert"


class TestNotifyCompanyApprovedTask:
    @patch("apps.bot.proactive.ProactiveNotifier")
    def test_delegates_to_notifier(self, mock_notifier_cls):
        mock_notifier = MagicMock()
        mock_notifier.notify_company_approved.return_value = {
            "status": "sent",
            "company_id": 5,
            "notified": 1,
        }
        mock_notifier_cls.return_value = mock_notifier

        from apps.bot.tasks import notify_company_approved_whatsapp

        result = notify_company_approved_whatsapp(company_id=5)

        mock_notifier.notify_company_approved.assert_called_once()
        assert result["status"] == "sent"
        assert result["notified"] == 1


class TestProactiveNotifierCompanyApproved:
    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    @patch("apps.users.models.UserProfile")
    @patch("apps.jobs.models.company.Company")
    def test_sends_to_linked_whatsapp(
        self, mock_company_cls, mock_profile_cls, mock_config_cls, mock_client_cls
    ):
        mock_company = MagicMock()
        mock_company.nome = "ACME"
        mock_company_cls.objects.get.return_value = mock_company

        mock_profile = MagicMock()
        mock_profile.phone_number = "5541999999999@c.us"

        qs = MagicMock()
        qs.exists.return_value = True
        qs.__iter__.return_value = iter([mock_profile])
        mock_profile_cls.objects.filter.return_value.exclude.return_value = qs

        mock_config_cls.get_active.return_value = MagicMock()
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client

        from apps.bot.proactive import ProactiveNotifier

        result = ProactiveNotifier().notify_company_approved(
            company_id=5, portal_base_url="https://portal.example"
        )

        mock_client.send_message.assert_called_once()
        assert result["status"] == "sent"
        assert result["notified"] == 1
        # O aviso de aprovação leva a empresa ao painel (não aos dados cadastrais).
        sent_text = mock_client.send_message.call_args[0][1]
        assert "https://portal.example/empresas/painel/" in sent_text

    @patch("apps.users.models.UserProfile")
    @patch("apps.jobs.models.company.Company")
    def test_skips_when_no_whatsapp_linked(self, mock_company_cls, mock_profile_cls):
        mock_company_cls.objects.get.return_value = MagicMock()

        qs = MagicMock()
        qs.exists.return_value = False
        mock_profile_cls.objects.filter.return_value.exclude.return_value = qs

        from apps.bot.proactive import ProactiveNotifier

        result = ProactiveNotifier().notify_company_approved(company_id=5)

        assert result["status"] == "skipped"
        assert result["reason"] == "no_whatsapp_linked"

    @patch("apps.jobs.models.company.Company")
    def test_skips_when_company_not_found(self, mock_company_cls):
        class CompanyDoesNotExistError(Exception):
            pass

        mock_company_cls.DoesNotExist = CompanyDoesNotExistError
        mock_company_cls.objects.get.side_effect = CompanyDoesNotExistError()

        from apps.bot.proactive import ProactiveNotifier

        result = ProactiveNotifier().notify_company_approved(company_id=999)

        assert result["status"] == "skipped"
        assert result["reason"] == "company_not_found"


class ProcessWebhookMessageRetryTests:
    """O retry da task nao pode reenviar respostas que ja sairam."""

    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    @patch("apps.bot.services.BotService")
    def test_no_retry_when_reply_already_sent(self, mock_service, _mock_config, _mock_client):
        from apps.bot.tasks import process_webhook_message

        def reply_then_fail(chat_id, body, from_me):
            client = mock_service.call_args.kwargs["waha_client"]
            client.send_message(chat_id, "resposta parcial")
            raise RuntimeError("falha depois de responder")

        mock_service.return_value.process_message.side_effect = reply_then_fail

        with patch.object(process_webhook_message, "retry") as mock_retry:
            result = process_webhook_message.run("5511999999999@c.us", "menu")

        mock_retry.assert_not_called()
        assert result["status"] == "failed"

    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    @patch("apps.bot.services.BotService")
    def test_retries_when_nothing_was_sent(self, mock_service, _mock_config, _mock_client):
        from apps.bot.tasks import process_webhook_message

        mock_service.return_value.process_message.side_effect = RuntimeError("db indisponivel")

        with patch.object(process_webhook_message, "retry") as mock_retry:
            mock_retry.side_effect = RuntimeError("retry chamado")
            with pytest.raises(RuntimeError):
                process_webhook_message.run("5511999999999@c.us", "menu")

        mock_retry.assert_called_once()

    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    @patch("apps.bot.services.BotService")
    def test_bad_data_is_not_retried_and_user_is_told(self, mock_service, _config, mock_client):
        from django.db import DataError

        from apps.bot.tasks import process_webhook_message

        mock_service.return_value.process_message.side_effect = DataError("value too long")

        with patch.object(process_webhook_message, "retry") as mock_retry:
            result = process_webhook_message.run("5511999999999@c.us", "x")

        mock_retry.assert_not_called()
        assert result["status"] == "failed"
        chat_id, text = mock_client.return_value.send_message.call_args[0]
        assert chat_id == "5511999999999@c.us"
        assert "não consegui processar" in text

    @patch("infra.waha.client.WahaClient")
    @patch("apps.bot.models.BotConfiguration")
    @patch("apps.bot.services.BotService")
    def test_user_is_told_when_retries_run_out(self, mock_service, _config, mock_client):
        from apps.bot.tasks import process_webhook_message

        mock_service.return_value.process_message.side_effect = RuntimeError("db indisponivel")

        result = process_webhook_message.apply(
            args=["5511999999999@c.us", "x"], retries=process_webhook_message.max_retries
        ).get()

        assert result["status"] == "failed"
        assert "Digite *menu*" in mock_client.return_value.send_message.call_args[0][1]
