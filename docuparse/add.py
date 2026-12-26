"""Add files to a client: python -m docuparse.add --client SLUG file.pdf ..."""

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from docuparse.clients import ensure_client
from docuparse.database import connect_admin
from docuparse.ingest import put_document
from docuparse.parsers.common import UnreadableDocument, printable
from docuparse.parsers.files import read_file
from docuparse.parsers.sandbox import SandboxUnavailable


def make_slug(name: str) -> str:
    plain = name.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "documento"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--client", required=True, help="Created if it does not exist")
    parser.add_argument("--collection", default="general")
    parser.add_argument("--title", help="Only with a single file. Defaults to the file name")
    parser.add_argument(
        "--date", type=date.fromisoformat, metavar="YYYY-MM-DD", help="Date the documents state, if known"
    )
    options = parser.parse_args()
    if options.title and len(options.files) > 1:
        parser.error("--title needs a single file")

    failed = False
    with connect_admin() as connection:
        client = ensure_client(connection, options.client)
        added: dict[str, Path] = {}
        for file in options.files:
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
            title = options.title or file.stem
            changed = put_document(
                connection, client, options.collection, slug, title, sections, options.date
            )
            print(f"{printable(file.name)}: {len(sections)} sections" + ("" if changed else " (unchanged)"))
            for warning in warnings:
                print(f"warning: {printable(file.name)}: {warning}", file=sys.stderr)
        if not added:  # Do not leave an empty client behind
            connection.rollback()
            return 1
        connection.execute("SELECT docuparse.refresh_terms(%s)", (client,))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
