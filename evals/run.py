"""Variant A: each question sent once, as written, to the search tool. No agent involved."""

import json
import re
from collections import defaultdict

from docuparse import tools
from docuparse.clients import client_password
from docuparse.database import connect_admin, connect_client
from evals.corpus import Question, load_questions


def is_section(section: str, path: str) -> bool:
    """Whether a heading of the path is `section`, or starts with it: "Art. 17." but not "Art. 152" for 152.1."""
    end = r"(?![\w.])" if section[-1].isalnum() else ""
    return re.search(rf"(?:^| > ){re.escape(section)}{end}", path) is not None


def is_expected(question: Question, result: dict) -> bool:
    return any(result["document"] == document and is_section(section, result["path"]) for document, section in question.places)


def measure(questions: list[Question]) -> None:
    with connect_admin() as admin:
        clients = dict(admin.execute("SELECT slug, id FROM docuparse.client").fetchall())

    ranks: dict[str, list[int | None]] = defaultdict(list)
    tokens: list[int] = []
    missed: list[str] = []
    for question in questions:
        client = clients[question.client]
        with connect_client(client, client_password(client)) as connection:
            raw = tools.search(connection, [question.text])
        tokens.append(tools.estimate_tokens(raw))
        results = json.loads(raw)["results"]
        if question.document is None:
            ranks[question.kind].append(1 if results else None)
            continue
        rank = next((n for n, result in enumerate(results, 1) if is_expected(question, result)), None)
        ranks[question.kind].append(rank)
        if rank is None or rank > 5:
            missed.append(f"  {question.id} [{question.kind}] {question.text} (rank {rank})")

    returned = ranks.pop("sin_respuesta", [])
    ranks["TOTAL"] = [rank for group in ranks.values() for rank in group]
    print(f"{'kind':<12} {'n':>3} {'top1':>5} {'top5':>5} {'found':>6} {'MRR':>5}")
    for kind, group in ranks.items():
        hits = [rank for rank in group if rank]
        shares = [sum(r <= k for r in hits) / len(group) for k in (1, 5)] + [len(hits) / len(group)]
        mrr = sum(1 / rank for rank in hits) / len(group)
        print(f"{kind:<12} {len(group):>3} {shares[0]:>5.0%} {shares[1]:>5.0%} {shares[2]:>6.0%} {mrr:>5.2f}")
    if returned:
        print(f"\nUnanswerable questions with results: {sum(map(bool, returned))}/{len(returned)}")
    print(f"Estimated tokens per search: mean {sum(tokens) / len(tokens):.0f}, max {max(tokens)}")
    print("\nNot in the top 5:", *missed, sep="\n")


if __name__ == "__main__":
    measure(load_questions())
