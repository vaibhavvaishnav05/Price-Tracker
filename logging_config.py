import logging
import logging.handlers
import os
from config import LogConfig


def setup_logging() -> None:
    os.makedirs(LogConfig.DIR, exist_ok=True)
    log_path = os.path.join(LogConfig.DIR, LogConfig.FILE_NAME)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Rotating file handler
    file_handler = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=LogConfig.MAX_BYTES,
        backupCount=LogConfig.BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    logging.basicConfig(
        level=getattr(logging, LogConfig.LEVEL.upper(), logging.INFO),
        handlers=[file_handler, console_handler],
    )
    logging.getLogger("playwright").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)    