import json

import anyio
import pytest
from mcp import Client

from docuparse import tools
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
    db.execute("SET LOCAL ROLE docuparse_agent")
    db.execute("SELECT set_config('docuparse.client_id', %s, true)", (str(clients["casa-nogal"]),))
    (section,) = db.execute("SELECT id FROM docuparse.section WHERE path = 'Extensa'").fetchone()
    return section, body


@pytest.mark.parametrize("budget", [200, 201, 350, 800, 4_000])
def test_search_respects_the_budget_and_reports_what_it_omits(db, long_document, budget):
    raw = tools.search(db, ["ñandú", "lisuadora estantreia conpacto"], max_tokens=budget)
    response = json.loads(raw)
    assert tools.estimate_tokens(raw) <= budget
    assert response["results"]
    assert len(response["results"]) + response["omitted"] == tools.MAX_CANDIDATES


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
    assert "60 días" in response["results"][0]["snippet"]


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
    async def check():
        async with Client(build_server(clients["casa-nogal"], TEST_DATABASE)) as client:
            listed = (await client.list_tools()).tools
            assert {tool.name for tool in listed} == {"search", "read"}
            assert all(tool.annotations.read_only_hint for tool in listed)
            assert not any("client" in name for tool in listed for name in tool.input_schema["properties"])

            found = await client.call_tool("search", {"queries": ["caducidad de los puntos"]})
            first = json.loads(found.content[0].text)["results"][0]
            assert first["document"] == "programa-puntos"
            section = await client.call_tool("read", {"section_id": first["id"]})
            assert "18 meses" in json.loads(section.content[0].text)["text"]

            failed = await client.call_tool("search", {"queries": []})
            assert failed.is_error and "queries must have" in failed.content[0].text

    anyio.run(check)
