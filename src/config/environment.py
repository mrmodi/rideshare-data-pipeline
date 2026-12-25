"""Read and validate database environment configuration."""

import os
from dotenv import load_dotenv
from src.config.settings import ENV_FILE

def get_environment_config():
    """Read and validate PostgreSQL connection settings."""

    load_dotenv(dotenv_path=ENV_FILE,override=False)

    required_variables = [
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD"
        ]

    config = {}
    missing_variables = []

    for variable in required_variables:
        value = os.getenv(variable)

        if value is None or not value.strip():

            missing_variables.append(variable)

        else:

            if variable == "DB_PASSWORD":
               config[variable] = value
            else:
               config[variable] = value.strip()

    if missing_variables:

        raise ValueError("Missing required environment variables: "+", ".join(missing_variables))

    # Convert port into an integer
    try:

        config["DB_PORT"] = int(config["DB_PORT"])

    except ValueError:

        raise ValueError("DB_PORT must be an integer") from None

    # Validate port range
    if not 1<= config["DB_PORT"] <= 65535:

        raise ValueError("DB_PORT must be between 1 and 65535")

    return config