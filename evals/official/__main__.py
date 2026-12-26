"""Variant A on official Ecuadorian documents, downloaded from their publishers and not stored here."""

import hashlib
import json
import os
import re
import urllib.request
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
    for question in load_questions(HERE / "questions.jsonl"):
        if question.document:
            matches = [
                s for s in documents[question.document] if f" > {question.section}" in f" > {s.path}"
            ]
            assert len(matches) == 1, (question.id, [s.path for s in matches])
            assert question.evidence in matches[0].body, question.id


def main() -> None:
    sources = json.loads((HERE / "sources.json").read_text("utf-8"))
    documents = {source["slug"]: read_pdf(fetch(source)).sections for source in sources}
    check(documents)
    print(f"{LAW_ARTICLES} of {LAW_ARTICLES} articles found, {sum(map(len, documents.values()))} sections\n")
    with connect_admin() as connection:
        client = ensure_client(connection, CLIENT)
        for source in sources:
            put_document(
                connection, client, "oficial", source["slug"], source["title"], documents[source["slug"]]
            )
        connection.execute("SELECT docuparse.refresh_terms(%s)", (client,))
    measure(load_questions(HERE / "questions.jsonl"))


if __name__ == "__main__":
    main()
