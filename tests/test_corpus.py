from collections import Counter

import pytest

from evals.corpus import load_questions, load_sections, parse_markdown

SECTIONS = {(s.client, s.document, s.path): s for s in load_sections()}
QUESTIONS = load_questions()
ANSWERABLE = [q for q in QUESTIONS if q.kind != "sin_respuesta"]


def test_parser_keeps_heading_hierarchy():
    parsed = parse_markdown("c", "d", "# T\n\n## A\n\nuno\n\n### B\n\ndos\n\n## C\n\ntres\n")
    assert [(s.path, s.body) for s in parsed] == [("A", "uno"), ("A > B", "dos"), ("C", "tres")]


def test_identifiers_are_unique():
    assert len(SECTIONS) == len(load_sections())
    assert max(Counter(q.id for q in QUESTIONS).values()) == 1
    assert max(Counter((q.client, q.text) for q in QUESTIONS).values()) == 1


@pytest.mark.parametrize("question", ANSWERABLE, ids=lambda q: q.id)
def test_evidence_is_quoted_from_the_expected_section(question):
    section = SECTIONS[(question.client, question.document, question.section)]
    assert question.evidence in section.body


def test_unanswerable_questions_have_no_expected_section():
    unanswerable = [q for q in QUESTIONS if q.kind == "sin_respuesta"]
    assert unanswerable
    assert all(q.document is q.section is q.evidence is None for q in unanswerable)


def test_vocabulary_questions_share_no_stem_with_their_answer(db):
    """Otherwise plain keyword search could solve them and they would measure nothing."""
    shared = {}
    for question in (q for q in QUESTIONS if q.kind == "vocabulario"):
        section = SECTIONS[(question.client, question.document, question.section)]
        target = f"{section.title} {section.path} {section.body}"
        (stems,) = db.execute(
            """
            SELECT array(
                SELECT unnest(tsvector_to_array(to_tsvector('spanish', unaccent(%s))))
                INTERSECT
                SELECT unnest(tsvector_to_array(to_tsvector('spanish', unaccent(%s))))
            )
            """,
            (question.text, target),
        ).fetchone()
        if stems:
            shared[question.id] = stems
    assert shared == {}
