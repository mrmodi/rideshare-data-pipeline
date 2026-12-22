"""Centralized logging utilities for the ride-sharing data pipeline."""

import logging

from src.config.settings import (
    DEFAULT_ENCODING,
    LOG_FILE,
    LOG_FORMAT,
    LOG_LEVEL,
)


def get_logger(name):
    """Return a configured logger for the specified module."""

    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False

    if logger.handlers:
        return logger

    LOG_FILE.parent.mkdir(parents=True,exist_ok=True)

    formatter = logging.Formatter(LOG_FORMAT)

# for terminal
    console_handler = logging.StreamHandler()
    console_handler.setLevel(LOG_LEVEL)
    console_handler.setFormatter(formatter)

# for file
    file_handler = logging.FileHandler(LOG_FILE,mode="a",encoding=DEFAULT_ENCODING)
    file_handler.setLevel(LOG_LEVEL)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger