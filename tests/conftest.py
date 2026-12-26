import os
import re
from collections.abc import Iterator

import pytest

from docuparse.clients import client_password
from docuparse.database import connect_admin, connect_client, migrate
from evals.corpus import ingest

# Set another name to run several copies of the suite at once.
TEST_DATABASE = os.environ.get("DOCUPARSE_TEST_DATABASE", "docuparse_test")
if not re.fullmatch(r"docuparse_test(_[a-z0-9]+)?", TEST_DATABASE):
    raise RuntimeError(f"Refusing to recreate {TEST_DATABASE!r}: it is not a test database")


@pytest.fixture(scope="session")
def clients() -> Iterator[dict[str, int]]:
    """Fresh test database with the evaluation corpus. The development one is never touched."""
    with connect_admin(autocommit=True) as server:
        # Roles belong to the whole server, so parallel suites take turns to set them up.
        server.execute("SELECT pg_advisory_lock(hashtext('docuparse.tests'))")
        server.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        server.execute(f"CREATE DATABASE {TEST_DATABASE}")
        with connect_admin(TEST_DATABASE) as admin:
            migrate(admin)
            ids = ingest(admin)
            snapshot = "SELECT md5(string_agg(document::text, ',' ORDER BY id)) FROM docuparse.document"
            loaded = admin.execute(snapshot).fetchone()
        server.execute("SELECT pg_advisory_unlock(hashtext('docuparse.tests'))")
    yield ids
    with connect_admin(TEST_DATABASE) as admin:
        assert admin.execute(snapshot).fetchone() == loaded, "a test left data behind"


@pytest.fixture
def db(clients):
    """Owner connection. Always rolls back."""
    # Opened first, so transactions inside the code under test are nested and never commit.
    with connect_admin(TEST_DATABASE) as connection, connection.transaction(force_rollback=True):
        yield connection


@pytest.fixture
def agent(clients):
    """Open read-only connections as the agent of a given client."""
    opened = []

    def connect(slug: str):
        client = clients[slug]
        opened.append(connect_client(client, client_password(client, TEST_DATABASE), TEST_DATABASE))
        return opened[-1]

    yield connect
    for connection in opened:
        connection.close()
