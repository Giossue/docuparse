import os

import pytest

from docuparse.database import connect_admin, connect_agent, migrate
from evals.corpus import ingest

# Set another name to run several copies of the suite at once.
TEST_DATABASE = os.environ.get("DOCUPARSE_TEST_DATABASE", "docuparse_test")


@pytest.fixture(scope="session")
def clients() -> dict[str, int]:
    """Fresh test database with the evaluation corpus. The development one is never touched."""
    with connect_admin(autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DATABASE}")
    with connect_admin(TEST_DATABASE) as admin:
        migrate(admin)
        return ingest(admin)


@pytest.fixture
def db(clients):
    """Owner connection. Always rolls back."""
    with connect_admin(TEST_DATABASE) as connection:
        yield connection
        connection.rollback()


@pytest.fixture
def agent(clients):
    """Open read-only connections as the agent of a given client."""
    opened = []

    def connect(slug: str):
        opened.append(connect_agent(clients[slug], TEST_DATABASE))
        return opened[-1]

    yield connect
    for connection in opened:
        connection.close()
