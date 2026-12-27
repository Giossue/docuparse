import json

import anyio
import psycopg
import pytest
from mcp import Client

from docuparse import memory, tools
from docuparse.clients import client_password, client_role
from docuparse.database import connect_client
from docuparse.ingest import SectionInput, put_document
from docuparse.server import build_server
from tests.conftest import TEST_DATABASE


@pytest.fixture
def shop(db, clients):
    """A connection that can teach, as the agent of the shop, and a way to find a section."""
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")

    def section(path: str) -> int:
        return db.execute("SELECT id FROM docuparse.section WHERE path = %s", (path,)).fetchone()[0]

    db.section = section
    return db


def recalled(connection, *queries, **filters):
    found = json.loads(tools.search(connection, list(queries), **filters)).get("remembered", [])
    return [(alias["said"], alias["means"], alias["path"]) for alias in found]


CREDIT = ("la hoja rosa", "nota de crédito", "Política de devoluciones > Nota de crédito")


def test_what_was_taught_appears_in_other_questions(shop):
    assert recalled(shop, "hoja rosa") == []
    memory.remember(shop, "la  hoja rosa", "nota de crédito", shop.section("Nota de crédito"))
    for query in ("¿cuándo vence la hoja rosa?", "HOJAS ROSAS", "clientes sin hoja rosa"):
        assert recalled(shop, "otra cosa", query) == [CREDIT]
    for query in ("hoja", "papel rosa", "nota de crédito"):
        assert recalled(shop, query) == []
    alias = json.loads(tools.search(shop, ["hoja rosa"]))["remembered"][0]
    assert alias["id"] == shop.section("Nota de crédito") and alias["document"] == "politica-devoluciones"


def test_memory_does_not_change_the_results(shop):
    query = ["¿cuándo vence la hoja rosa de la garantía?"]
    before = json.loads(tools.search(shop, query))["results"]
    memory.remember(shop, "hoja rosa", "nota de crédito", shop.section("Nota de crédito"))
    assert json.loads(tools.search(shop, query))["results"] == before


def test_filters_and_budget_also_apply_to_the_memory(shop):
    section = shop.section("Nota de crédito")
    for n in range(8):
        memory.remember(shop, f"hoja {'x' * (n + 1)}q", "nota de crédito", section)
    query = " ".join(["hoja", *(f"{'x' * (n + 1)}q" for n in range(8))])
    assert len(recalled(shop, query)) == tools.MAX_REMEMBERED
    assert recalled(shop, query, documents=["garantias"]) == []
    assert recalled(shop, query, collections=["no-existe"]) == []
    for budget in (200, 300, 800):
        raw = tools.search(shop, [query, "garantía"], max_tokens=budget)
        assert tools.estimate_tokens(raw) <= budget and json.loads(raw)["results"]


@pytest.mark.parametrize(
    "said, means, reason",
    [
        ("hoja rosa", "factura electrónica", "copied from that section"),
        ("hoja rosa", "de la", "copied from that section"),
        ("la nota", "nota de crédito", "already uses those words"),
        ("el de la", "nota de crédito", "meaningful words"),
        ("uno dos tres cuatro cinco seis siete ocho", "nota de crédito", "meaningful words"),
        ("cliente 171-234 5678", "nota de crédito", "personal data"),
        ("ana@ejemplo.com", "nota de crédito", "personal data"),
        ("x" * 61, "nota de crédito", "characters"),
        ("  ", "nota de crédito", "characters"),
        ("hoja\0rosa", "nota de crédito", "characters"),
    ],
)
def test_it_refuses_what_the_documents_do_not_back(shop, said, means, reason):
    with pytest.raises(tools.InvalidRequest, match=reason):
        memory.remember(shop, said, means, shop.section("Nota de crédito"))
    assert shop.execute("SELECT count(*) FROM docuparse.alias").fetchone() == (0,)


def test_repeating_it_confirms_it_once_a_day(shop):
    section = shop.section("Nota de crédito")
    assert memory.remember(shop, "hoja rosa", "nota", section).startswith("Remembered")
    assert memory.remember(shop, "las hojas rosas", "nota de crédito", section).startswith("Confirmed")
    assert shop.execute("SELECT said, means, times FROM docuparse.alias").fetchall() == [
        ("hoja rosa", "nota de crédito", 1)
    ]
    shop.execute("RESET ROLE")
    shop.execute("UPDATE docuparse.alias SET confirmed_at = now() - interval '2 days'")
    client = shop.execute("SELECT client_id FROM docuparse.alias").fetchone()[0]
    shop.execute(f"SET LOCAL ROLE {client_role(client, TEST_DATABASE)}")
    memory.remember(shop, "hoja rosa", "nota de crédito", section)
    assert shop.execute("SELECT times FROM docuparse.alias").fetchone() == (2,)


def test_a_full_memory_accepts_no_more(shop, monkeypatch):
    monkeypatch.setattr(memory, "MAX_ALIASES", 1)
    section = shop.section("Nota de crédito")
    memory.remember(shop, "hoja rosa", "nota de crédito", section)
    memory.remember(shop, "hoja rosa", "nota de crédito", section)
    with pytest.raises(tools.InvalidRequest, match="full"):
        memory.remember(shop, "hoja verde", "nota de crédito", section)


def test_it_follows_the_document_and_goes_away_with_what_it_explained(db, clients):
    client = clients["casa-nogal"]
    role = client_role(client, TEST_DATABASE)

    def store(*sections):
        db.execute("RESET ROLE")
        put_document(db, client, "general", "guia", "Guía", [SectionInput(*section) for section in sections])
        db.execute(f"SET LOCAL ROLE {role}")

    store(("Vales", "El vale interno dura un mes."))
    (section,) = db.execute("SELECT id FROM docuparse.section WHERE path = 'Vales'").fetchone()
    memory.remember(db, "papelito verde", "vale interno", section)
    store(("Inicio", "Nada."), ("Vales", "El vale interno dura dos meses."))
    alias = json.loads(tools.search(db, ["papelito verde"]))["remembered"][0]
    assert json.loads(tools.read(db, alias["id"]))["text"] == "El vale interno dura dos meses."
    store(("Vales", "Ya no se emiten."))
    assert recalled(db, "papelito verde") == []
    store(("Otros", "El vale interno dura un mes."))
    assert recalled(db, "papelito verde") == []
    db.execute("RESET ROLE")
    db.execute("DELETE FROM docuparse.document WHERE client_id = %s AND slug = 'guia'", (client,))
    assert db.execute("SELECT count(*) FROM docuparse.alias").fetchone() == (0,)


def test_a_client_never_sees_nor_changes_the_memory_of_another(shop, clients):
    memory.remember(shop, "hoja rosa", "nota de crédito", shop.section("Nota de crédito"))
    row = shop.execute("SELECT client_id, document_id FROM docuparse.alias").fetchone()
    shop.execute(f"SET LOCAL ROLE {client_role(clients['academia-faro'], TEST_DATABASE)}")
    assert shop.execute("SELECT * FROM docuparse.alias").fetchall() == [] == recalled(shop, "hoja rosa")
    assert shop.execute("UPDATE docuparse.alias SET times = 9").rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege), shop.transaction():
        shop.execute(
            "INSERT INTO docuparse.alias (client_id, said, stems, means, document_id, path)"
            " VALUES (%s, 'x', '{x}', 'x', %s, 'x')",
            row,
        )


def test_an_agent_can_neither_delete_nor_redirect_what_was_taught(shop):
    memory.remember(shop, "hoja rosa", "nota de crédito", shop.section("Nota de crédito"))
    for change in ("DELETE FROM docuparse.alias", "UPDATE docuparse.alias SET path = 'Plazos'"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), shop.transaction():
            shop.execute(change)


def test_only_an_agent_allowed_to_learn_can_teach(clients):
    client = clients["casa-nogal"]
    password = client_password(client, TEST_DATABASE)

    async def tools_of(**options):
        async with Client(build_server(client, password, TEST_DATABASE, **options)) as mcp:
            return {tool.name: tool for tool in (await mcp.list_tools()).tools}

    assert "remember" not in anyio.run(lambda: tools_of())
    learning = anyio.run(lambda: tools_of(learn=True))
    assert learning["remember"].annotations.read_only_hint is False
    with connect_client(client, password, TEST_DATABASE) as connection:
        section = connection.execute("SELECT id FROM docuparse.section WHERE path = 'Nota de crédito'").fetchone()[0]
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            memory.remember(connection, "hoja rosa", "nota de crédito", section)
