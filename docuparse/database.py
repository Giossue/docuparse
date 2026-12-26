"""Connections and migrations."""

import os
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).parent.parent
AGENT_ROLE = "docuparse_agent"


def settings() -> dict[str, str]:
    """Values from .env, overridden by the environment."""
    file = ROOT / ".env"
    lines = file.read_text("utf-8").splitlines() if file.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs} | dict(os.environ)


def _connect(user: str, password: str, database: str, **options) -> psycopg.Connection:
    return psycopg.connect(
        host="127.0.0.1",
        port=settings().get("DOCUPARSE_DB_PORT", "56432"),
        user=user,
        password=password,
        dbname=database,
        connect_timeout=5,
        **options,
    )


def connect_admin(database: str = "docuparse", **options) -> psycopg.Connection:
    """Owner connection: bypasses row security. Only for migrations and ingestion."""
    return _connect("docuparse", settings()["DOCUPARSE_DB_PASSWORD"], database, **options)


def connect_agent(client: int, database: str = "docuparse") -> psycopg.Connection:
    """Read-only connection that sees a single client."""
    return _connect(
        AGENT_ROLE,
        settings()["DOCUPARSE_AGENT_PASSWORD"],
        database,
        options=f"-c docuparse.client_id={int(client)} -c default_transaction_read_only=on",
    )


def migrate(connection: psycopg.Connection) -> list[str]:
    """Apply pending migrations and return their names."""
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('docuparse.migrate'))")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS public.docuparse_migration"
            " (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied = {name for (name,) in connection.execute("SELECT name FROM public.docuparse_migration")}
        pending = [f for f in sorted((ROOT / "db/migrations").glob("*.sql")) if f.name not in applied]
        for file in pending:
            connection.execute(file.read_text("utf-8"))
            connection.execute("INSERT INTO public.docuparse_migration (name) VALUES (%s)", (file.name,))
        connection.execute(
            sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(AGENT_ROLE), sql.Literal(settings()["DOCUPARSE_AGENT_PASSWORD"])
            )
        )
    return [file.name for file in pending]


if __name__ == "__main__":
    with connect_admin() as admin:
        print("\n".join(migrate(admin)) or "Nothing to apply")
