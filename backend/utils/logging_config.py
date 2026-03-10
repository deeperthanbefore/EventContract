"""
日志配置模块

提供统一的日志配置和格式化，并支持通过 HTTP 推送到 Loki。
"""
import atexit
import base64
import json
import logging
import sys
from datetime import datetime, timezone
from logging.handlers import QueueHandler, QueueListener
from queue import Queue
from typing import Dict, Optional
from urllib import request

from config import settings


_LOKI_LISTENER: Optional[QueueListener] = None


class UTCFormatter(logging.Formatter):
    """UTC 时间格式化器。"""

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.isoformat()


class LokiHTTPHandler(logging.Handler):
    """通过 HTTP 推送日志到 Loki。"""

    def __init__(self, url: str, tags: Dict[str, str], timeout_seconds: int, auth_header: Optional[str] = None):
        super().__init__()
        self.url = url
        self.tags = tags
        self.timeout_seconds = timeout_seconds
        self.auth_header = auth_header

    def emit(self, record: logging.LogRecord) -> None:
        try:
            line = self.format(record)
            tags = dict(self.tags)
            dynamic_tags = getattr(record, "tags", None)
            if isinstance(dynamic_tags, dict):
                for key, value in dynamic_tags.items():
                    tags[str(key)] = str(value)

            payload = {
                "streams": [
                    {
                        "stream": tags,
                        "values": [[str(int(record.created * 1_000_000_000)), line]],
                    }
                ]
            }

            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if self.auth_header:
                headers["Authorization"] = self.auth_header

            req = request.Request(self.url, data=data, headers=headers, method="POST")
            with request.urlopen(req, timeout=self.timeout_seconds):
                return
        except Exception:
            self.handleError(record)


def _build_loki_push_url(url_root: str) -> str:
    base = (url_root or "").strip()
    if not base:
        return ""
    return f"{base.rstrip('/')}/loki/api/v1/push"


def _build_basic_auth_header(username: Optional[str], password: Optional[str]) -> Optional[str]:
    if not username or not password:
        return None
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("utf-8")
    return f"Basic {token}"


def _stop_loki_listener() -> None:
    global _LOKI_LISTENER
    if _LOKI_LISTENER is not None:
        try:
            _LOKI_LISTENER.stop()
        except Exception:
            pass
        _LOKI_LISTENER = None


def _create_loki_queue_handler(log_level: int) -> Optional[QueueHandler]:
    global _LOKI_LISTENER

    if not settings.LOG_LOKI_ENABLED:
        return None

    push_url = _build_loki_push_url(settings.LOG_LOKI_URL_ROOT)
    if not push_url:
        return None

    tags = {
        "app": settings.LOG_LOKI_APP,
        "env": settings.LOG_LOKI_ENV,
    }
    auth_header = _build_basic_auth_header(settings.LOG_LOKI_USERNAME, settings.LOG_LOKI_PASSWORD)

    loki_handler = LokiHTTPHandler(
        url=push_url,
        tags=tags,
        timeout_seconds=settings.LOG_LOKI_TIMEOUT_SECONDS,
        auth_header=auth_header,
    )
    loki_handler.setLevel(log_level)
    loki_handler.setFormatter(
        UTCFormatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    queue: Queue = Queue(-1)
    queue_handler = QueueHandler(queue)
    queue_handler.setLevel(log_level)
    _LOKI_LISTENER = QueueListener(queue, loki_handler, respect_handler_level=True)
    _LOKI_LISTENER.start()

    return queue_handler


def setup_logging(level: Optional[str] = None, log_file: Optional[str] = None) -> None:
    """配置应用日志。"""
    _stop_loki_listener()

    if level is None:
        level = "DEBUG" if settings.DEBUG else "INFO"

    log_level = getattr(logging, level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.handlers.clear()

    formatter = UTCFormatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    root_logger.info("[LOG_SETUP] 控制台日志处理器初始化完成: level=%s", level.upper())

    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(log_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
        root_logger.info("[LOG_SETUP] 文件日志处理器已启用: log_file=%s", log_file)

    if settings.LOG_LOKI_ENABLED:
        push_url = _build_loki_push_url(settings.LOG_LOKI_URL_ROOT)
        if not push_url:
            root_logger.warning("[LOG_SETUP] Loki 已启用但 URL 根地址为空，跳过接入。")
        else:
            try:
                queue_handler = _create_loki_queue_handler(log_level)
                if queue_handler is not None:
                    root_logger.addHandler(queue_handler)
                    root_logger.info(
                        "[LOG_SETUP] Loki HTTP 推送已启用: push_url=%s, app=%s, env=%s, timeout=%ss",
                        push_url,
                        settings.LOG_LOKI_APP,
                        settings.LOG_LOKI_ENV,
                        settings.LOG_LOKI_TIMEOUT_SECONDS,
                    )
                else:
                    root_logger.warning("[LOG_SETUP] Loki 队列处理器创建失败，已降级为本地日志输出。")
            except Exception as exc:
                root_logger.warning(
                    "[LOG_SETUP] Loki 日志处理器初始化失败，已降级为本地日志输出: %s",
                    exc,
                    exc_info=True,
                )

    logging.getLogger("uvicorn").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    root_logger.info(
        "[LOG_SETUP] 日志配置完成: level=%s, debug=%s, log_file=%s, loki_enabled=%s",
        level,
        settings.DEBUG,
        log_file or "None",
        settings.LOG_LOKI_ENABLED,
    )


def get_logger(name: str) -> logging.Logger:
    """获取指定名称的日志记录器。"""
    return logging.getLogger(name)


atexit.register(_stop_loki_listener)

# # 在模块导入时自动配置日志
# setup_logging()
