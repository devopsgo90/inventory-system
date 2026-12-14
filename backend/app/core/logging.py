"""Structured JSON logging with request-id correlation (NFR-07)."""

from __future__ import annotations

import contextvars
import json
import logging
import sys

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SENSITIVE_KEYS = {"password", "token", "authorization", "cookie", "secret", "refresh_token"}


def set_request_id(rid: str) -> None:
    _request_id.set(rid)


def get_request_id() -> str:
    return _request_id.get()


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": get_request_id(),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        extra = getattr(record, "extra_fields", None)
        if extra:
            for k, v in extra.items():
                if k.lower() in _SENSITIVE_KEYS:
                    v = "***"
                payload[k] = v
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Quiet noisy access logs; we log requests ourselves via middleware.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def log_extra(logger: logging.Logger, level: str, message: str, **fields: object) -> None:
    logger.log(
        getattr(logging, level.upper()), message, extra={"extra_fields": fields}
    )
