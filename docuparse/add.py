"""Add files to a client: python -m docuparse.add --client SLUG file.pdf ..."""

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from docuparse.clients import ensure_client
from docuparse.database import connect_admin
from docuparse.ingest import put_document
from docuparse.parsers.pdf import UnreadableDocument, read_pdf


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
                if file.suffix.lower() != ".pdf":
                    raise UnreadableDocument(f"{file.name}: only PDF files are supported for now")
                sections, pages_without_text = read_pdf(file)
            except (UnreadableDocument, OSError) as error:
                print(f"error: {error}", file=sys.stderr)
                failed = True
                continue
            added[slug] = file
            title = options.title or file.stem
            changed = put_document(
                connection, client, options.collection, slug, title, sections, options.date
            )
            print(f"{file.name}: {len(sections)} sections" + ("" if changed else " (unchanged)"))
            if pages_without_text:
                pages = ", ".join(map(str, pages_without_text))
                print(f"warning: {file.name}: no text on pages {pages}, blank or scanned", file=sys.stderr)
        connection.execute("SELECT docuparse.refresh_terms(%s)", (client,))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
