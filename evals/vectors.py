"""Compare BM25 with OpenAI embeddings, alone and fused. Only an evaluation: the product uses none.

Needs DOCUPARSE_OPENAI_API_KEY in .env, a name of its own so that no other key is used by accident.
Sends the texts of the evaluation documents, fictional or published by the State, and the questions.
"""

import argparse
import base64
import hashlib
import json
import math
import os
import sys
import urllib.error
import urllib.request
from array import array
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path

from docuparse.clients import client_password
from docuparse.database import connect_admin, connect_client
from docuparse.settings import config_file, settings
from evals.corpus import ROOT, Question, load_questions, load_sections
from evals.run import is_expected

URL = "https://api.openai.com/v1/embeddings"
MODEL = "text-embedding-3-large"
CHUNK, OVERLAP = 1_500, 200  # Characters, close to the 400 tokens that retrieval systems usually take
BATCH = 100
LISTED = 20  # Results each method contributes
FUSION = 60
SETS = {
    "fictional": ROOT / "questions.jsonl",
    "official": ROOT / "official/questions.jsonl",
    "published by others": ROOT / "official/published_questions.jsonl",
    "spreadsheets": ROOT / "official/table_questions.jsonl",
    "word": ROOT / "official/word_questions.jsonl",
}

Vector = Sequence[float]
Embed = Callable[[Sequence[str]], list[Vector]]


def chunks(heading: str, body: str) -> Iterator[str]:
    """Overlapping pieces cut between words, each with the heading that gives it context."""
    start = 0
    while True:
        end = len(body)
        if end - start > CHUNK:
            end = body.rfind(" ", start + CHUNK // 2, start + CHUNK)
            end = end if end > 0 else start + CHUNK
        yield f"{heading}\n{body[start:end]}"
        if end == len(body):
            return
        space = body.find(" ", end - OVERLAP, end)
        start = space + 1 if space > start else end


class OpenAI:
    """Embeddings with a cache on disk, so repeating the comparison costs nothing."""

    def __init__(self, key: str, folder: Path):
        self.key, self.model, self.tokens = key, MODEL, 0
        self.file = folder / f"{MODEL}.jsonl"
        self.known: dict[str, str] = {}
        self.whole = not self.file.exists() or self.file.read_bytes()[-1:] in (b"", b"\n")
        if self.file.exists():
            lines = self.file.read_text("utf-8").splitlines(keepends=True)
            self.known = dict(json.loads(line) for line in lines if line.endswith("]\n"))  # Not one cut short

    def __call__(self, texts: Sequence[str]) -> list[Vector]:
        names = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
        missing = list({name: text for name, text in zip(names, texts, strict=True) if name not in self.known}.items())
        for start in range(0, len(missing), BATCH):
            batch = missing[start : start + BATCH]
            answers = self._ask([text for _, text in batch])
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with self.file.open("a", encoding="utf-8") as cache:
                for (name, _), encoded in zip(batch, answers, strict=True):
                    self.known[name] = encoded
                    cache.write("\n" * (cache.tell() > 0 and not self.whole) + json.dumps([name, encoded]) + "\n")
                    self.whole = True
        vectors = {name: array("f", base64.b64decode(self.known[name])).tolist() for name in set(names)}
        return [vectors[name] for name in names]

    def _ask(self, texts: Sequence[str]) -> list[str]:
        body = json.dumps({"model": MODEL, "input": texts, "encoding_format": "base64"}).encode()
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=60) as response:
                answer = json.load(response)
        except urllib.error.HTTPError as error:
            reason = json.loads(error.read() or b"{}").get("error", {}).get("code")
            raise SystemExit(f"OpenAI answered {error.code} ({reason})") from None
        self.tokens += answer["usage"]["total_tokens"]
        return [item["embedding"] for item in sorted(answer["data"], key=lambda item: item["index"])]


def fuse(*rankings: Sequence[int]) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, section in enumerate(ranking, 1):
            scores[section] = scores.get(section, 0) + 1 / (FUSION + rank)
    return sorted(scores, key=lambda section: (-scores[section], section))[:LISTED]


def by_similarity(question: Vector, sections: dict[int, list[Vector]]) -> list[int]:
    """Exact search: no approximate index that could lose results. A section is as close as its best chunk."""
    best = {section: max(math.sumprod(question, v) for v in vectors) for section, vectors in sections.items()}
    return sorted(best, key=lambda section: (-best[section], section))[:LISTED]


def make_client() -> OpenAI:
    key = settings().get("DOCUPARSE_OPENAI_API_KEY")
    if not key:
        sys.exit(f"Add DOCUPARSE_OPENAI_API_KEY=... to {config_file()} (Git ignores that file)")
    return OpenAI(key, Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "docuparse" / "embeddings")


def refuse_unknown(stored: Iterable[tuple[str, str]]) -> None:
    if unknown := set(stored) - known_documents():
        names = ", ".join(sorted(f"{client}/{document}" for client, document in unknown))
        raise SystemExit(f"Nothing was sent. These documents are not part of the evaluation: {names}")


def known_documents() -> set[tuple[str, str]]:
    """Client and document of everything that may leave this computer: the evaluation, and nothing else."""
    known = {(section.client, section.document) for section in load_sections()}
    for client, folder in (("ecuador", "official"), ("leyes", "hard")):
        sources = json.loads((ROOT / folder / "sources.json").read_text("utf-8"))
        known |= {(client, source["slug"]) for source in sources}
    return known


def compare(embed: Embed, sets: dict[str, Path] | None = None) -> dict[str, dict[str, dict[str, int | None]]]:
    """Rank of the right section by set, method and question. None if it is not among the first ones."""
    with connect_admin() as admin:
        database = admin.info.dbname
        clients = dict(admin.execute("SELECT slug, id FROM docuparse.client").fetchall())
        questions = {name: [q for q in load_questions(file) if q.document] for name, file in (sets or SETS).items()}
        used = {q.client for group in questions.values() for q in group}
        stored_documents = admin.execute(
            "SELECT client.slug, document.slug FROM docuparse.document JOIN docuparse.client ON client.id = client_id"
            " WHERE client.slug = ANY (%s)",
            (list(used),),
        ).fetchall()
        refuse_unknown(stored_documents)
        rows = admin.execute(
            "SELECT section.client_id, section.id, slug, section.title || ' > ' || path, body FROM docuparse.section"
            " JOIN docuparse.document ON document.client_id = section.client_id AND document.id = document_id"
            " WHERE section.client_id = ANY (%s)",
            ([clients[name] for name in used],),
        ).fetchall()
    places = {section: {"document": slug, "path": path} for _, section, slug, path, _ in rows}

    pieces = [
        (client, section, text)
        for client, section, _, path, body in rows
        for text in chunks(path, body)
    ]
    stored: dict[int, dict[int, list[Vector]]] = {}
    for (client, section, _), vector in zip(pieces, embed([text for *_, text in pieces]), strict=True):
        stored.setdefault(client, {}).setdefault(section, []).append(vector)

    def rank(question: Question, ranking: Sequence[int]) -> int | None:
        return next((n for n, section in enumerate(ranking, 1) if is_expected(question, places[section])), None)

    results: dict[str, dict[str, dict[str, int | None]]] = {}
    for name, group in questions.items():
        found = results[name] = {"BM25": {}, "vectors": {}, "both": {}}
        for question, vector in zip(group, embed([q.text for q in group]), strict=True):
            client = clients[question.client]
            with connect_client(client, client_password(client, database), database) as connection:
                words = [
                    section
                    for (section,) in connection.execute(
                        "SELECT section_id FROM docuparse.search_sections(%s, %s)", ([question.text], LISTED)
                    )
                ]
            meaning = by_similarity(vector, stored[client])
            for method, ranking in (("BM25", words), ("vectors", meaning), ("both", fuse(words, meaning))):
                found[method][question.id] = rank(question, ranking)
    return results


def show(results: dict[str, dict[str, dict[str, int | None]]]) -> None:
    print(f"{'questions':<20} {'n':>3}  {'method':<8} {'first':>5} {'top 5':>5} {'MRR':>5}")
    for name, methods in results.items():
        for method, ranks in methods.items():
            hits = [rank for rank in ranks.values() if rank]
            first, five = sum(rank == 1 for rank in hits), sum(rank <= 5 for rank in hits)
            mean = sum(1 / rank for rank in hits) / len(ranks)
            print(f"{name:<20} {len(ranks):>3}  {method:<8} {first:>5} {five:>5} {mean:>5.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="JSON file for the rank of every question")
    options = parser.parse_args()
    client = make_client()
    results = compare(client)
    show(results)
    print(f"\n{client.tokens} tokens sent to {MODEL}")
    report = {"model": MODEL, "chunk": CHUNK, "overlap": OVERLAP, "tokens": client.tokens, "ranks": results}
    options.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
