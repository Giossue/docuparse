import json

import anyio
import pytest
from mcp import Client

from docuparse import tools
from docuparse.clients import client_password, client_role
from docuparse.ingest import SectionInput, put_document
from docuparse.server import build_server
from tests.conftest import TEST_DATABASE


@pytest.fixture
def long_document(db, clients):
    """A long section with multibyte text and many matching siblings, seen through the owner."""
    body = " ".join(f"párrafo{n} «ñandú» \"cita\" 日本 😀\n" for n in range(2_000))
    sections = [SectionInput(f"Parte {n}", "ñandú corto.") for n in range(60)]
    put_document(
        db, clients["casa-nogal"], "general", "largo", "Largo", [SectionInput("Extensa", body), *sections]
    )
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    (section,) = db.execute("SELECT id FROM docuparse.section WHERE path = 'Extensa'").fetchone()
    return section, body


@pytest.mark.parametrize("budget", [200, 201, 350, 800, 4_000])
def test_search_respects_the_budget_and_reports_what_it_omits(db, long_document, budget):
    raw = tools.search(db, ["ñandú", "lisuadora estantreia conpacto"], max_tokens=budget)
    response = json.loads(raw)
    assert tools.estimate_tokens(raw) <= budget
    assert response["results"]
    assert len(response["results"]) + response["omitted"] == tools.MAX_CANDIDATES
    assert response["more"] is True


@pytest.mark.parametrize("budget", [200, 777, 8_000])
def test_read_respects_the_budget_and_can_be_resumed_without_losing_text(db, long_document, budget):
    section, body = long_document
    offset, text = 0, ""
    while offset is not None:
        raw = tools.read(db, section, offset, budget)
        assert tools.estimate_tokens(raw) <= budget
        page = json.loads(raw)
        text += page["text"]
        offset = page.get("next_offset")
    assert text == body


def test_search_reports_location_size_and_corrections(agent):
    response = json.loads(tools.search(agent("casa-nogal"), ["lisuadora"]))
    found = {result["path"]: result for result in response["results"]}
    blender = found["Catálogo de cocina > Licuadora Brisa 600"]
    assert blender["document"] == "catalogo-cocina"
    assert blender["version"] == 1 and blender["tokens"] > 0
    assert response["corrections"] == {"lisuadora": "licuadora"}


def test_snippet_is_the_most_relevant_sentence(agent):
    response = json.loads(tools.search(agent("casa-nogal"), ["compras entre noviembre y diciembre"]))
    assert response["results"][0]["snippet"] == (
        "El plazo se amplía a 60 días para compras realizadas entre el 1 de noviembre y el 31 de diciembre."
    )
    assert "more" not in response


def test_snippet_follows_the_corrected_word(agent):
    response = json.loads(tools.search(agent("casa-nogal"), ["transpalita"]))
    assert response["corrections"] == {"transpalita": "transpaleta"}
    assert response["results"][0]["snippet"].startswith("Por encima de ese peso se usa la transpaleta")


def test_very_long_words_are_not_an_error(db, clients):
    word = "a" * 290
    put_document(db, clients["casa-nogal"], "general", "x", "X", [SectionInput("A", f"{word}b {'a' * 60}")])
    db.execute("SELECT docuparse.refresh_terms(%s)", (clients["casa-nogal"],))
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    assert json.loads(tools.search(db, [word]))["results"] == []


def test_a_section_without_text_can_be_read(db, clients):
    put_document(db, clients["casa-nogal"], "general", "x", "X", [SectionInput("Vacía", "")])
    (section,) = db.execute("SELECT id FROM docuparse.section WHERE path = 'Vacía'").fetchone()
    assert json.loads(tools.read(db, section))["text"] == ""


def test_another_clients_section_looks_nonexistent(agent):
    foreign = json.loads(tools.search(agent("academia-faro"), ["plagio"]))["results"][0]["id"]
    with pytest.raises(tools.InvalidRequest, match="does not exist"):
        tools.read(agent("casa-nogal"), foreign)


@pytest.mark.parametrize(
    "arguments",
    [
        {"queries": []},
        {"queries": ["a"] * 6},
        {"queries": ["  "]},
        {"queries": ["a\0b"]},
        {"queries": ["a" * 301]},
        {"queries": ["a"], "documents": []},
        {"queries": ["a"], "max_tokens": 199},
        {"queries": ["a"], "max_tokens": 4_001},
    ],
)
def test_search_rejects_invalid_arguments(agent, arguments):
    with pytest.raises(tools.InvalidRequest):
        tools.search(agent("casa-nogal"), **arguments)


@pytest.mark.parametrize("arguments", [(10**30,), (-1,), (1, -1), (1, 10**6)])
def test_read_rejects_invalid_arguments(agent, arguments):
    with pytest.raises(tools.InvalidRequest):
        tools.read(agent("academia-faro"), *arguments)


def test_mcp_server_offers_only_read_only_tools_and_no_client_argument(clients):
    client = clients["casa-nogal"]

    async def check():
        async with Client(build_server(client, client_password(client, TEST_DATABASE), TEST_DATABASE)) as mcp:
            listed = (await mcp.list_tools()).tools
            assert {tool.name for tool in listed} == {"search", "read", "list_documents", "outline", "query_table"}
            assert all(tool.annotations.read_only_hint for tool in listed)
            assert not any("client" in name for tool in listed for name in tool.input_schema["properties"])

            found = await mcp.call_tool("search", {"queries": ["caducidad de los puntos"]})
            first = json.loads(found.content[0].text)["results"][0]
            assert first["document"] == "programa-puntos"
            section = await mcp.call_tool("read", {"section_id": first["id"]})
            assert "18 meses" in json.loads(section.content[0].text)["text"]

            failed = await mcp.call_tool("search", {"queries": []})
            assert failed.is_error and "queries must have" in failed.content[0].text

    anyio.run(check)


@pytest.mark.parametrize("matches, more", [(tools.MAX_CANDIDATES, None), (tools.MAX_CANDIDATES + 1, True)])
def test_more_only_appears_when_there_are_more(db, clients, matches, more):
    sections = [SectionInput(f"S{n}", "ornitorrinco") for n in range(matches)]
    put_document(db, clients["casa-nogal"], "general", "x", "X", sections)
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    assert json.loads(tools.search(db, ["ornitorrinco"])).get("more") is more
