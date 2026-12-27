"""Hundreds of public documents in one collection: regulations, guides and manuals of three institutions of Ecuador.

    python -m evals.many

Many are versions of each other, which is where a search gets lost. The questions were written about
sections drawn at random, so they are not the easiest ones, and any section with the same evidence
counts as right. Downloads 1 GB the first time. The agent is measured with evals.agent.
"""

import hashlib
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from docuparse.clients import client_password, ensure_client
from docuparse.database import connect_admin, connect_client
from docuparse.ingest import finish, put_document
from docuparse.parsers.common import Content, UnreadableDocument
from docuparse.parsers.files import read_file
from evals.corpus import load_questions
from evals.run import is_expected
from evals.sources import CACHE, USER_AGENT

HERE = Path(__file__).parent
QUESTIONS = HERE / "questions.jsonl"
CLIENT = "gobierno"


def fetch(source: dict) -> Path:
    """Few at a time and with a pause: they are public servers."""
    file = CACHE / "many" / f"{source['slug']}.pdf"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        url = urllib.parse.quote(source["url"], safe=":/%?=&")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as answer:
            content = answer.read()
        time.sleep(0.4)
        if hashlib.sha256(content).hexdigest() != source["sha256"]:
            raise OSError("the publisher replaced it")
        file.write_bytes(content)
    return file


def read(source: dict) -> Content | str:
    try:
        return read_file(fetch(source))
    except (UnreadableDocument, OSError) as error:
        return str(error)


def main() -> None:
    sources = json.loads((HERE / "sources.json").read_text("utf-8"))
    missing = any(not (CACHE / "many" / f"{source['slug']}.pdf").exists() for source in sources)
    with ThreadPoolExecutor(3 if missing else 8) as pool, connect_admin() as connection:
        client = ensure_client(connection, CLIENT)
        left_out = 0
        for source, content in zip(sources, pool.map(read, sources), strict=True):
            if isinstance(content, str):
                left_out += 1
            else:
                put_document(connection, client, "general", source["slug"], source["title"], content.sections)
        finish(connection, client)
        places = {
            section: {"document": document, "path": path}
            for section, document, path in connection.execute(
                "SELECT section.id, slug, section.title || ' > ' || path FROM docuparse.section"
                " JOIN docuparse.document ON document.client_id = section.client_id AND document.id = document_id"
                " WHERE section.client_id = %s",
                (client,),
            )
        }
    print(f"{len(sources) - left_out} documents, {len(places)} sections; {left_out} could not be read")

    ranks, seconds = {}, []
    with connect_client(client, client_password(client)) as connection:
        for question in load_questions(QUESTIONS):
            if question.document is None:
                continue
            start = time.perf_counter()
            found = connection.execute("SELECT section_id FROM docuparse.search_sections(%s, 50)", ([question.text],)).fetchall()
            seconds.append(time.perf_counter() - start)
            order = (rank for rank, (section,) in enumerate(found, 1) if is_expected(question, places[section]))
            ranks[question.id] = next(order, None)
    found = [rank for rank in ranks.values() if rank]
    print(f"search alone: first {sum(r == 1 for r in found)}, top 5 {sum(r <= 5 for r in found)}, of {len(ranks)};"
          f" median {sorted(seconds)[len(seconds) // 2] * 1000:.0f} ms")
    print("not in the top 5:", {name: rank for name, rank in ranks.items() if not rank or rank > 5})


if __name__ == "__main__":
    main()
