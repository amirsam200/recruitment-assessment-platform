import logging
import re
import sys

from .support_events import recent_support_events

ERROR_LOGGER_NAME = "okala.errors"
_CANDIDATE_TOKEN = re.compile(r"(/candidate-links/)[^/?#]+")


def mask_candidate_token(path: str) -> str:
    """Replace a candidate link token in a URL path with ***."""
    return _CANDIDATE_TOKEN.sub(r"\1***", path)


class CandidateTokenFilter(logging.Filter):
    """Mask candidate link tokens in uvicorn access log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (args[0], args[1], mask_candidate_token(args[2]), args[3], args[4])
        return True


def setup_logging() -> None:
    """Configure app loggers. Safe to call more than once."""
    okala_logger = logging.getLogger("okala")
    okala_logger.setLevel(logging.INFO)
    if not okala_logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        okala_logger.addHandler(handler)

    error_logger = logging.getLogger(ERROR_LOGGER_NAME)
    if recent_support_events not in error_logger.handlers:
        error_logger.addHandler(recent_support_events)

    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, CandidateTokenFilter) for f in access_logger.filters):
        access_logger.addFilter(CandidateTokenFilter())
