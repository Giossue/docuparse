"""Repeat the searches that agents wrote in past evaluations, to measure a change without spending quota.

    python -m evals.replay

Only the first search for each question: the agent wrote it before seeing any result, so it does not
depend on the version that was running. This is how the product is used; evals.run sends the
question as it is, which no agent does.
"""

import json

from docuparse.clients import client_password
from docuparse.database import connect_admin, connect_client
from evals.corpus import ROOT, load_questions
from evals.run import is_expected

SETS = {
    "vocabulary": ("agent", ROOT / "questions.jsonl"),
    "official": ("agent-official", ROOT / "official" / "questions.jsonl"),
    "published": ("agent-published", ROOT / "official" / "published_questions.jsonl"),
    "spreadsheets": ("agent-tables", ROOT / "official" / "table_questions.jsonl"),
    "hard": ("agent-hard", ROOT / "hard" / "questions.jsonl"),
}


def show(name: str, ranks: list[int | None]) -> None:
    found = [rank for rank in ranks if rank]
    first, five = sum(rank == 1 for rank in found), sum(rank <= 5 for rank in found)
    print(f"{name:<13} {len(ranks):>3} {first:>6} {five:>6} {sum(1 / rank for rank in found) / len(ranks):>5.2f}")


def main() -> None:
    with connect_admin() as admin:
        clients = dict(admin.execute("SELECT slug, id FROM docuparse.client").fetchall())
        places = {
            section: {"document": document, "path": path}
            for section, document, path in admin.execute(
                "SELECT section.id, slug, section.title || ' > ' || path FROM docuparse.section"
                " JOIN docuparse.document ON document.client_id = section.client_id AND document.id = document_id"
            )
        }
    every: list[int | None] = []
    print(f"{'':<13} {'n':>3} {'first':>6} {'top 5':>6} {'MRR':>5}")
    for name, (file, source) in SETS.items():
        questions = {question.id: question for question in load_questions(source)}
        ranks: list[int | None] = []
        for line in (ROOT / "results" / f"2026-12-26-{file}.jsonl").read_text("utf-8").splitlines():
            record = json.loads(line)
            question = questions[record["id"]]
            asked = next((call["input"] for call in record["calls"] if call["tool"] == "search"), None)
            if question.document is None or asked is None:
                continue
            client = clients[question.client]
            with connect_client(client, client_password(client)) as connection:
                sections = connection.execute(
                    "SELECT section_id FROM docuparse.search_sections(%s, 50, %s, %s)",
                    (asked["queries"], asked.get("documents"), asked.get("collections")),
                ).fetchall()
            order = (rank for rank, (id_,) in enumerate(sections, 1) if is_expected(question, places[id_]))
            ranks.append(next(order, None))
        show(name, ranks)
        every += ranks
    show("TOTAL", every)


if __name__ == "__main__":
    main()
