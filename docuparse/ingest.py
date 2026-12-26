"""Store documents already split into sections."""

import hashlib
import json
from collections.abc import Sequence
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
) -> bool:
    """Create or replace a document. Return False if its content did not change.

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
                (client_id, collection_id, slug, title, content_hash)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (client_id, slug) DO UPDATE SET
                collection_id = excluded.collection_id, title = excluded.title,
                content_hash = excluded.content_hash, version = current.version + 1, updated_at = now()
            WHERE (current.content_hash, current.collection_id)
                IS DISTINCT FROM (excluded.content_hash, excluded.collection_id)
            RETURNING id
            """,
            (client, collection_id, slug, title, digest),
        ).fetchone()
        if row is None:
            return False
        connection.execute(
            "DELETE FROM docuparse.section WHERE client_id = %s AND document_id = %s", (client, row[0])
        )
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO docuparse.section"
                " (client_id, document_id, position, title, path, body, first_page, last_page)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (client, row[0], n, title, s.path, s.body, *(s.pages or (None, None)))
                    for n, s in enumerate(sections)
                ],
            )
    return True
