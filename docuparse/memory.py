"""What people call something and what the documents call it, taught by an agent."""

import re

import psycopg

from docuparse.tools import InvalidRequest

MAX_SAID = 60
MAX_MEANS = 120
MAX_WORDS = 6
MAX_ALIASES = 1_000
PERSONAL = re.compile(r"@|\d(?:[\s.-]?\d){5}")  # Addresses, and numbers as long as an identity card or a telephone


def remember(connection: psycopg.Connection, said: str, means: str, section_id: int) -> str:
    """Save an alias, or confirm the one that exists. The documents must back it."""
    said, means = (" ".join(text.split()) for text in (said, means))
    for name, text, limit in (("said", said, MAX_SAID), ("means", means, MAX_MEANS)):
        if not text or len(text) > limit or "\0" in text:
            raise InvalidRequest(f"{name} must have between 1 and {limit} characters")
        if PERSONAL.search(text):
            raise InvalidRequest(f"{name} looks like personal data, which is never remembered")
    row = connection.execute(
        """
        SELECT section.client_id, document_id, path, docuparse.stems(%(said)s), docuparse.stems(%(means)s),
               docuparse.stems(search_text)
        FROM docuparse.section WHERE id = %(section)s::numeric
        """,
        {"said": said, "means": means, "section": section_id},
    ).fetchone()
    if row is None:
        raise InvalidRequest(f"section {section_id} does not exist")
    client, document, path, asked, explained, written = row
    if not 1 <= len(asked) <= MAX_WORDS:
        raise InvalidRequest(f"said must have between 1 and {MAX_WORDS} meaningful words")
    if not explained or not set(explained) <= set(written):
        raise InvalidRequest("means must be words copied from that section")
    if set(asked) <= set(written):
        raise InvalidRequest("that section already uses those words, so search finds it without help")
    # Agents of the same client may teach at once.
    connection.execute("SELECT pg_advisory_xact_lock(hashtext('docuparse.alias'), %s)", (client,))
    values = (client, said, asked, means, document, path)
    # The same conversation may repeat it, so it counts once a day.
    known = connection.execute(
        """
        UPDATE docuparse.alias
        SET means = %s, times = times + (confirmed_at < now() - interval '1 day')::int, confirmed_at = now()
        WHERE client_id = %s AND stems = %s AND document_id = %s AND path = %s
        """,
        (means, client, asked, document, path),
    )
    if known.rowcount:
        return f'Confirmed: "{said}" means "{means}"'
    (stored,) = connection.execute("SELECT count(*) FROM docuparse.alias").fetchone()
    if stored >= MAX_ALIASES:
        raise InvalidRequest("the memory is full; an administrator must review it")
    connection.execute(
        "INSERT INTO docuparse.alias (client_id, said, stems, means, document_id, path) VALUES (%s, %s, %s, %s, %s, %s)",
        values,
    )
    return f'Remembered: "{said}" means "{means}"'
