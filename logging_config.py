import json
import logging
import os
import re
from collections.abc import Mapping
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path


REDACTED = "[REDACTED]"
request_id_context = ContextVar("incidentiq_request_id", default="-")
correlation_id_context = ContextVar("incidentiq_correlation_id", default="-")

_SENSITIVE_KEYS = {
    "password",
    "passwd",
    "pwd",
    "authorization",
    "proxyauthorization",
    "token",
    "accesstoken",
    "refreshtoken",
    "apikey",
    "xapikey",
    "clientsecret",
    "secret",
    "cardnumber",
    "pan",
    "cvv",
    "cvc",
    "securitycode",
    "ssn",
    "email",
    "phone",
}
_SENSITIVE_TEXT_KEY_PATTERN = (
    r"password|passwd|pwd|authorization|proxy[_-]?authorization|"
    r"access[_-]?token|refresh[_-]?token|token|x?[_-]?api[_-]?key|"
    r"client[_-]?secret|secret|card[_-]?number|pan|cvv|cvc|"
    r"security[_-]?code|ssn|email|phone"
)
_SENSITIVE_TEXT_RE = re.compile(
    rf"(?i)([\"']?(?:{_SENSITIVE_TEXT_KEY_PATTERN})[\"']?\s*[:=]\s*)"
    r"(\"[^\"]*\"|'[^']*'|Bearer\s+[^\s,;&]+|[^\s,;&]+)"
)
_BEARER_TOKEN_RE = re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/-]+=*")
_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")


def _normalized_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _mask_text(value):
    value = _SENSITIVE_TEXT_RE.sub(rf"\1{REDACTED}", value)
    return _BEARER_TOKEN_RE.sub(rf"\1{REDACTED}", value)


def mask_sensitive_data(value):
    """Return a copy of structured data with common secrets and PII masked."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if _normalized_key(key) in _SENSITIVE_KEYS else mask_sensitive_data(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [mask_sensitive_data(item) for item in value]
    if isinstance(value, tuple):
        return [mask_sensitive_data(item) for item in value]
    if isinstance(value, str):
        return _mask_text(value)
    return value


def normalize_request_id(value):
    """Accept only short, printable IDs that are safe to log and echo."""
    if not value:
        return None
    value = value.strip()
    if not _REQUEST_ID_RE.fullmatch(value):
        return None
    return value


class RequestContextFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_context.get()
        record.correlation_id = correlation_id_context.get()
        return True


class JsonFormatter(logging.Formatter):
    _standard_fields = set(logging.makeLogRecord({}).__dict__) | {
        "asctime",
        "message",
    }

    def format(self, record):
        timestamp = datetime.fromtimestamp(record.created, timezone.utc).isoformat(
            timespec="milliseconds"
        )
        payload = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": _mask_text(record.getMessage()),
            "request_id": getattr(record, "request_id", "-"),
            "correlation_id": getattr(record, "correlation_id", "-"),
        }

        for key, value in record.__dict__.items():
            if key not in self._standard_fields and not key.startswith("_"):
                payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack_info"] = self.formatStack(record.stack_info)

        return json.dumps(mask_sensitive_data(payload), ensure_ascii=False, default=str)


LOGGER = logging.getLogger("incidentiq")
DEFAULT_LOG_DIRECTORY = Path(__file__).resolve().parent / "logs"


def configure_logging(
    log_dir=None,
    log_level=None,
    max_bytes=None,
    backup_count=None,
):
    """Configure JSON console logs and a size-rotated persistent log file."""
    if log_dir is None:
        log_dir = os.getenv("INCIDENTIQ_LOG_DIR", str(DEFAULT_LOG_DIRECTORY))
    if log_level is None:
        log_level = os.getenv("INCIDENTIQ_LOG_LEVEL", "INFO")
    if max_bytes is None:
        max_bytes = int(os.getenv("INCIDENTIQ_LOG_MAX_BYTES", str(10 * 1024 * 1024)))
    if backup_count is None:
        backup_count = int(os.getenv("INCIDENTIQ_LOG_BACKUP_COUNT", "5"))

    if isinstance(log_level, str):
        level = getattr(logging, log_level.upper(), None)
        if not isinstance(level, int):
            raise ValueError(f"Invalid INCIDENTIQ_LOG_LEVEL: {log_level}")
    else:
        level = log_level
    if max_bytes <= 0:
        raise ValueError("max_bytes must be greater than zero")
    if backup_count < 0:
        raise ValueError("backup_count cannot be negative")

    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    for handler in LOGGER.handlers[:]:
        LOGGER.removeHandler(handler)
        handler.close()
    LOGGER.filters.clear()
    LOGGER.addFilter(RequestContextFilter())
    LOGGER.setLevel(level)
    LOGGER.propagate = False

    formatter = JsonFormatter()
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        log_dir / "incidentiq.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
        delay=True,
    )
    file_handler.setFormatter(formatter)

    LOGGER.addHandler(console_handler)
    LOGGER.addHandler(file_handler)
    return LOGGER


def log_event(event, *, level=logging.INFO, exc_info=False, **fields):
    extra = {"event": event, "service": "payments"}
    extra.update(fields)
    LOGGER.log(level, event, extra=extra, exc_info=exc_info)
