"""Price Engine logging configuration tests."""

import logging
from logging.handlers import QueueHandler

from config import settings
from logging_config import (
    _build_basic_auth_header,
    _build_loki_push_url,
    _create_loki_queue_handler,
    _stop_loki_listener,
    setup_logging,
)


class TestLoggingConfig:
    def test_build_loki_push_url(self):
        assert _build_loki_push_url("https://loki.example.com") == "https://loki.example.com/loki/api/v1/push"
        assert _build_loki_push_url("https://loki.example.com/") == "https://loki.example.com/loki/api/v1/push"
        assert _build_loki_push_url("") == ""

    def test_build_basic_auth_header(self):
        assert _build_basic_auth_header(None, None) is None
        assert _build_basic_auth_header("user", "pwd").startswith("Basic ")

    def test_create_loki_queue_handler_disabled(self, monkeypatch):
        monkeypatch.setattr(settings, "LOG_LOKI_ENABLED", False)
        assert _create_loki_queue_handler(logging.INFO) is None

    def test_create_loki_queue_handler_enabled(self, monkeypatch):
        monkeypatch.setattr(settings, "LOG_LOKI_ENABLED", True)
        monkeypatch.setattr(settings, "LOG_LOKI_URL_ROOT", "https://loki.example.com")
        monkeypatch.setattr(settings, "LOG_LOKI_APP", "instantcontract-price-engine")
        monkeypatch.setattr(settings, "LOG_LOKI_ENV", "test")
        monkeypatch.setattr(settings, "LOG_LOKI_TIMEOUT_SECONDS", 1)
        monkeypatch.setattr(settings, "LOG_LOKI_USERNAME", None)
        monkeypatch.setattr(settings, "LOG_LOKI_PASSWORD", None)

        handler = _create_loki_queue_handler(logging.INFO)
        assert isinstance(handler, QueueHandler)
        _stop_loki_listener()

    def test_setup_logging_loki_fallback_warning(self, monkeypatch):
        monkeypatch.setattr(settings, "LOG_LOKI_ENABLED", True)
        monkeypatch.setattr(settings, "LOG_LOKI_URL_ROOT", "https://loki.example.com")
        monkeypatch.setattr("logging_config._create_loki_queue_handler", lambda *_: None)
        root_logger = logging.getLogger()
        warning_messages = []

        def _capture_warning(msg, *args, **kwargs):
            warning_messages.append(msg % args if args else msg)

        monkeypatch.setattr(root_logger, "warning", _capture_warning)
        setup_logging(level="INFO")

        assert any("Loki 队列处理器创建失败" in msg for msg in warning_messages)
