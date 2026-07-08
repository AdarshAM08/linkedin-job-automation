"""
Centralized logging configuration.

Provides a single `get_logger` function so every module logs consistently
to both the console and a rotating log file under logs/automation.log.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def get_logger(name: str, log_dir: Path, log_filename: str = "automation.log") -> logging.Logger:
    """
    Create (or retrieve) a configured logger.

    Args:
        name: Logger name, typically __name__ of the calling module.
        log_dir: Directory where the log file should be written.
        log_filename: Name of the log file.

    Returns:
        A configured logging.Logger instance.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / log_filename

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # Avoid adding duplicate handlers if the logger is fetched multiple times
    if not logger.handlers:
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # Rotating file handler: keeps log files from growing unbounded
        file_handler = RotatingFileHandler(
            log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)

        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(console_handler)

    return logger

import time
from contextlib import asynccontextmanager

@asynccontextmanager
async def log_stage(logger: logging.Logger, action_name: str, get_page=None):
    """
    Async context manager to standardize logging for every automation stage.
    Prints START, SUCCESS, FAILURE, Duration, URL, Title, and Error Reason.
    """
    logger.info(f"START: {action_name}")
    start_time = time.time()

    try:
        yield
        duration = time.time() - start_time
        page = get_page() if get_page else None
        if page:
            try:
                url = page.url
                title = await page.title()
                logger.info(f"SUCCESS: {action_name} | Duration: {duration:.2f}s | Current URL: {url} | Page Title: {title}")
            except Exception:
                logger.info(f"SUCCESS: {action_name} | Duration: {duration:.2f}s")
        else:
            logger.info(f"SUCCESS: {action_name} | Duration: {duration:.2f}s")
    except Exception as e:
        duration = time.time() - start_time
        page = get_page() if get_page else None
        if page:
            try:
                url = page.url
                title = await page.title()
                logger.error(f"FAILURE: {action_name} | Duration: {duration:.2f}s | Error Reason: {str(e)} | Current URL: {url} | Page Title: {title}")
            except Exception:
                logger.error(f"FAILURE: {action_name} | Duration: {duration:.2f}s | Error Reason: {str(e)}")
        else:
            logger.error(f"FAILURE: {action_name} | Duration: {duration:.2f}s | Error Reason: {str(e)}")
        raise
