"""Reusable retry utilities with exponential backoff."""

import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import requests
from src.config.settings import (
    MAX_RETRIES,
    INITIAL_RETRY_DELAY,
    BACKOFF_MULTIPLIER,
    MAX_RETRY_DELAY,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

def calculate_retry_delay(retry_number):
    """Calculate the waiting time using exponential backoff."""

    if retry_number < 1:
        raise ValueError("Retry number must be at least 1")

    delay = INITIAL_RETRY_DELAY * (
        BACKOFF_MULTIPLIER ** (retry_number - 1)
    )

    return min(delay, MAX_RETRY_DELAY)

RETRYABLE_STATUS_CODES = {408,429,500,502,503,504,}

def is_retryable_error(error):
    """Determine whether a request failure should be retried."""

    if isinstance(error, requests.exceptions.SSLError):
        return False

    if isinstance(error, requests.exceptions.Timeout):
        return True

    if isinstance(error, requests.exceptions.ConnectionError):
        return True

    if isinstance(error, requests.exceptions.HTTPError):

        if error.response is not None:
            return error.response.status_code in RETRYABLE_STATUS_CODES

    return False

def get_retry_after(error):
    """Read the server's requested retry delay in seconds."""

    if not isinstance(error, requests.exceptions.HTTPError):
        return None

    response = error.response

    if response is None:
        return None

    retry_after = response.headers.get("Retry-After")

    if not retry_after:
        return None

    retry_after = retry_after.strip()

    # Handle delay expressed in seconds
    if retry_after.isascii() and retry_after.isdigit():
        return int(retry_after)

    # Handle delay expressed as an HTTP date
    try:
        retry_date = parsedate_to_datetime(retry_after)

        if retry_date.tzinfo is None:
            retry_date = retry_date.replace(tzinfo=timezone.utc)

        current_time = datetime.now(timezone.utc)

        delay = (retry_date - current_time).total_seconds()

        return max(0, delay)

    except (ValueError, TypeError, OverflowError):
        return None

def execute_with_retry(operation, operation_name):
    """Execute an operation with limited retries and exponential backoff."""

    max_attempts = MAX_RETRIES + 1

    for attempt in range(1, max_attempts + 1):

        try:
            result = operation()

             # Record successful recovery
            if attempt > 1:
                logger.info(
                    "%s succeeded on attempt %s of %s",
                    operation_name,
                    attempt,
                    max_attempts
                )

            return result

        except requests.exceptions.RequestException as error:

            error_name = type(error).__name__

            if not is_retryable_error(error):

                logger.error(
                    "%s failed with non-retryable error: %s",
                    operation_name,
                    error_name
                )

                raise

            if attempt >= max_attempts:

                logger.error(
                    "%s failed after %s attempts. Error: %s",
                    operation_name,
                    max_attempts,
                    error_name
                )

                raise

                        # Calculate exponential backoff
            delay = calculate_retry_delay(attempt)

            # Check server-provided waiting time
            retry_after = get_retry_after(error)

            if retry_after is not None:

                if retry_after > MAX_RETRY_DELAY:

                    logger.error(
                        "%s requested a delay of %.2f seconds, "
                        "exceeding the configured limit of %s seconds",
                        operation_name,
                        retry_after,
                        MAX_RETRY_DELAY
                    )

                    raise

                delay = max(delay, retry_after)

            # Record retry information
            logger.warning(
                "%s failed on attempt %s of %s. "
                "Error: %s. Retrying in %.2f seconds",
                operation_name,
                attempt,
                max_attempts,
                error_name,
                delay
            )

            # Wait before the next attempt
            time.sleep(delay)