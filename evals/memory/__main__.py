"""Words that no model can guess: does the agent answer better after someone explained them once?

    python -m evals.memory OUTPUT_FOLDER --dry-run   # no agent, only checks the questions and the search
    python -m evals.memory OUTPUT_FOLDER             # 24 runs of Claude Code: ask the user first

Three steps with the same agent: the questions without memory; eight conversations where a person
explains a word while asking something else; and the first questions again. What was learned in
the second step is the only difference. The questions cannot be answered without the word, so this
measures whether the agent learns and uses it, not how much a real shop would gain.
"""

import argparse
import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from docuparse import memory, tools
from docuparse.clients import client_password, ensure_client
from docuparse.database import connect_admin, connect_client
from docuparse.ingest import SectionInput, put_document
from evals.agent import ask, report
from evals.corpus import Question, load_questions, load_sections
from evals.run import is_expected

HERE = Path(__file__).parent
CLIENT, SOURCE = "nogal-jerga", "casa-nogal"
TAUGHT = {
    "J01-a": ("la Bestia", "Batidora Brisa Pro"), "J02-a": ("el Abuelo", "Sofá Ribera"),
    "J03-a": ("El Camaleón", "Vajilla Marea"), "J04-a": ("los azules", "Textiles Rivera"),
    "J05-a": ("la pecera", "zona urbana"), "J06-a": ("la hoja rosa", "nota de crédito"),
    "J07-a": ("faro", "punto de encuentro"), "J08-a": ("la mochila", "fondo"),
}  # fmt: skip


def load(name: str = CLIENT) -> int:
    """The shop's documents for a client of its own, with nothing learned."""
    documents: dict[str, list] = {}
    for section in load_sections():
        if section.client == SOURCE:
            documents.setdefault(section.document, []).append(section)
    with connect_admin() as admin:
        client = ensure_client(admin, name)
        for slug, sections in documents.items():
            put_document(admin, client, "general", slug, sections[0].title, [SectionInput(s.path, s.body) for s in sections])
        admin.execute("SELECT docuparse.refresh_terms(%s)", (client,))
        admin.execute("DELETE FROM docuparse.alias WHERE client_id = %s", (client,))
    return client


def check(client: int, taught: list[Question], questions: list[Question]) -> None:
    """The evidence exists, the special words do not, and one explanation is enough to point to the section."""
    bodies = {(s.document, s.path.rsplit(" > ", 1)[-1]): s.body for s in load_sections() if s.client == SOURCE}
    for question in taught + questions:
        assert question.evidence in bodies[question.places[0]], question.id
    with connect_client(client, client_password(client), learn=True) as connection, connection.transaction(force_rollback=True):
        for question in taught:
            said, means = TAUGHT[question.id]
            assert said in question.text, question.id
            known = connection.execute(
                "SELECT count(*) FROM docuparse.stem WHERE stem = ANY (docuparse.stems(%s))", (said,)
            ).fetchone()
            (section,) = connection.execute(
                "SELECT section.id FROM docuparse.section JOIN docuparse.document ON document.id = document_id"
                " WHERE slug = %s AND path LIKE '%%' || %s",
                (question.document, question.section),
            ).fetchone()
            memory.remember(connection, said, means, section)
            print(f"{question.id} {said!r}: {known[0]} of its words are in the documents")
        for question in questions:
            answer = json.loads(tools.search(connection, [question.text]))
            ranks = [n for n, result in enumerate(answer["results"], 1) if is_expected(question, result)]
            hints = [f"{alias['said']} = {alias['means']}" for alias in answer.get("remembered", [])]
            print(f"{question.id} search alone finds it at {ranks[0] if ranks else 'none'}; memory: {hints}")
            assert hints, question.id


def run(questions: Sequence[Question], client: int, file: Path, learn: bool) -> None:
    records = [json.loads(line) for line in file.read_text("utf-8").splitlines()] if file.exists() else []
    pending = [q for q in questions if q.id not in {record["id"] for record in records}]
    with ThreadPoolExecutor(4) as pool, file.open("a", encoding="utf-8") as output:
        jobs = [(q, pool.submit(ask, q, client, "sonnet", "docuparse.server", learn)) for q in pending]
        for question, job in jobs:
            try:
                records.append(job.result())
            except Exception as error:  # One failed run must not lose the others
                print(f"error: {question.id}: {str(error)[:300]}")
                continue
            output.write(json.dumps(records[-1], ensure_ascii=False) + "\n")
            output.flush()
    print(f"\n== {file.stem}")
    report(records, {question.id: question for question in questions})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    taught, questions = load_questions(HERE / "teach.jsonl"), load_questions(HERE / "questions.jsonl")
    client = load()
    check(client, taught, questions)
    if options.dry_run:
        return
    options.folder.mkdir(parents=True, exist_ok=True)
    run([replace(q, kind="sin memoria") for q in questions], client, options.folder / "without.jsonl", learn=False)
    run(taught, client, options.folder / "teach.jsonl", learn=True)
    with connect_admin() as admin:
        learned = admin.execute(
            "SELECT said, means, slug, path, times FROM docuparse.alias JOIN docuparse.document ON document.id = document_id"
            " WHERE alias.client_id = %s ORDER BY alias.id", (client,)
        ).fetchall()  # fmt: skip
    print("\n== learned", *learned, sep="\n")
    (options.folder / "learned.json").write_text(json.dumps(learned, ensure_ascii=False, indent=1) + "\n", "utf-8")
    run([replace(q, kind="con memoria") for q in questions], client, options.folder / "with.jsonl", learn=False)


if __name__ == "__main__":
    main()
