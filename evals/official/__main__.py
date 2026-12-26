"""Variant A on official Ecuadorian documents, downloaded from their publishers and not stored here."""

import itertools
import json
import re
from pathlib import Path

from docuparse.clients import client_password
from docuparse.database import connect_client
from docuparse.tables import query_table
from evals.corpus import load_questions
from evals.run import measure
from evals.sources import Documents, check_questions, read_sources, store

HERE = Path(__file__).parent
CLIENT = "ecuador"
# Ours, and those published by Ecuadorian firms, copied word for word with their source.
QUESTIONS = [
    HERE / f"{name}.jsonl" for name in ("questions", "published_questions", "table_questions", "word_questions")
]
LAW_ARTICLES = 77


def check(documents: Documents) -> None:
    """Fail if the readers lose or misplace something these files are known to contain."""
    articles = [int(n) for s in documents["lopdp"] for n in re.findall(r"> Art\. (\d+)", s.path)]
    assert articles == list(range(1, LAW_ARTICLES + 1)), articles
    # This table comes last in the file, although the page shows it in section 3.4.
    [cities] = [s.path for s in documents["boletin-ipc-2026-11"] if "Santo Domingo 102,83 0,22%" in s.body]
    assert "> 3.4 Variaciones por regiones y ciudades" in cities, cities
    # This file has no heading styles, only paragraphs in bold and automatic letters.
    guide = [s.path for s in documents["formulacion-politicas-publicas"]]
    assert {"1. Diagnóstico", "2. Propuesta", "3. Gestión", "a. Planes", "b. Programas", "c. Proyectos"} <= {*guide}
    check_questions(itertools.chain(*map(load_questions, QUESTIONS)), documents)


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
    sources, documents = read_sources(HERE / "sources.json")
    check(documents)
    print(f"{LAW_ARTICLES} of {LAW_ARTICLES} articles found, {sum(map(len, documents.values()))} sections")
    check_figures(store(CLIENT, sources, documents))
    for file in QUESTIONS:
        print(f"\n== {file.name}")
        measure(load_questions(file))


if __name__ == "__main__":
    main()
