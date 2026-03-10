"""
日志配置测试

测试日志配置和格式化功能
"""
import logging
from datetime import datetime, timezone
from logging.handlers import QueueHandler

from config import settings
from utils.logging_config import (
    UTCFormatter,
    _build_basic_auth_header,
    _build_loki_push_url,
    _create_loki_queue_handler,
    _stop_loki_listener,
    get_logger,
    setup_logging,
)


class TestUTCFormatter:
    """UTC 时间格式化器测试类"""
    
    def test_format_time_with_utc(self):
        """测试 UTC 时间格式化"""
        formatter = UTCFormatter()
        
        # 创建一个日志记录
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test message",
            args=(),
            exc_info=None
        )
        
        # 格式化时间
        formatted_time = formatter.formatTime(record)
        
        # 验证格式（ISO 8601）
        assert "T" in formatted_time
        assert "+" in formatted_time or "Z" in formatted_time
    
    def test_format_time_with_custom_format(self):
        """测试自定义时间格式"""
        formatter = UTCFormatter()
        
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test message",
            args=(),
            exc_info=None
        )
        
        # 使用自定义格式
        formatted_time = formatter.formatTime(record, datefmt="%Y-%m-%d %H:%M:%S")
        
        # 验证格式
        assert len(formatted_time) == 19  # YYYY-MM-DD HH:MM:SS
        assert formatted_time.count("-") == 2
        assert formatted_time.count(":") == 2


class TestLoggingSetup:
    """日志配置测试类"""
    
    def test_setup_logging_default(self):
        """测试默认日志配置"""
        setup_logging()
        
        # 获取根日志记录器
        root_logger = logging.getLogger()
        
        # 验证日志级别
        assert root_logger.level in (logging.DEBUG, logging.INFO)
        
        # 验证至少有一个处理器
        assert len(root_logger.handlers) > 0
    
    def test_setup_logging_with_level(self):
        """测试指定日志级别"""
        setup_logging(level="WARNING")
        
        root_logger = logging.getLogger()
        
        # 验证日志级别
        assert root_logger.level == logging.WARNING
    
    def test_get_logger(self):
        """测试获取日志记录器"""
        logger = get_logger("test_module")
        
        # 验证返回的是 Logger 实例
        assert isinstance(logger, logging.Logger)
        assert logger.name == "test_module"
    
    def test_logger_output(self, caplog):
        """测试日志输出"""
        logger = get_logger("test_output")
        
        with caplog.at_level(logging.INFO):
            logger.info("Test info message")
            logger.warning("Test warning message")
            logger.error("Test error message")
        
        # 验证日志记录
        assert "Test info message" in caplog.text
        assert "Test warning message" in caplog.text
        assert "Test error message" in caplog.text
    
    def test_logger_with_extra_fields(self, caplog):
        """测试带额外字段的日志"""
        logger = get_logger("test_extra")
        
        with caplog.at_level(logging.INFO):
            logger.info(
                "Test message with extra fields",
                extra={
                    "user_id": 123,
                    "action": "create_position"
                }
            )
        
        # 验证日志记录
        assert "Test message with extra fields" in caplog.text

    def test_build_loki_push_url(self):
        assert _build_loki_push_url("https://loki.example.com") == "https://loki.example.com/loki/api/v1/push"
        assert _build_loki_push_url("https://loki.example.com/") == "https://loki.example.com/loki/api/v1/push"
        assert _build_loki_push_url("") == ""

    def test_build_basic_auth_header(self):
        assert _build_basic_auth_header(None, None) is None
        assert _build_basic_auth_header("user", "pwd").startswith("Basic ")

    def test_create_loki_queue_handler_disabled(self, monkeypatch):
        monkeypatch.setattr(settings, "LOG_LOKI_ENABLED", False)
        handler = _create_loki_queue_handler(logging.INFO)
        assert handler is None

    def test_create_loki_queue_handler_enabled(self, monkeypatch):
        monkeypatch.setattr(settings, "LOG_LOKI_ENABLED", True)
        monkeypatch.setattr(settings, "LOG_LOKI_URL_ROOT", "https://loki.example.com")
        monkeypatch.setattr(settings, "LOG_LOKI_APP", "instantcontract-backend")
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
        monkeypatch.setattr("utils.logging_config._create_loki_queue_handler", lambda *_: None)
        root_logger = logging.getLogger()
        warning_messages = []

        def _capture_warning(msg, *args, **kwargs):
            warning_messages.append(msg % args if args else msg)

        monkeypatch.setattr(root_logger, "warning", _capture_warning)
        setup_logging(level="INFO")
        assert any("Loki 队列处理器创建失败" in msg for msg in warning_messages)


class TestErrorLogging:
    """错误日志测试类"""
    
    def test_log_exception(self, caplog):
        """测试异常日志记录"""
        logger = get_logger("test_exception")
        
        with caplog.at_level(logging.ERROR):
            try:
                raise ValueError("Test exception")
            except ValueError as e:
                logger.error(f"Caught exception: {e}", exc_info=True)
        
        # 验证日志记录
        assert "Caught exception" in caplog.text
        assert "ValueError" in caplog.text
    
    def test_log_with_traceback(self, caplog):
        """测试带堆栈跟踪的日志"""
        logger = get_logger("test_traceback")
        
        with caplog.at_level(logging.ERROR):
            try:
                # 创建一个嵌套的异常
                try:
                    raise ValueError("Inner exception")
                except ValueError:
                    raise RuntimeError("Outer exception")
            except RuntimeError as e:
                logger.error(
                    f"Error occurred: {e}",
                    exc_info=True,
                    extra={"error_type": type(e).__name__}
                )
        
        # 验证日志记录
        assert "Error occurred" in caplog.text
        assert "RuntimeError" in caplog.text
