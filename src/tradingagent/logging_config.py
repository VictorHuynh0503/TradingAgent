"""
Logging configuration module for the trading agent
Provides simple JSON-based file logging with rotation
"""

import logging
import logging.handlers
import json
import os
from datetime import datetime


class JsonFormatter(logging.Formatter):
    """JSON formatter for structured logging"""

    def format(self, record):
        """Format log record as JSON"""
        payload = {
            'timestamp': datetime.fromtimestamp(record.created).isoformat(),
            'level': record.levelname,
            'module': record.name,
            'message': record.getMessage(),
            'function': record.funcName,
            'line': record.lineno,
        }
        if record.exc_info:
            payload['exception'] = self.formatException(record.exc_info)
        return json.dumps(payload)


def setup_logging(logfile=None, level=logging.INFO):
    """
    Setup simple JSON-based file logging for the trading agent

    Args:
        logfile: Path to log file (defaults to logs/trading.log)
        level: Logging level (defaults to INFO)

    Returns:
        logger: Configured root logger instance
    """
    if logfile is None:
        logfile = os.getenv("LOG_FILE", "logs/trading.log")

    # Ensure log directory exists
    log_dir = os.path.dirname(logfile)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    # Get or create root logger
    logger = logging.getLogger()
    logger.setLevel(level)

    # Clear any existing handlers to avoid duplicates
    logger.handlers.clear()

    # Create formatters
    json_fmt = JsonFormatter()
    console_fmt = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Rotating file handler (10MB per file, keep 10 backups)
    try:
        fh = logging.handlers.RotatingFileHandler(
            logfile,
            maxBytes=10_000_000,  # 10 MB
            backupCount=10,
            encoding='utf-8'
        )
        fh.setFormatter(json_fmt)
        fh.setLevel(logging.DEBUG)
        logger.addHandler(fh)
    except Exception as e:
        print(f"Warning: Failed to add file handler: {e}")

    # Console handler so MT5 connection / order errors are visible in run.bat
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(console_fmt)
    logger.addHandler(ch)

    logger.info("Logging initialized (logfile=%s)", logfile)
    return logger
