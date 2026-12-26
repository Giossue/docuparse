import os
from pathlib import Path

import psycopg
import pytest


def read_env() -> dict[str, str]:
    file = Path(__file__).parent.parent / ".env"
    lines = file.read_text().splitlines() if file.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs} | dict(os.environ)


@pytest.fixture
def db():
    """Connection to the local development database. Always rolls back."""
    env = read_env()
    with psycopg.connect(
        host="127.0.0.1",
        port=env.get("DOCUPARSE_DB_PORT", "56432"),
        user="docuparse",
        password=env["DOCUPARSE_DB_PASSWORD"],
        dbname="docuparse",
        connect_timeout=5,
    ) as connection:
        yield connection
        connection.rollback()
