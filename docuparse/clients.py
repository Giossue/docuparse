"""Each client has its own database role, so its credentials only open its own documents."""

import hashlib
import hmac

import psycopg
from psycopg import sql

from docuparse.settings import config_file, settings

DATABASE = "docuparse"


def client_role(client: int, database: str = DATABASE) -> str:
    return f"{database}_client_{int(client)}"


def client_password(client: int, database: str = DATABASE) -> str:
    """Password derived from the administrator's key. Give each server its password, never the key."""
    key = settings().get("DOCUPARSE_CLIENT_KEY", "").encode()
    if not key:
        raise RuntimeError(f"DOCUPARSE_CLIENT_KEY is missing in {config_file()}")
    return hmac.new(key, client_role(client, database).encode(), hashlib.sha256).hexdigest()


def provision(connection: psycopg.Connection, client: int) -> None:
    """Create or update the login of an existing client."""
    name, password = (function(client, connection.info.dbname) for function in (client_role, client_password))
    role = sql.Identifier(name)
    exists = connection.execute("SELECT FROM pg_roles WHERE rolname = %s", (name,))
    if exists.fetchone() is None:
        connection.execute(sql.SQL("CREATE ROLE {}").format(role))
    connection.execute(
        sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(password))
    )
    connection.execute(sql.SQL("GRANT docuparse_agent TO {}").format(role))


def delete_client(connection: psycopg.Connection, client: int) -> None:
    """Delete a client with its documents, what it learned and its login."""
    connection.execute("DELETE FROM docuparse.client WHERE id = %s", (client,))
    partition = sql.Identifier("docuparse", f"section_c{int(client)}")
    connection.execute(sql.SQL("ALTER TABLE docuparse.section DETACH PARTITION {}").format(partition))
    connection.execute(sql.SQL("DROP TABLE {}").format(partition))
    connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(client_role(client, connection.info.dbname))))


def find_client(connection: psycopg.Connection, slug: str) -> int | None:
    row = connection.execute("SELECT id FROM docuparse.client WHERE slug = %s", (slug,)).fetchone()
    return row and row[0]


def ensure_client(connection: psycopg.Connection, slug: str) -> int:
    """Return the client's id, creating it with its login if needed."""
    # Two loads may ask for the same new client at once.
    connection.execute("SELECT pg_advisory_xact_lock(hashtext('docuparse.client'))")
    client = find_client(connection, slug)
    if client is None:
        (client,) = connection.execute("SELECT docuparse.create_client(%s)", (slug,)).fetchone()
        provision(connection, client)
    return client
