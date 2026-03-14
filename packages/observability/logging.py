import logging
import sys
from pythonjsonlogger import jsonlogger


class RedactPIIFilter(logging.Filter):
    REDACT_KEYS = {'authorization', 'password', 'token', 'api_key', 'secret'}

    def filter(self, record: logging.LogRecord) -> bool:
        msg = str(record.getMessage())
        for key in self.REDACT_KEYS:
            if key in msg.lower():
                record.msg = '[REDACTED_SENSITIVE_LOG]'
                record.args = ()
                break
        return True


def setup_logging(level: str = 'INFO') -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    formatter = jsonlogger.JsonFormatter(
        '%(asctime)s %(levelname)s %(name)s %(message)s %(pathname)s %(lineno)d'
    )
    handler.setFormatter(formatter)
    handler.addFilter(RedactPIIFilter())
    root.addHandler(handler)
