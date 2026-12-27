"""Few documents, hard questions: four laws with similar deadlines and fines, sums, exceptions and a repealed article.

Loads the laws and compares how BM25 and embeddings alone find the section. The agents are measured
with evals.agent, on the same questions.
"""

import re
from pathlib import Path

from evals.corpus import load_questions
from evals.sources import check_questions, read_sources, store
from evals.vectors import compare, make_client, show

HERE = Path(__file__).parent
QUESTIONS = HERE / "questions.jsonl"
CLIENT = "leyes"


def main() -> None:
    sources, documents = read_sources(HERE / "sources.json")
    for source in sources:
        paths = [section.path for section in documents[source["slug"]]]
        found = {int(n) for path in paths for n in re.findall(r"(?:^| > )Art\. (\d+)", path)}
        assert found == set(range(1, source["articles"] + 1)), source["slug"]
        print(f"{source['slug']}: {source['articles']} articles, all found, in {len(paths)} sections")
    check_questions(load_questions(QUESTIONS), documents)
    store(CLIENT, sources, documents)
    client = make_client()
    show(compare(client, {"hard": QUESTIONS}))
    print(f"\n{client.tokens} tokens sent to {client.model}")


if __name__ == "__main__":
    main()
