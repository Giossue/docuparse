"""Add files to a client."""

import re
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from docuparse.clients import ensure_client
from docuparse.database import connect_admin
from docuparse.ingest import finish, put_document
from docuparse.parsers.common import UnreadableDocument, printable
from docuparse.parsers.files import read_file
from docuparse.parsers.sandbox import SandboxUnavailable


def make_slug(name: str) -> str:
    plain = name.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "documento"


def add_files(
    files: Sequence[Path], client_name: str, collection: str, title: str | None = None, dated: date | None = None
) -> int:
    """Add what can be read and report the rest. Return 1 if some file was not added."""
    failed = False
    with connect_admin() as connection:
        client = ensure_client(connection, client_name)
        added: dict[str, Path] = {}
        any_changed = False
        for file in files:
            slug = make_slug(file.stem)
            try:
                if slug in added:
                    raise UnreadableDocument(f"{file}: would replace {added[slug]}; rename one of them")
                sections, warnings = read_file(file)
            except SandboxUnavailable as error:
                print(f"error: {error}", file=sys.stderr)
                connection.rollback()
                return 1
            except (UnreadableDocument, OSError) as error:
                print(f"error: {printable(str(error))}", file=sys.stderr)
                failed = True
                continue
            added[slug] = file
            changed = put_document(connection, client, collection, slug, title or file.stem, sections, dated)
            any_changed = any_changed or changed
            print(f"{printable(file.name)}: {len(sections)} sections" + ("" if changed else " (unchanged)"))
            for warning in warnings:
                print(f"warning: {printable(file.name)}: {warning}", file=sys.stderr)
        if not added:  # Do not leave an empty client behind
            connection.rollback()
            return 1
        if any_changed:
            finish(connection, client)
    return int(failed)
