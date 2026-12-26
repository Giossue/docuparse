"""Variant A on official Ecuadorian documents, downloaded from their publishers and not stored here."""

import hashlib
import itertools
import json
import os
import re
import urllib.request
from datetime import date
from pathlib import Path

from docuparse.clients import client_password, ensure_client
from docuparse.database import connect_admin, connect_client
from docuparse.ingest import SectionInput, put_document
from docuparse.parsers.files import read_file
from docuparse.tables import query_table
from evals.corpus import load_questions
from evals.run import measure

HERE = Path(__file__).parent
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "docuparse"
CLIENT = "ecuador"
# Ours, and those published by Ecuadorian firms, copied word for word with their source.
QUESTIONS = [
    HERE / f"{name}.jsonl" for name in ("questions", "published_questions", "table_questions", "word_questions")
]
LAW_ARTICLES = 77


def fetch(source: dict) -> Path:
    file = CACHE / f"{source['slug']}{Path(source['url']).suffix}"
    if not file.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(source["url"], headers={"User-Agent": "docuparse-evals"})
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != source["sha256"]:
            raise SystemExit(f"{source['url']} is not the expected edition: the publisher replaced it")
        partial = file.with_suffix(".part")
        partial.write_bytes(content)
        partial.replace(file)
    return file


def check(documents: dict[str, list[SectionInput]]) -> None:
    """Fail if the parser loses an article or a question points to a missing or ambiguous section."""
    articles = [int(n) for s in documents["lopdp"] for n in re.findall(r"> Art\. (\d+)", s.path)]
    assert articles == list(range(1, LAW_ARTICLES + 1)), articles
    # This table comes last in the file, although the page shows it in section 3.4.
    [cities] = [s.path for s in documents["boletin-ipc-2026-11"] if "Santo Domingo 102,83 0,22%" in s.body]
    assert "> 3.4 Variaciones por regiones y ciudades" in cities, cities
    # This file has no heading styles, only paragraphs in bold and automatic letters.
    guide = [s.path for s in documents["formulacion-politicas-publicas"]]
    assert {"1. Diagnóstico", "2. Propuesta", "3. Gestión", "a. Planes", "b. Programas", "c. Proyectos"} <= {*guide}
    for question in itertools.chain(*map(load_questions, QUESTIONS)):
        for number, section in enumerate(question.sections):
            matches = [s for s in documents[question.document] if f" > {section}" in f" > {s.path}"]
            assert len(matches) == 1, (question.id, section, [s.path for s in matches])
            assert number or question.evidence in matches[0].body, question.id


def check_figures(client: int) -> None:
    """Figures read by hand in the INEC spreadsheet, asked the way an agent would."""
    with connect_client(client, client_password(client)) as connection:
        ids = dict(
            connection.execute(
                "SELECT split_part(path, ' > ', 1), id FROM docuparse.section"
                " JOIN docuparse.data_table ON section_id = section.id"
            ).fetchall()
        )

        def ask(sheet: str, **options) -> list:
            return json.loads(query_table(connection, ids[sheet], **options))["rows"]

        total = [{"column": "Descripción", "op": "=", "value": "costo total cfbc"}]
        assert ask("2.Costo_dominios", columns=["Guayaquil", "Nacional"], filters=total)[0][0] == 855.45458
        year = [{"column": "Periodo", "op": "=", "value": 2024}]
        assert ask("1.Costo_serie", columns=["Enero"], filters=year) == [[789.567946]]
        months = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre"]
        months += ["Octubre", "Noviembre", "Diciembre"]
        year = [{"column": "Periodo", "op": "=", "value": 2023}]
        [[mean]] = ask("1.Costo_serie", aggregates=[{"function": "avg", "columns": months}], filters=year)
        assert round(mean, 2) == 775.6
        # The groups must add up to the published total, city by city.
        groups = [{"column": "Nivel", "op": "=", "value": "Grupo"}]
        for city in ("Guayaquil", "Quito", "Loja", "Nacional"):
            [[added]] = ask("2.Costo_dominios", aggregates=[{"function": "sum", "column": city}], filters=groups)
            [[published]] = ask("2.Costo_dominios", columns=[city], filters=total)
            assert abs(added - published) < 0.001, (city, added, published)


def main() -> None:
    sources = json.loads((HERE / "sources.json").read_text("utf-8"))
    documents = {source["slug"]: read_file(fetch(source)).sections for source in sources}
    check(documents)
    print(f"{LAW_ARTICLES} of {LAW_ARTICLES} articles found, {sum(map(len, documents.values()))} sections\n")
    with connect_admin() as connection:
        client = ensure_client(connection, CLIENT)
        for source in sources:
            put_document(
                connection,
                client,
                "oficial",
                source["slug"],
                source["title"],
                documents[source["slug"]],
                date.fromisoformat(source["date"]) if "date" in source else None,
            )
        connection.execute("SELECT docuparse.refresh_terms(%s)", (client,))
    check_figures(client)
    for file in QUESTIONS:
        print(f"\n== {file.name}")
        measure(load_questions(file))


if __name__ == "__main__":
    main()
