"""Store documents already split into sections."""

import hashlib
import json
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

import psycopg
from psycopg.types.json import Jsonb


class Column(NamedTuple):
    name: str
    kind: str  # number, date or text


class TableInput(NamedTuple):
    columns: list[Column]
    rows: list[list[str | int | float | None]]
    notes: str = ""


class SectionInput(NamedTuple):
    path: str
    body: str
    pages: tuple[int, int] | None = None
    table: TableInput | None = None
    labels: str = ""  # Searched with the body, but not shown


def _put_tables(
    connection: psycopg.Connection, client: int, document: int, tables: dict[int, TableInput]
) -> None:
    ids = dict(
        connection.execute(
            "SELECT position, id FROM docuparse.section WHERE client_id = %s AND document_id = %s",
            (client, document),
        ).fetchall()
    )
    for position, table in tables.items():
        columns = [column._asdict() for column in table.columns]
        connection.execute(
            "INSERT INTO docuparse.data_table (client_id, section_id, columns, notes) VALUES (%s, %s, %s, %s)",
            (client, ids[position], Jsonb(columns), table.notes),
        )
        with (
            connection.cursor() as cursor,
            cursor.copy("COPY docuparse.data_row (client_id, section_id, position, cells) FROM STDIN") as copy,
        ):
            for number, cells in enumerate(table.rows):
                copy.write_row((client, ids[position], number, Jsonb(cells)))


def put_document(
    connection: psycopg.Connection,
    client: int,
    collection: str,
    slug: str,
    title: str,
    sections: Sequence[SectionInput],
    document_date: date | None = None,
) -> bool:
    """Create or replace a document. Return False if nothing changed.

    The version and the section ids only change with the content. New content without a date
    has none: the stored one belonged to the previous content.
    Call `docuparse.refresh_terms(client)` once after a batch.
    """
    parts = [
        [s.path, s.body, *([s.pages] if s.pages else []), *([s.table] if s.table else [])] for s in sections
    ]
    content = json.dumps([title, parts], ensure_ascii=False)
    digest = hashlib.sha256(content.encode()).digest()
    with connection.transaction():
        (collection_id,) = connection.execute(
            "INSERT INTO docuparse.collection (client_id, name) VALUES (%s, %s)"
            " ON CONFLICT (client_id, name) DO UPDATE SET name = excluded.name RETURNING id",
            (client, collection),
        ).fetchone()
        row = connection.execute(
            """
            INSERT INTO docuparse.document AS current
                (client_id, collection_id, slug, title, content_hash, document_date)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (client_id, slug) DO UPDATE SET
                collection_id = excluded.collection_id, title = excluded.title,
                content_hash = excluded.content_hash, updated_at = now(),
                document_date = CASE
                    WHEN current.content_hash = excluded.content_hash
                    THEN coalesce(excluded.document_date, current.document_date)
                    ELSE excluded.document_date
                END,
                version = current.version + (current.content_hash <> excluded.content_hash)::int
            WHERE (current.content_hash, current.collection_id, current.document_date) IS DISTINCT FROM
                (excluded.content_hash, excluded.collection_id,
                 coalesce(excluded.document_date, current.document_date))
            RETURNING new.id, old.content_hash IS DISTINCT FROM new.content_hash
            """,
            (client, collection_id, slug, title, digest, document_date),
        ).fetchone()
        if row is None:
            return False
        document, content_changed = row
        if not content_changed:
            return True
        connection.execute(
            "DELETE FROM docuparse.section WHERE client_id = %s AND document_id = %s", (client, document)
        )
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO docuparse.section"
                " (client_id, document_id, position, title, path, body, labels, first_page, last_page)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (client, document, n, title, s.path, s.body, s.labels, *(s.pages or (None, None)))
                    for n, s in enumerate(sections)
                ],
            )
        tables = {n: section.table for n, section in enumerate(sections) if section.table}
        if tables:
            _put_tables(connection, client, document, tables)
    return True
