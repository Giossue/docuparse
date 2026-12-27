"""Check the search with public questions in Spanish that nobody here wrote. No agent and nothing sent out.

    pip install pyarrow && python -m evals.public

- MIRACL (CC BY-SA 4.0): questions by Spanish speakers and Wikipedia passages judged by people.
- xPQA (CDLA-Sharing 1.0): questions of shoppers on Amazon and the answers written for them.

Downloads 53 MB and uses a database of its own. Typos are not corrected here: only the ranking is measured.
"""

import math
import time
from pathlib import Path
from urllib.request import urlopen

from psycopg import sql

from docuparse.clients import client_password, provision
from docuparse.database import connect_admin, connect_client, migrate

DATABASE = "docuparse_public"
HUB = "https://huggingface.co/datasets/mteb"
SETS = {
    "miracl": f"{HUB}/MIRACLRetrievalHardNegatives/resolve/main/es-{{}}/dev-00000-of-00001.parquet",
    "xpqa": f"{HUB}/XPQARetrieval/resolve/main/spa-spa-{{}}/test-00000-of-00001.parquet",
}


def read(name: str, part: str) -> list[dict]:
    import pyarrow.parquet

    file = Path.home() / ".cache" / "docuparse" / "public" / f"{name}-{part}.parquet"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(SETS[name].format(part), timeout=60) as answer:
            file.write_bytes(answer.read())
    return pyarrow.parquet.read_table(file).to_pylist()


def load(name: str) -> int:
    """Every passage as a section of one document. Returns the client."""
    with connect_admin(DATABASE) as db:
        client = db.execute("SELECT docuparse.create_client(%s)", (name,)).fetchone()[0]
        collection = db.execute(
            "INSERT INTO docuparse.collection (client_id, name) VALUES (%s, 'x') RETURNING id", (client,)
        ).fetchone()[0]
        document = db.execute(
            "INSERT INTO docuparse.document (client_id, collection_id, slug, title, content_hash)"
            " VALUES (%s, %s, 'x', 'x', '') RETURNING id",
            (client, collection),
        ).fetchone()[0]
        columns = "client_id, document_id, position, title, path, body"
        with db.cursor() as cursor, cursor.copy(f"COPY docuparse.section ({columns}) FROM STDIN") as copy:
            for position, row in enumerate(read(name, "corpus")):
                copy.write_row((client, document, position, "", row.get("title") or "", row["text"]))
        db.execute("SELECT docuparse.refresh_terms(%s)", (client,))
        provision(db, client)
    with connect_admin(DATABASE, autocommit=True) as db:
        db.execute("VACUUM ANALYZE docuparse.section")
    return client


def measure(name: str, client: int) -> None:
    position = {row["id"]: number for number, row in enumerate(read(name, "corpus"))}
    right: dict[str, set[int]] = {}
    for row in read(name, "qrels"):
        if row["score"] > 0:
            right.setdefault(row["query-id"], set()).add(position[row["corpus-id"]])
    scores, seconds = [], []
    with connect_client(client, client_password(client, DATABASE), DATABASE) as db:
        for row in read(name, "queries"):
            if row["id"] not in right:
                continue
            good, start = right[row["id"]], time.perf_counter()
            found = db.execute(
                "SELECT position FROM docuparse.rank_sections(%s, 100) JOIN docuparse.section ON id = section_id ORDER BY rank",
                (row["text"],),
            ).fetchall()
            seconds.append(time.perf_counter() - start)
            hits = [rank for rank, (section,) in enumerate(found, 1) if section in good]
            gain = sum(1 / math.log2(rank + 1) for rank in hits if rank <= 10)
            best = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(good), 10) + 1))
            scores.append((gain / best, bool(hits) and hits[0] <= 5, len(hits) / len(good)))
    ndcg, five, recall = (sum(values) / len(scores) for values in zip(*scores, strict=True))
    middle = sorted(seconds)[len(seconds) // 2] * 1000
    print(f"{name:<7} {len(scores):>4} questions  nDCG@10 {ndcg:.3f}  top 5 {five:.1%}  recall@100 {recall:.1%}  {middle:.0f} ms")


def main() -> None:
    with connect_admin(autocommit=True) as server:
        server.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DATABASE)))
        server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect_admin(DATABASE) as db:
        migrate(db)
    for name in SETS:
        measure(name, load(name))


if __name__ == "__main__":
    main()
