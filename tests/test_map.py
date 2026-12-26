import json
from datetime import date

import pytest

from docuparse import tools
from docuparse.clients import client_role
from docuparse.ingest import SectionInput, put_document
from evals.corpus import load_sections
from tests.conftest import TEST_DATABASE


@pytest.fixture
def as_client(db, clients):
    """Store as the owner, then look as the client."""

    def switch():
        db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
        return db

    return switch


def test_list_shows_every_document_of_the_client_and_nothing_else(agent):
    response = json.loads(tools.list_documents(agent("academia-faro")))
    expected = []
    documents = [section for section in load_sections() if section.client == "academia-faro"]
    for slug in sorted({section.document for section in documents}):
        own = [section for section in documents if section.document == slug]
        size = sum(len(section.body.encode()) for section in own)
        expected.append(
            {"document": slug, "title": own[0].title, "collection": "general", "version": 1,
             "sections": len(own), "tokens": -(-size // 3)}
        )
    assert response == {"total": 3, "documents": sorted(expected, key=lambda entry: entry["title"])}


def test_outline_groups_sections_under_their_heading(agent):
    connection = agent("casa-nogal")
    response = json.loads(tools.outline(connection, "garantias"))
    assert response["columns"] == ["id", "section", "pages", "tokens"]
    shape = [(group["under"], [entry[1] for entry in group["sections"]]) for group in response["groups"]]
    assert shape == [
        ("", ["Cobertura general"]),
        ("Cobertura ampliada", ["Muebles de madera maciza", "Electrodomésticos"]),
        ("", ["Exclusiones", "Procedimiento de reclamación"]),
    ]
    section = response["groups"][1]["sections"][0][0]
    assert "5 años" in json.loads(tools.read(connection, section))["text"]


@pytest.mark.parametrize("budget", [200, 333, 2_500, 8_000])
def test_long_maps_continue_without_losing_or_repeating(db, clients, as_client, budget):
    client = clients["casa-nogal"]
    sections = [SectionInput(f"Título {n // 7} «ñ» > Artículo {n}", "x", (n, n + 1)) for n in range(1, 200)]
    put_document(db, client, "leyes", "larga", "Ley larga", sections)
    for n in range(80):
        put_document(db, client, "leyes", f"doc-{n:02}", f"Documento número {n:02}", [SectionInput("A", "x")])
    as_client()

    def pages(call):
        offset = 0
        while offset is not None:
            raw = call(offset)
            assert tools.estimate_tokens(raw) <= budget
            page = json.loads(raw)
            yield page
            offset = page.get("next_offset")

    names = [
        entry[1]
        for page in pages(lambda offset: tools.outline(db, "larga", offset, budget))
        for group in page["groups"]
        for entry in group["sections"]
    ]
    assert names == [f"Artículo {n}" for n in range(1, 200)]
    slugs = [
        entry["document"]
        for page in pages(lambda offset: tools.list_documents(db, "leyes", offset, budget))
        for entry in page["documents"]
    ]
    assert slugs == [f"doc-{n:02}" for n in range(80)] + ["larga"]


@pytest.mark.parametrize(
    "call",
    [
        lambda c: tools.outline(c, "no-existe"),
        lambda c: tools.outline(c, "garantias", 99),
        lambda c: tools.outline(c, "reglamento-estudiantes"),  # Belongs to another client
        lambda c: tools.list_documents(c, offset=-1),
        lambda c: tools.list_documents(c, max_tokens=10),
    ],
)
def test_invalid_requests_are_explained(agent, call):
    with pytest.raises(tools.InvalidRequest):
        call(agent("casa-nogal"))


def test_the_date_is_shown_everywhere_and_belongs_to_the_content(db, clients, as_client):
    client = clients["casa-nogal"]

    def put(body="Texto del ornitorrinco.", when=None):
        return put_document(db, client, "leyes", "fechada", "Ley", [SectionInput("A", body)], when)

    def stored():
        return db.execute(
            "SELECT version, document_date, section.id FROM docuparse.document JOIN docuparse.section"
            " ON document_id = document.id WHERE slug = 'fechada'"
        ).fetchone()

    assert put()
    _, _, section = stored()
    assert put(when=date(2021, 5, 26)) and not put(when=date(2021, 5, 26)) and not put()
    assert stored() == (1, date(2021, 5, 26), section)
    assert put("Otro texto del ornitorrinco.")
    assert stored()[:2] == (2, None)  # The old date said nothing about the new content
    assert put("Otro texto del ornitorrinco.", date(2021, 5, 26))
    *_, section = stored()

    as_client()
    assert json.loads(tools.search(db, ["ornitorrinco"]))["results"][0]["date"] == "2021-05-26"
    assert json.loads(tools.read(db, section))["date"] == "2021-05-26"
    assert json.loads(tools.outline(db, "fechada"))["date"] == "2021-05-26"
    assert json.loads(tools.list_documents(db, "leyes"))["documents"][0]["date"] == "2021-05-26"
