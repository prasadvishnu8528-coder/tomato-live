import logging
import re

_TOKEN = re.compile(r"(token=)[^&\s\"']+")


class RedactTokenFilter(logging.Filter):
    """Keep WebSocket query-string tokens out of the server logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        def clean(value):
            if isinstance(value, str):
                return _TOKEN.sub(r"\1[redacted]", value)
            return value

        record.msg = clean(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(clean(arg) for arg in record.args)
        return True


def install_token_redaction() -> None:
    for name in ("uvicorn.error", "uvicorn.access"):
        target = logging.getLogger(name)
        if not any(isinstance(f, RedactTokenFilter) for f in target.filters):
            target.addFilter(RedactTokenFilter())
