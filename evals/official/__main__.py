"""Variant A on official Ecuadorian documents, downloaded from their publishers and not stored here."""

import hashlib
import itertools
import json
import os
import re
import urllib.request
from datetime import date
from pathlib import Path

from docuparse.clients import ensure_client
from docuparse.database import connect_admin
from docuparse.ingest import SectionInput, put_document
from docuparse.parsers.pdf import read_pdf
from evals.corpus import load_questions
from evals.run import measure

HERE = Path(__file__).parent
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "docuparse"
CLIENT = "ecuador"
# Ours, and those published by Ecuadorian firms, copied word for word with their source.
QUESTIONS = [HERE / "questions.jsonl", HERE / "published_questions.jsonl"]
LAW_ARTICLES = 77


def fetch(source: dict) -> Path:
    file = CACHE / f"{source['slug']}.pdf"
    if not file.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(source["url"], headers={"User-Agent": "docuparse-evals"})
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != source["sha256"]:
            raise SystemExit(f"{source['url']} is not the expected edition: the publisher replaced it")
        partial = file.with_suffix(".part")
        partial.write_bytes(content)
        partial.replace(file)
    return file


def check(documents: dict[str, list[SectionInput]]) -> None:
    """Fail if the parser loses an article or a question points to a missing or ambiguous section."""
    articles = [int(n) for s in documents["lopdp"] for n in re.findall(r"> Art\. (\d+)", s.path)]
    assert articles == list(range(1, LAW_ARTICLES + 1)), articles
    # This table comes last in the file, although the page shows it in section 3.4.
    [cities] = [s.path for s in documents["boletin-ipc-2026-11"] if "Santo Domingo 102,83 0,22%" in s.body]
    assert "> 3.4 Variaciones por regiones y ciudades" in cities, cities
    for question in itertools.chain(*map(load_questions, QUESTIONS)):
        for number, section in enumerate(question.sections):
            matches = [s for s in documents[question.document] if f" > {section}" in f" > {s.path}"]
            assert len(matches) == 1, (question.id, section, [s.path for s in matches])
            assert number or question.evidence in matches[0].body, question.id


def main() -> None:
    sources = json.loads((HERE / "sources.json").read_text("utf-8"))
    documents = {source["slug"]: read_pdf(fetch(source)).sections for source in sources}
    check(documents)
    print(f"{LAW_ARTICLES} of {LAW_ARTICLES} articles found, {sum(map(len, documents.values()))} sections\n")
    with connect_admin() as connection:
        client = ensure_client(connection, CLIENT)
        for source in sources:
            put_document(
                connection,
                client,
                "oficial",
                source["slug"],
                source["title"],
                documents[source["slug"]],
                date.fromisoformat(source["date"]),
            )
        connection.execute("SELECT docuparse.refresh_terms(%s)", (client,))
    for file in QUESTIONS:
        print(f"\n== {file.name}")
        measure(load_questions(file))


if __name__ == "__main__":
    main()
