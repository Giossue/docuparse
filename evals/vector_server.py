"""The same MCP server, with search by OpenAI embeddings. Only to compare agent with agent."""

import functools
from collections.abc import Sequence

import psycopg

from docuparse.server import INSTRUCTIONS, build_server
from docuparse.settings import settings
from docuparse.tools import BYTES_PER_TOKEN, SNIPPET_LENGTH, _date, _dump, _pages, estimate_tokens
from evals.vectors import OpenAI, by_similarity, chunks, fuse, make_client, refuse_unknown

LEXICAL = """Search matches words, not meaning: send several queries with the synonyms and formal terms a \
document would use. If nothing fits, rephrase before concluding that the answer is not there."""
SEMANTIC = """Search matches meaning, not words: describe what you need in natural language. If nothing fits, \
rephrase before concluding that the answer is not there."""


@functools.cache
def _embed() -> OpenAI:
    return make_client()


def search(
    connection: psycopg.Connection,
    queries: Sequence[str],
    documents: Sequence[str] | None = None,
    collections: Sequence[str] | None = None,
    max_tokens: int = 800,
) -> str:
    refuse_unknown(
        connection.execute(
            "SELECT client.slug, document.slug FROM docuparse.document JOIN docuparse.client ON client.id = client_id"
        ).fetchall()
    )
    rows = connection.execute(
        "SELECT section.id, document.slug, version, section.title || ' > ' || path, body, first_page, last_page,"
        " document_date, EXISTS (SELECT FROM docuparse.data_table WHERE section_id = section.id)"
        " FROM docuparse.section JOIN docuparse.document ON document.id = document_id"
        " JOIN docuparse.collection ON collection.id = collection_id"
        " WHERE (%(documents)s::text[] IS NULL OR document.slug = ANY (%(documents)s))"
        " AND (%(collections)s::text[] IS NULL OR name = ANY (%(collections)s))",
        {"documents": documents, "collections": collections},
    ).fetchall()
    texts = {row[0]: list(chunks(row[3], row[4])) for row in rows}
    flat = [(section, text) for section, pieces in texts.items() for text in pieces]
    vectors: dict[int, list] = {}
    for (section, _), vector in zip(flat, _embed()([text for _, text in flat]), strict=True):
        vectors.setdefault(section, []).append(vector)
    asked = _embed()(list(queries))
    ranking = fuse(*(by_similarity(question, vectors) for question in asked)) if vectors else []

    details = {row[0]: row for row in rows}
    response: dict = {"results": [], "omitted": len(ranking)}
    for section in ranking:
        _, document, version, path, body, first_page, last_page, dated, is_table = details[section]
        # The start of the chunk closest to any of the queries.
        closest = max(
            range(len(texts[section])),
            key=lambda n: max(sum(map(float.__mul__, q, vectors[section][n])) for q in asked),
        )
        snippet = texts[section][closest].removeprefix(f"{path}\n")[:SNIPPET_LENGTH]
        entry = {"id": section, "document": document, **_date(dated), "version": version, "path": path}
        entry |= {**_pages(first_page, last_page), "snippet": snippet}
        entry |= {"tokens": -(-len(body.encode()) // BYTES_PER_TOKEN)} | ({"table": True} if is_table else {})
        response["results"].append(entry)
        if estimate_tokens(_dump(response)) > max_tokens:
            response["results"].pop()
            break
    response["omitted"] = len(ranking) - len(response["results"])
    return _dump(response)


if __name__ == "__main__":
    assert LEXICAL in INSTRUCTIONS
    config = settings()
    build_server(
        int(config["DOCUPARSE_CLIENT_ID"]),
        config["DOCUPARSE_CLIENT_PASSWORD"],
        find=search,
        instructions=INSTRUCTIONS.replace(LEXICAL, SEMANTIC),
    ).run()
