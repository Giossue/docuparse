"""What an agent can do: see what there is, search sections and read the ones it chooses."""

import json
from collections.abc import Sequence
from datetime import date

import psycopg

MAX_QUERIES = 5
MAX_QUERY_LENGTH = 300
MIN_TOKENS = 200
MAX_SEARCH_TOKENS = 4_000
MAX_READ_TOKENS = 8_000
MAX_OUTLINE_TOKENS = 8_000
MAX_CANDIDATES = 50
MAX_REMEMBERED = 3
SNIPPET_LENGTH = 200
BYTES_PER_TOKEN = 3


class InvalidRequest(ValueError):
    """The agent can fix this by changing its arguments."""


def estimate_tokens(text: str) -> int:
    """Model-independent estimate: one token every three UTF-8 bytes, rounded up."""
    return -(-len(text.encode()) // BYTES_PER_TOKEN)


def _dump(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _pages(first: int | None, last: int | None) -> dict[str, str]:
    if first is None:
        return {}
    return {"pages": str(first) if first == last else f"{first}-{last}"}


def _date(value: date | None) -> dict[str, str]:
    return {} if value is None else {"date": value.isoformat()}


def _check_budget(max_tokens: int, limit: int) -> None:
    if not MIN_TOKENS <= max_tokens <= limit:
        raise InvalidRequest(f"max_tokens must be between {MIN_TOKENS} and {limit}")


def _check_texts(name: str, texts: Sequence[str], limit: int) -> None:
    if not 1 <= len(texts) <= limit:
        raise InvalidRequest(f"{name} must have between 1 and {limit} items")
    if any(not t.strip() or len(t) > MAX_QUERY_LENGTH or "\0" in t for t in texts):
        raise InvalidRequest(f"each item in {name} must have between 1 and {MAX_QUERY_LENGTH} characters")


def search(
    connection: psycopg.Connection,
    queries: Sequence[str],
    documents: Sequence[str] | None = None,
    collections: Sequence[str] | None = None,
    max_tokens: int = 800,
) -> str:
    """Best sections as compact JSON, never above `max_tokens`."""
    _check_budget(max_tokens, MAX_SEARCH_TOKENS)
    _check_texts("queries", queries, MAX_QUERIES)
    for name, values in (("documents", documents), ("collections", collections)):
        if values is not None:
            _check_texts(name, values, 20)

    fixes = connection.execute(
        "SELECT DISTINCT fix.word, fix.suggestion"
        " FROM unnest(%s::text[]) AS query, docuparse.corrections(query) AS fix ORDER BY fix.word",
        (list(queries),),
    ).fetchall()
    rows = connection.execute(
        """
        WITH hit AS MATERIALIZED (
            SELECT * FROM docuparse.search_sections(%(queries)s, %(limit)s, %(documents)s, %(collections)s)
        ),
        asked AS MATERIALIZED (
            SELECT docuparse.stems(concat_ws(' ', %(text)s, family)) AS stems FROM docuparse.related_words(%(text)s)
        )
        SELECT section.id, document.slug, document.version, section.title || ' > ' || section.path,
               docuparse.snippet(section.body, asked.stems, %(snippet)s),
               octet_length(section.body), first_page, last_page, document.document_date,
               EXISTS (
                   SELECT FROM docuparse.data_table
                   WHERE data_table.client_id = section.client_id AND data_table.section_id = section.id
               )
        FROM hit CROSS JOIN asked
        JOIN docuparse.section ON section.id = hit.section_id
        JOIN docuparse.document ON document.client_id = section.client_id
            AND document.id = section.document_id
        ORDER BY hit.score DESC, section.id
        """,
        {
            "text": " ".join([*queries, *(suggestion for _, suggestion in fixes)]),
            "queries": list(queries),
            "snippet": SNIPPET_LENGTH,
            "limit": MAX_CANDIDATES + 1,
            "documents": list(documents) if documents is not None else None,
            "collections": list(collections) if collections is not None else None,
        },
    ).fetchall()

    more = len(rows) > MAX_CANDIDATES
    rows = rows[:MAX_CANDIDATES]

    # Reserve room for the widest possible count, then fill with whole entries only.
    response: dict = {"results": [], "omitted": len(rows)}
    if more:
        response["more"] = True
    aliases = connection.execute(
        "SELECT said, means, document, path, section_id, times FROM docuparse.recall(%s, %s, %s, %s)",
        (list(queries), MAX_REMEMBERED, documents and list(documents), collections and list(collections)),
    ).fetchall()
    for said, means, document, path, section, times in aliases:
        alias = {"said": said, "means": means, "id": section, "document": document, "path": path, "times": times}
        candidate = response | {"remembered": [*response.get("remembered", []), alias]}
        if estimate_tokens(_dump(candidate)) > max_tokens // 2:
            break
        response = candidate
    corrections: dict[str, str] = {}
    for word, suggestion in fixes:
        candidate = response | {"corrections": corrections | {word: suggestion}}
        if estimate_tokens(_dump(candidate)) > max_tokens // 2:
            break
        corrections[word] = suggestion
    if corrections:
        response["corrections"] = corrections

    for section, document, version, path, snippet, size, first_page, last_page, dated, is_table in rows:
        entry = {
            "id": section,
            "document": document,
            **_date(dated),
            "version": version,
            "path": path,
            **_pages(first_page, last_page),
            "snippet": snippet,
            "tokens": -(-size // BYTES_PER_TOKEN),
        }
        if is_table:
            entry["table"] = True
        response["results"].append(entry)
        if estimate_tokens(_dump(response)) > max_tokens:
            response["results"].pop()
            break
    response["omitted"] = len(rows) - len(response["results"])
    return _dump(response)


def read(
    connection: psycopg.Connection, section_id: int, offset: int = 0, max_tokens: int = 2_000
) -> str:
    """Text of one section as compact JSON, never above `max_tokens`."""
    _check_budget(max_tokens, MAX_READ_TOKENS)
    row = connection.execute(
        """
        SELECT document.slug, document.version, section.title || ' > ' || section.path, section.body,
               first_page, last_page, document.document_date
        FROM docuparse.section
        JOIN docuparse.document ON document.client_id = section.client_id
            AND document.id = section.document_id
        WHERE section.id = %s::numeric
        """,
        (section_id,),
    ).fetchone()
    if row is None:
        raise InvalidRequest(f"section {section_id} does not exist")
    document, version, path, body, first_page, last_page, dated = row
    last = max(len(body) - 1, 0)
    if not 0 <= offset <= last:
        raise InvalidRequest(f"offset must be between 0 and {last}")

    def render(end: int) -> str:
        response = {"id": section_id, "document": document, **_date(dated), "version": version, "path": path}
        response |= _pages(first_page, last_page)
        response |= {"text": body[offset:end], "total_tokens": estimate_tokens(body)}
        if end < len(body):
            response["next_offset"] = end
        return _dump(response)

    if estimate_tokens(render(len(body))) <= max_tokens:
        return render(len(body))
    low, high = offset, len(body) - 1
    while low < high:
        middle = (low + high + 1) // 2
        if estimate_tokens(render(middle)) <= max_tokens:
            low = middle
        else:
            high = middle - 1
    if low == offset:
        raise InvalidRequest("max_tokens is too small to read this section")
    space = body.rfind(" ", offset + 1, low)
    return render(space + 1 if space > offset else low)


def _check_offset(offset: int, total: int) -> None:
    if not 0 <= offset <= max(total - 1, 0):
        raise InvalidRequest(f"offset must be between 0 and {max(total - 1, 0)}")


def list_documents(
    connection: psycopg.Connection,
    collection: str | None = None,
    offset: int = 0,
    max_tokens: int = 1_500,
) -> str:
    """Documents by collection and title as compact JSON, never above `max_tokens`."""
    _check_budget(max_tokens, MAX_OUTLINE_TOKENS)
    if collection is not None:
        _check_texts("collection", [collection], 1)
    rows = connection.execute(
        """
        SELECT document.slug, document.title, collection.name, document.document_date, document.version,
               size.sections, size.bytes
        FROM docuparse.document
        JOIN docuparse.collection ON collection.client_id = document.client_id
            AND collection.id = document.collection_id
        CROSS JOIN LATERAL (
            SELECT count(*) AS sections, coalesce(sum(octet_length(body)), 0) AS bytes
            FROM docuparse.section
            WHERE section.client_id = document.client_id AND section.document_id = document.id
        ) AS size
        WHERE %(collection)s::text IS NULL OR collection.name = %(collection)s
        ORDER BY collection.name, document.title, document.id
        """,
        {"collection": collection},
    ).fetchall()
    _check_offset(offset, len(rows))

    response: dict = {"total": len(rows), "documents": []}
    for number, (slug, title, name, dated, version, sections, size) in enumerate(rows[offset:], offset):
        entry = {"document": slug, "title": title, "collection": name, **_date(dated)}
        entry |= {"version": version, "sections": sections, "tokens": -(-int(size) // BYTES_PER_TOKEN)}
        response["documents"].append(entry)
        more = number + 1 < len(rows)
        if estimate_tokens(_dump(response | ({"next_offset": number + 1} if more else {}))) > max_tokens:
            response["documents"].pop()
            if not response["documents"]:
                raise InvalidRequest("max_tokens is too small to show the next document")
            response["next_offset"] = number
            break
    return _dump(response)


def outline(connection: psycopg.Connection, document: str, offset: int = 0, max_tokens: int = 3_000) -> str:
    """Sections of a document grouped by the heading above them, never above `max_tokens`."""
    _check_budget(max_tokens, MAX_OUTLINE_TOKENS)
    _check_texts("document", [document], 1)
    found = connection.execute(
        "SELECT id, title, document_date, version FROM docuparse.document WHERE slug = %s", (document,)
    ).fetchone()
    if found is None:
        raise InvalidRequest(f"document {document!r} does not exist; see list_documents")
    document_id, title, dated, version = found
    rows = connection.execute(
        "SELECT id, path, first_page, last_page, octet_length(body) FROM docuparse.section"
        " WHERE document_id = %s ORDER BY position",
        (document_id,),
    ).fetchall()
    _check_offset(offset, len(rows))

    # Column names once and shared headings once: a law with 100 articles fits in one answer.
    response: dict = {"document": document, "title": title, **_date(dated), "version": version}
    response |= {"total": len(rows), "columns": ["id", "section", "pages", "tokens"], "groups": []}
    groups = response["groups"]
    for number, (section, path, first_page, last_page, size) in enumerate(rows[offset:], offset):
        under, _, name = path.rpartition(" > ")
        pages = _pages(first_page, last_page).get("pages")
        entry = [section, name, pages, -(-size // BYTES_PER_TOKEN)]
        new_group = not groups or groups[-1]["under"] != under
        if new_group:
            groups.append({"under": under, "sections": []})
        groups[-1]["sections"].append(entry)
        more = number + 1 < len(rows)
        if estimate_tokens(_dump(response | ({"next_offset": number + 1} if more else {}))) > max_tokens:
            if number == offset:
                raise InvalidRequest("max_tokens is too small to show the next section")
            groups[-1]["sections"].pop()
            if new_group:
                groups.pop()
            response["next_offset"] = number
            break
    return _dump(response)
