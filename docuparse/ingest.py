"""Store documents already split into sections."""

import hashlib
import json
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

import psycopg


class SectionInput(NamedTuple):
    path: str
    body: str
    pages: tuple[int, int] | None = None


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
    parts = [[s.path, s.body, *([s.pages] if s.pages else [])] for s in sections]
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
                " (client_id, document_id, position, title, path, body, first_page, last_page)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (client, document, n, title, s.path, s.body, *(s.pages or (None, None)))
                    for n, s in enumerate(sections)
                ],
            )
    return True
