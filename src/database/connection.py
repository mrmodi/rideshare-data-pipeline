"""Reusable PostgreSQL connection helpers."""

from contextlib import closing

import psycopg2

from src.config.environment import get_environment_config
from src.config.settings import (
    DB_CONNECT_TIMEOUT,
    EXPECTED_DATABASE
)


def get_connection():
    """Open and return a validated PostgreSQL connection."""

    config = get_environment_config()

    if config["DB_NAME"] != EXPECTED_DATABASE:

        raise ValueError(
            f"Expected database: {EXPECTED_DATABASE}"
        )

    connection = psycopg2.connect(
        host=config["DB_HOST"],
        port=config["DB_PORT"],
        dbname=config["DB_NAME"],
        user=config["DB_USER"],
        password=config["DB_PASSWORD"],
        connect_timeout=DB_CONNECT_TIMEOUT
    )

    return connection


def check_database_connection():
    """Verify database connectivity and database identity."""

    try:

        with closing(get_connection()) as connection:

            with connection.cursor() as cursor:

                cursor.execute(
                    "SELECT current_database(), 1"
                )

                result = cursor.fetchone()

                return result == (EXPECTED_DATABASE, 1)

    except psycopg2.Error:

        return False