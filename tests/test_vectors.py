import base64
import json
from array import array

import pytest

from docuparse.database import connect_admin
from docuparse.ingest import SectionInput, put_document
from evals import vectors
from evals.corpus import ROOT
from tests.conftest import TEST_DATABASE


def test_chunks_cover_the_text_and_keep_their_heading():
    body = " ".join(f"palabra{n}" for n in range(1_000))
    pieces = list(vectors.chunks("Ley > Art. 1", body))
    assert len(pieces) > 5 and all(len(piece) <= vectors.CHUNK + 20 for piece in pieces)
    assert all(piece.startswith("Ley > Art. 1\n") for piece in pieces)
    texts = [piece.removeprefix("Ley > Art. 1\n") for piece in pieces]
    assert all(text in body for text in texts) and texts[0][:9] == body[:9] and texts[-1][-9:] == body[-9:]
    assert {word for text in texts for word in text.split()} == set(body.split())
    assert all(one.split()[-1] in two.split() for one, two in zip(texts, texts[1:]))  # They overlap
    assert list(vectors.chunks("T", "corto")) == ["T\ncorto"]
    assert len(list(vectors.chunks("T", "x" * 10_000))) < 20


def test_fusion_and_similarity_order():
    assert vectors.fuse([1, 2, 3], [3, 1]) == [1, 3, 2]
    assert vectors.by_similarity([1, 0], {7: [[0, 1], [0.9, 0]], 8: [[0.5, 0.5]], 9: [[0, 1]]}) == [7, 8, 9]


def test_cache_avoids_paying_twice(tmp_path, monkeypatch):
    asked = []

    def ask(self, texts):
        asked.extend(texts)
        return [base64.b64encode(array("f", [len(text), 1])).decode() for text in texts]

    monkeypatch.setattr(vectors.OpenAI, "_ask", ask)
    assert vectors.OpenAI("k", tmp_path)(["a", "bbb", "a"]) == [[1, 1], [3, 1], [1, 1]]
    assert vectors.OpenAI("k", tmp_path)(["bbb", "cc"]) == [[3, 1], [2, 1]]
    assert asked == ["a", "bbb", "cc"]
    [file] = tmp_path.iterdir()
    file.write_bytes(file.read_bytes()[:-9])  # Stopped while writing the last one
    assert vectors.OpenAI("k", tmp_path)(["a", "cc"]) == [[1, 1], [2, 1]]
    assert vectors.OpenAI("k", tmp_path)(["a", "bbb", "cc"]) == [[1, 1], [3, 1], [2, 1]]
    assert asked == ["a", "bbb", "cc", "cc"]


def test_the_key_never_reaches_files_or_messages(tmp_path, monkeypatch):
    def refuse(request, timeout):
        assert request.full_url == vectors.URL and request.get_header("Authorization") == "Bearer sk-secreta"
        body = json.dumps({"error": {"code": "invalid_api_key", "message": "Incorrect key: sk-secreta"}}).encode()
        raise vectors.urllib.error.HTTPError(request.full_url, 401, "no", {}, __import__("io").BytesIO(body))

    monkeypatch.setattr(vectors.urllib.request, "urlopen", refuse)
    with pytest.raises(SystemExit) as caught:
        vectors.OpenAI("sk-secreta", tmp_path)(["a"])
    assert str(caught.value) == "OpenAI answered 401 (invalid_api_key)"
    assert "secreta" not in "".join(file.read_text() for file in tmp_path.iterdir())


def test_comparison_ranks_the_expected_sections(clients, monkeypatch):
    """With perfect vectors every answer comes first, which checks everything but the model."""
    monkeypatch.setattr(vectors, "connect_admin", lambda: connect_admin(TEST_DATABASE))
    monkeypatch.setattr(vectors, "SETS", {"fictional": ROOT / "questions.jsonl"})
    questions = {q.text: q for q in vectors.load_questions(ROOT / "questions.jsonl") if q.document}
    order = sorted({f" > {q.section}\n" for q in questions.values()})

    def embed(texts):
        def one(text):
            wanted = f" > {questions[text].section}\n" if text in questions else None
            return [float(section == wanted or (wanted is None and section in text)) for section in order]

        return list(map(one, texts))

    # Rows that other tests rolled back still count in the statistics of the BM25 index.
    with connect_admin(TEST_DATABASE, autocommit=True) as admin:
        admin.execute("REINDEX INDEX docuparse.section_bm25")
    results = vectors.compare(embed)["fictional"]
    assert set(results) == {"BM25", "vectors", "both"} and len(results["BM25"]) == 56
    assert sum(rank == 1 for rank in results["vectors"].values()) >= 50
    assert sum(bool(rank and rank <= 5) for rank in results["BM25"].values()) == 41


def test_private_documents_never_leave(clients, db, monkeypatch):
    put_document(db, clients["casa-nogal"], "general", "secreto", "Secreto", [SectionInput("A", "Clave: 1234.")])

    class Admin:
        info = db.info

        def __enter__(self):
            return db

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(vectors, "connect_admin", Admin)
    monkeypatch.setattr(vectors, "SETS", {"fictional": ROOT / "questions.jsonl"})
    sent = []
    with pytest.raises(SystemExit, match="Nothing was sent.*casa-nogal/secreto"):
        vectors.compare(sent.append)
    assert sent == []
