"""
Logging configuration module for the trading bot
Provides structured logging with Redis and file handlers
"""

import logging
import logging.handlers
import json
import time
import os


class RedisHandler(logging.Handler):
    """Custom logging handler that pushes logs to Redis"""

    def __init__(self, redis_url="redis://127.0.0.1:6379/0", key="trading_logs"):
        super().__init__()
        self.redis = None
        self.redis_url = redis_url
        self.key = key
        self._initialize_redis()

    def _initialize_redis(self):
        """Initialize Redis connection with error handling"""
        try:
            import redis
            self.redis = redis.from_url(self.redis_url)
            # Test connection
            self.redis.ping()
        except ImportError:
            logging.warning("Redis package not installed. RedisHandler will be disabled.")
            self.redis = None
        except Exception as e:
            logging.warning(f"Failed to connect to Redis at {self.redis_url}: {e}")
            self.redis = None

    def emit(self, record):
        """Emit a log record to Redis"""
        if not self.redis:
            return

        try:
            msg = self.format(record)
            # Use XADD for streams (requires Redis >=5), fallback to RPUSH
            try:
                self.redis.xadd(self.key, {'msg': msg, 'ts': str(int(time.time() * 1000))})
            except Exception:
                self.redis.rpush(self.key, msg)
        except Exception:
            self.handleError(record)


class JsonFormatter(logging.Formatter):
    """JSON formatter for structured logging"""

    def format(self, record):
        """Format log record as JSON"""
        payload = {
            'ts': int(record.created * 1000),
            'level': record.levelname,
            'module': record.name,
            'message': record.getMessage(),
        }
        if record.exc_info:
            payload['exc'] = self.formatException(record.exc_info)
        return json.dumps(payload)


def setup_logging(redis_url=None, logfile=None, level=logging.INFO):
    """
    Setup logging configuration for the trading bot

    Args:
        redis_url: Redis connection URL (defaults to env var REDIS_URL or localhost)
        logfile: Path to log file (defaults to logs/trading.log)
        level: Logging level (defaults to INFO)
    """
    if redis_url is None:
        redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")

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

    # Rotating file handler
    try:
        fh = logging.handlers.RotatingFileHandler(
            logfile,
            maxBytes=10_000_000,  # 10MB
            backupCount=10
        )
        fh.setFormatter(json_fmt)
        fh.setLevel(logging.DEBUG)
        logger.addHandler(fh)
    except Exception as e:
        print(f"Warning: Failed to add file handler: {e}")

    # Redis handler
    try:
        rh = RedisHandler(redis_url=redis_url, key="trading:logs")
        rh.setFormatter(json_fmt)
        rh.setLevel(logging.INFO)
        logger.addHandler(rh)
    except Exception as e:
        logger.warning(f"Failed to add Redis handler: {e}")

    # Console handler (optional; INFO and above)
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(console_fmt)
    logger.addHandler(ch)

    return logger
