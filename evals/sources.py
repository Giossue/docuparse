"""Documents downloaded from their publishers. They are cached on this computer and not stored here."""

import hashlib
import json
import os
import re
import urllib.request
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from docuparse.clients import ensure_client
from docuparse.database import connect_admin
from docuparse.ingest import SectionInput, finish, put_document
from docuparse.parsers.files import read_file
from evals.corpus import Question
from evals.run import is_section

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "docuparse"

USER_AGENT = "Mozilla/5.0 (compatible; file-downloader)"  # Generic: it does not say who downloads

Documents = dict[str, list[SectionInput]]


def fetch(source: dict) -> Path:
    file = CACHE / f"{source['slug']}{source.get('suffix') or Path(source['url']).suffix}"
    if not file.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(source["url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != source["sha256"]:
            raise SystemExit(f"{source['url']} is not the expected edition: the publisher replaced it")
        partial = file.with_suffix(".part")
        partial.write_bytes(content)
        partial.replace(file)
    return file


def read_sources(file: Path) -> tuple[list[dict], Documents]:
    sources = json.loads(file.read_text("utf-8"))
    return sources, {source["slug"]: read_file(fetch(source)).sections for source in sources}


def check_questions(questions: Iterable[Question], documents: Documents) -> None:
    """Fail if a question points to a missing or ambiguous section, or quotes what it does not say."""
    for question in questions:
        for number, (document, section) in enumerate(question.places):
            matches = [s for s in documents[document] if is_section(section, s.path)]
            names = {re.sub(r" \(parte \d+ de \d+\)$", "", s.path) for s in matches}  # A long section comes in parts
            assert len(names) == 1, (question.id, section, names)
            assert number or any(question.evidence in " ".join(s.body.split()) for s in matches), question.id


def store(client_name: str, sources: list[dict], documents: Documents) -> int:
    with connect_admin() as connection:
        client = ensure_client(connection, client_name)
        for source in sources:
            put_document(
                connection,
                client,
                source.get("collection", "oficial"),
                source["slug"],
                source["title"],
                documents[source["slug"]],
                date.fromisoformat(source["date"]) if "date" in source else None,
            )
        finish(connection, client)
    return client
