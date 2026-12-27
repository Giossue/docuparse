"""Real documents of four trades, found on the internet: a clinic, a law office, a shop and a teacher.

    python -m evals.real

PDF, Word, PowerPoint, Excel and CSV as their authors published them. Stores each trade as a client and
measures the search alone. The agent is measured with evals.agent, on the same questions.
"""

from collections import defaultdict
from pathlib import Path

from evals.corpus import load_questions
from evals.run import measure
from evals.sources import check_questions, read_sources, store

HERE = Path(__file__).parent
QUESTIONS = HERE / "questions.jsonl"


def main() -> None:
    sources, documents = read_sources(HERE / "sources.json")
    questions = load_questions(QUESTIONS)
    check_questions(questions, documents)
    trades: dict[str, list[dict]] = defaultdict(list)
    for source in sources:
        trades[source["client"]].append(source)
        print(f"{source['client']}/{source['slug']}: {len(documents[source['slug']])} sections")
    for client, own in trades.items():
        store(client, own, documents)
    measure(questions)


if __name__ == "__main__":
    main()
