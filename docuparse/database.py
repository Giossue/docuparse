"""Connections and migrations."""

import psycopg

from docuparse.clients import DATABASE, client_role, provision
from docuparse.settings import PACKAGE, settings


def _connect(user: str, password: str, database: str, **options) -> psycopg.Connection:
    config = settings()
    host = config.get("DOCUPARSE_DB_HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost"):
        # Encrypted, and only with the computer the certificate names: passwords and documents travel.
        options.setdefault("sslmode", "verify-full")
        options.setdefault("sslrootcert", config.get("DOCUPARSE_DB_CA", "system"))
    return psycopg.connect(
        host=host,
        port=config.get("DOCUPARSE_DB_PORT", "56432"),
        user=user,
        password=password,
        dbname=database,
        connect_timeout=5,
        **options,
    )


def connect_admin(database: str = DATABASE, **options) -> psycopg.Connection:
    """Owner connection: bypasses row security. Only for migrations and ingestion."""
    return _connect("docuparse", settings()["DOCUPARSE_DB_PASSWORD"], database, **options)


def connect_client(client: int, password: str, database: str = DATABASE, learn: bool = False) -> psycopg.Connection:
    """Connection that sees a single client. Read-only, unless it is going to add to the client's memory."""
    options = {
        "default_transaction_read_only": "off" if learn else "on",
        "default_transaction_isolation": r"repeatable\ read",  # One answer never mixes two versions
        "statement_timeout": "10s",
        "jit": "off",  # Compiling took 300 ms of a 360 ms search
    }
    flags = " ".join(f"-c {name}={value}" for name, value in options.items())
    return _connect(client_role(client, database), password, database, options=flags)


def migrate(connection: psycopg.Connection) -> list[str]:
    """Apply pending migrations and return their names."""
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('docuparse.migrate'))")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS public.docuparse_migration"
            " (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied = {name for (name,) in connection.execute("SELECT name FROM public.docuparse_migration")}
        pending = [f for f in sorted((PACKAGE / "migrations").glob("*.sql")) if f.name not in applied]
        for file in pending:
            connection.execute(file.read_text("utf-8"))
            connection.execute("INSERT INTO public.docuparse_migration (name) VALUES (%s)", (file.name,))
        for (client,) in connection.execute("SELECT id FROM docuparse.client").fetchall():
            provision(connection, client)
    return [file.name for file in pending]


if __name__ == "__main__":
    with connect_admin() as admin:
        print("\n".join(migrate(admin)) or "Nothing to apply")
