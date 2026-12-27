import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from docuparse.clients import client_password, client_role
from docuparse.database import connect_admin
from docuparse.ingest import Column, SectionInput, TableInput, put_document
from tests.conftest import TEST_DATABASE

TABLES = ["client", "collection", "document", "section", "term", "stem"]
DATA_TABLES = ["data_table", "data_row"]
SCORES = """
    SELECT id, section <@> bm25_query('docuparse.section_bm25', bm25_field('search_text', 'garantia motor')) AS score
    FROM docuparse.section ORDER BY score LIMIT 20
"""
RESULTS = "SELECT * FROM docuparse.search_sections(ARRAY['garantía del motor', 'lisuadora'], 20)"


@pytest.mark.parametrize("table", TABLES)
def test_agent_sees_only_its_client(agent, clients, table):
    column = "id" if table == "client" else "client_id"
    for slug, client in clients.items():
        seen = agent(slug).execute(f"SELECT DISTINCT {column} FROM docuparse.{table}").fetchall()
        assert seen == [(client,)]


@pytest.mark.parametrize("table", DATA_TABLES)
def test_agent_sees_only_its_spreadsheet_data(db, clients, table):
    data = TableInput([Column("A", "number")], [[1]])
    for client in clients.values():
        put_document(db, client, "general", "x", "X", [SectionInput("Hoja", "x", table=data)])
    for client in clients.values():
        db.execute(f"SET LOCAL ROLE {client_role(client, TEST_DATABASE)}")
        assert db.execute(f"SELECT client_id FROM docuparse.{table}").fetchall() == [(client,)]
        db.execute("RESET ROLE")


@pytest.mark.parametrize("table", TABLES + DATA_TABLES)
def test_no_client_means_no_rows(db, table):
    db.execute("SET LOCAL ROLE docuparse_agent")
    assert db.execute(f"SELECT count(*) FROM docuparse.{table}").fetchone() == (0,)


def test_every_table_with_client_data_has_row_security(db):
    unprotected = db.execute(
        "SELECT relname FROM pg_class WHERE relnamespace = 'docuparse'::regnamespace"
        " AND relkind IN ('r', 'p') AND NOT relispartition AND NOT relrowsecurity"
    ).fetchall()
    assert unprotected == [("word_group",)]  # Dictionaries, the same for every client


def test_agent_cannot_open_partitions_directly(agent, clients):
    for client in clients.values():
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection = agent("casa-nogal")
            connection.execute(f"SELECT 1 FROM docuparse.section_c{client}")


def test_agent_cannot_write_even_if_it_leaves_read_only_mode(agent):
    connection = agent("casa-nogal")
    connection.execute("SET default_transaction_read_only = off")
    connection.commit()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        connection.execute("DELETE FROM docuparse.section")


def test_other_clients_documents_do_not_change_scores(db, clients):
    def scores():
        db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
        db.execute("SET LOCAL enable_sort = off")  # Same index path the search uses
        rows = db.execute(SCORES).fetchall(), db.execute(RESULTS).fetchall()
        db.execute("RESET ROLE")
        return rows

    before = scores()
    sections = [SectionInput(f"S{n}", "garantía del motor " * 5) for n in range(300)]
    put_document(db, clients["academia-faro"], "general", "ruido", "Garantía", sections)
    assert all(before) and scores() == before


def test_replacing_a_document_bumps_its_version_only_when_it_changes(db, clients):
    def put(body):
        return put_document(db, clients["casa-nogal"], "general", "nuevo", "T", [SectionInput("A", body)])

    assert [put("uno"), put("uno"), put("dos")] == [True, False, True]
    stored = db.execute(
        "SELECT version, body FROM docuparse.document JOIN docuparse.section"
        " ON section.client_id = document.client_id AND document_id = document.id WHERE slug = 'nuevo'"
    ).fetchall()
    assert stored == [(2, "dos")]


def test_session_settings_cannot_reach_another_client(agent, clients):
    own, foreign = clients["casa-nogal"], clients["academia-faro"]
    connection = agent("casa-nogal")
    connection.execute("SELECT set_config('docuparse.client_id', %s, false)", (str(foreign),))
    assert connection.execute("SELECT DISTINCT client_id FROM docuparse.section").fetchall() == [(own,)]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        connection.execute(f"SET ROLE {client_role(foreign, TEST_DATABASE)}")


def test_vocabulary_can_be_refreshed_concurrently(clients):
    client = clients["academia-faro"]
    with connect_admin(TEST_DATABASE) as first, connect_admin(TEST_DATABASE) as second:
        first.execute("SELECT docuparse.refresh_terms(%s)", (client,))
        with ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(second.execute, "SELECT docuparse.refresh_terms(%s)", (client,))
            time.sleep(0.2)
            first.commit()
            waiting.result(timeout=5)
        assert second.execute(
            "SELECT count(*) > 0 FROM docuparse.term WHERE client_id = %s", (client,)
        ).fetchone() == (True,)


def test_credentials_do_not_work_for_another_installation(db, clients):
    role = client_role(clients["casa-nogal"], "docuparse_other")
    db.execute(f"CREATE ROLE {role} IN ROLE docuparse_agent")  # Rolled back with the test
    db.execute(f"SET LOCAL ROLE {role}")
    assert db.execute("SELECT count(*) FROM docuparse.section").fetchone() == (0,)


def test_missing_key_explains_what_to_do(monkeypatch):
    monkeypatch.setattr("docuparse.clients.settings", dict)
    with pytest.raises(RuntimeError, match="DOCUPARSE_CLIENT_KEY"):
        client_password(1)


def test_one_answer_never_mixes_two_versions(agent, clients):
    connection = agent("casa-nogal")
    assert connection.execute("SHOW transaction_isolation").fetchone() == ("repeatable read",)
