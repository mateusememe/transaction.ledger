import json
import logging
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import format_trace_id

# Set up the basic logger abstracting structured logging
logger = logging.getLogger("transaction_ledger")
logger.setLevel(logging.INFO)

class JsonLoggingFormatter(logging.Formatter):
    """Custom JSON formatter for structured logging."""
    def format(self, record: logging.LogRecord) -> str:
        log_record = {
            "time": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "name": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "unknown")
        }
        if record.exc_info:
            log_record["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(log_record)

class CorrelationIdFilter(logging.Filter):
    """Injects correlation ID from current OTEL span into logs."""
    def filter(self, record: logging.LogRecord) -> bool:
        span_context = trace.get_current_span().get_span_context()
        if span_context.is_valid:
            record.correlation_id = format_trace_id(span_context.trace_id)
        else:
            record.correlation_id = getattr(record, "correlation_id", "unknown")
        return True

handler = logging.StreamHandler()
handler.setFormatter(JsonLoggingFormatter())
handler.addFilter(CorrelationIdFilter())

if not logger.handlers:
    logger.addHandler(handler)

def get_logger(name: str) -> logging.Logger:
    """Returns a pre-configured JSON logger."""
    return logger.getChild(name)

