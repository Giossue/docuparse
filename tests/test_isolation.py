import psycopg
import pytest

from docuparse.database import AGENT_ROLE
from docuparse.ingest import SectionInput, put_document

TABLES = ["client", "collection", "document", "section", "term"]
SCORES = """
    SELECT id, search_text <@> to_bm25query('garantia del motor', 'docuparse.section_bm25') AS score
    FROM docuparse.section ORDER BY score LIMIT 20
"""
RESULTS = "SELECT * FROM docuparse.search_sections(ARRAY['garantía del motor', 'lisuadora'], 20)"


@pytest.mark.parametrize("table", TABLES)
def test_agent_sees_only_its_client(agent, clients, table):
    column = "id" if table == "client" else "client_id"
    for slug, client in clients.items():
        seen = agent(slug).execute(f"SELECT DISTINCT {column} FROM docuparse.{table}").fetchall()
        assert seen == [(client,)]


@pytest.mark.parametrize("table", TABLES)
def test_no_client_means_no_rows(db, table):
    db.execute(f"SET LOCAL ROLE {AGENT_ROLE}")
    assert db.execute(f"SELECT count(*) FROM docuparse.{table}").fetchone() == (0,)


def test_every_table_with_client_data_has_row_security(db):
    unprotected = db.execute(
        "SELECT relname FROM pg_class WHERE relnamespace = 'docuparse'::regnamespace"
        " AND relkind IN ('r', 'p') AND NOT relispartition AND NOT relrowsecurity"
    ).fetchall()
    assert unprotected == []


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
        db.execute(f"SET LOCAL ROLE {AGENT_ROLE}")
        db.execute("SELECT set_config('docuparse.client_id', %s, true)", (str(clients["casa-nogal"]),))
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
