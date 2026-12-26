import json
from datetime import date, datetime

import openpyxl
import psycopg
import pytest

from docuparse import tools
from docuparse.clients import client_role
from docuparse.ingest import put_document
from docuparse.parsers import common, excel
from docuparse.parsers.common import UnreadableDocument
from docuparse.parsers.excel import read_excel
from docuparse.tables import query_table
from tests.conftest import TEST_DATABASE

SALES = [
    ["VENTAS 2026"],
    ["(Dólares)"],
    [],
    ["Código", "Ciudad", "Fecha", "Unidades", "Total", None],
    ["007", "Quito", datetime(2026, 1, 5), 2, 10.5, None],
    ["0012", "Guayaquil", datetime(2026, 2, 1), 3, 0.1, "revisar"],
    ["0013", "quito", datetime(2026, 2, 9), "-", 0.2, None],
    [],
    ["0014", "Cuenca", datetime(2026, 3, 1), 5, None, None],
    [],
    ["Nota: precios sin IVA."],
]


def save(path, **sheets):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    book.save(path)
    return path


@pytest.fixture
def sales(db, clients, tmp_path):
    """A table seen as its client, with the id to query it."""
    content = read_excel(save(tmp_path / "ventas.xlsx", Ventas=SALES, Otra=[["A", "B"], ["x", "y"]]))
    put_document(db, clients["casa-nogal"], "general", "ventas", "Ventas", content.sections, date(2026, 3, 31))
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    [found] = db.execute("SELECT id FROM docuparse.section WHERE path LIKE 'Ventas > %%'").fetchall()
    return lambda **options: json.loads(query_table(db, found[0], **options))


def test_table_keeps_types_title_notes_and_rows_after_a_blank_line(tmp_path):
    [section] = read_excel(save(tmp_path / "v.xlsx", Ventas=SALES)).sections
    assert section.path == "Ventas > VENTAS 2026. (Dólares)"
    names, kinds = zip(*section.table.columns, strict=True)
    assert names == ("Código", "Ciudad", "Fecha", "Unidades", "Total", "Columna 6")
    assert kinds == ("text", "text", "date", "number", "number", "text")
    assert section.table.rows == [
        ["007", "Quito", "2026-01-05", 2, 10.5, None],
        ["0012", "Guayaquil", "2026-02-01", 3, 0.1, "revisar"],
        ["0013", "quito", "2026-02-09", None, 0.2, None],
        ["0014", "Cuenca", "2026-03-01", 5, None, None],
    ]
    assert section.table.notes == "Nota: precios sin IVA."
    assert "Guayaquil" in section.body and "precios sin IVA" in section.body


def test_several_tables_and_loose_text_are_kept_apart(tmp_path):
    rows = [["Norte"], ["Mes", 2025, 2026], ["Enero", 1, 2], [], ["Sur"], ["Mes", "Mes"], ["Enero", 3], ["Febrero", 4]]
    sections = read_excel(save(tmp_path / "v.xlsx", Hoja=rows, Aviso=[["Solo un texto"]])).sections
    assert [(s.path, [c.name for c in s.table.columns] if s.table else None) for s in sections] == [
        ("Hoja > Norte", ["Mes", "2025", "2026"]),
        ("Hoja > Sur", ["Mes", "Mes (2)"]),
        ("Aviso", None),
    ]


def test_names_missing_above_the_first_or_last_column_do_not_lose_data(tmp_path):
    rows = [[None, "Enero", "Febrero"], ["Quito", 1, 2, "ojo"], ["Loja", 3, 4]]
    [section] = read_excel(save(tmp_path / "v.xlsx", H=rows)).sections
    assert [c.name for c in section.table.columns] == ["Columna 1", "Enero", "Febrero", "Columna 4"]
    assert section.table.rows == [["Quito", 1, 2, "ojo"], ["Loja", 3, 4, None]]


def test_what_the_sheet_shows_is_kept(tmp_path):
    book = openpyxl.Workbook()
    book.active.append(["Código", "IVA"])
    book.active.append([12, 0.15])
    book.active["A2"].number_format, book.active["B2"].number_format = "0000", "0%"
    book.save(tmp_path / "v.xlsx")
    [section] = read_excel(tmp_path / "v.xlsx").sections
    assert section.table.rows == [["0012", 0.15]] and section.table.columns[0].kind == "text"
    assert section.table.notes == "Porcentajes guardados como fracción (0.25 = 25 %): IVA."


def test_text_alone_is_data_in_the_middle_and_a_note_at_the_end(tmp_path):
    rows = [["Zona", "A", "B"], ["Costa"], ["Manta", 1, 2], ["Fuente: propia"], [], ["Nota: segunda"]]
    pairs = [["Mes", "Total"], ["Enero", 1], ["Febrero"], ["Nota: provisional"]]
    first, second = read_excel(save(tmp_path / "v.xlsx", H=rows, P=pairs)).sections
    assert first.table.rows == [["Costa", None, None], ["Manta", 1, 2]]
    assert first.table.notes == "Fuente: propia Nota: segunda"
    assert second.table.rows == [["Enero", 1], ["Febrero", None]] and second.table.notes == "Nota: provisional"


def test_title_after_a_blank_line_belongs_to_the_next_table(tmp_path):
    table = [["Mes", "N"], ["Enero", 1]]
    rows = [["Norte"], [], *table, [], ["Fuente: X"], [], ["Sur"], [], *table]
    first, second = read_excel(save(tmp_path / "v.xlsx", H=rows)).sections
    assert (first.path, first.table.notes, second.path) == ("H > Norte", "Fuente: X", "H > Sur")


def test_a_single_column_of_figures_is_a_table_and_prose_is_not(tmp_path):
    prose = [["Instrucciones"], ["Llenar en mayúsculas."], ["Enviar el lunes."]]
    series, text = read_excel(save(tmp_path / "v.xlsx", S=[["Edad"], [30], [41]], T=prose)).sections
    assert series.table.rows == [[30], [41]] and text.table is None


def test_every_product_can_be_searched_even_in_long_lists(db, clients, tmp_path):
    rows = [["Producto", "Precio"], *([f"Artefacto modelo{n}", n] for n in range(2_000))]
    [section] = read_excel(save(tmp_path / "v.xlsx", H=rows)).sections
    assert "modelo1999" not in section.body and len(section.body) < 5_000
    put_document(db, clients["casa-nogal"], "general", "lista", "Lista", [section])
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    [found] = json.loads(tools.search(db, ["modelo1999"]))["results"]
    assert found["document"] == "lista" and found["table"] is True


def test_mixed_column_stays_as_text(tmp_path):
    [section] = read_excel(save(tmp_path / "v.xlsx", H=[["Ref", "N"], [12, 1], ["A-1", 2], ["-", 3]])).sections
    assert section.table.columns[0].kind == "text"
    assert [row[0] for row in section.table.rows] == ["12", "A-1", "-"]


def test_unusable_files_say_why(tmp_path, monkeypatch):
    bad = tmp_path / "malo.xlsx"
    bad.write_bytes(b"nada")
    with pytest.raises(UnreadableDocument, match="damaged"):
        read_excel(bad)
    with pytest.raises(UnreadableDocument, match="empty"):
        read_excel(save(tmp_path / "vacio.xlsx", H=[]))
    good = save(tmp_path / "v.xlsx", H=SALES)
    for module, limit, reason in ((common, "MAX_BYTES", "larger"), (common, "MAX_UNPACKED_BYTES", "unpacked"),
                                  (excel, "MAX_CELLS", "cells"), (excel, "MAX_COLUMNS", "columns")):
        with monkeypatch.context() as patch:
            patch.setattr(module, limit, 5)
            with pytest.raises(UnreadableDocument, match=reason):
                read_excel(good)


def test_search_marks_the_table_and_finds_it_by_its_labels(db, sales):
    [first, *_] = json.loads(tools.search(db, ["Guayaquil 0012"], documents=["ventas"]))["results"]
    assert first["table"] is True and first["document"] == "ventas"
    assert "table" not in json.loads(tools.search(db, ["garantía"]))["results"][0]


def test_answers_carry_origin_date_and_notes(sales):
    response = sales(columns=["Código"], limit=1)
    assert response == {
        "document": "ventas", "date": "2026-03-31", "version": 1, "table": "Ventas > VENTAS 2026. (Dólares)",
        "notes": "Nota: precios sin IVA.", "columns": ["Código"], "total": 4, "rows": [["007"]], "next_offset": 1,
    }


@pytest.mark.parametrize(
    "filters, codes",
    [
        ([("ciudad", "=", "QUITO")], ["007", "0013"]),
        ([("Ciudad", "contains", "uayá")], ["0012"]),
        ([("Ciudad", "!=", "quito")], ["0012", "0014"]),
        ([("Unidades", ">=", 3)], ["0012", "0014"]),
        ([("Unidades", "=", "2")], ["007"]),
        ([("Unidades", "=", None)], ["0013"]),
        ([("Total", "!=", None), ("Fecha", ">=", "2026-02-01")], ["0012", "0013"]),
        ([("Código", "=", "7")], []),
        ([("Fecha", "=", "20260201")], ["0012"]),
        ([("Fecha", "=", "2026-02-01T00:00:00")], ["0012"]),
        ([("Ciudad", "=", "x' OR '1'='1")], []),
    ],
)
def test_filters(sales, filters, codes):
    conditions = [dict(zip(("column", "op", "value"), f, strict=True)) for f in filters]
    response = sales(columns=["Código"], filters=conditions)
    assert [row[0] for row in response["rows"]] == codes and response["total"] == len(codes)


def test_totals_are_exact_and_can_be_grouped_and_sorted(sales):
    total = sales(aggregates=[{"function": "sum", "column": "Total"}, {"function": "count"}])
    assert (total["columns"], total["rows"]) == (["sum(Total)", "count"], [[10.8, 4]])
    grouped = sales(
        group_by=["Ciudad"], aggregates=[{"function": "max", "column": "Total"}], order_by="max(Total)", descending=True
    )
    assert grouped["rows"] == [["Quito", 10.5], ["quito", 0.2], ["Guayaquil", 0.1], ["Cuenca", None]]
    assert sales(aggregates=[{"function": "avg", "column": "Unidades"}])["rows"] == [[3.333333]]
    assert sales(columns=["Código"], order_by="Unidades", descending=True)["rows"][0] == ["0014"]


@pytest.mark.parametrize(
    "function, expected", [("sum", 20.8), ("avg", round(20.8 / 6, 6)), ("count", 6), ("min", 0.1), ("max", 10.5)]
)
def test_one_result_across_several_columns_ignores_empty_cells(sales, function, expected):
    response = sales(aggregates=[{"function": function, "columns": ["Unidades", "Total"]}])
    assert response["columns"] == [f"{function}(2 columns, Unidades to Total)"]
    assert response["rows"] == [[expected]]


def test_across_columns_works_by_group_and_without_values(sales):
    totals = [{"function": "sum", "columns": ["Unidades", "Total"]}]
    assert sales(group_by=["Código"], aggregates=totals)["rows"][1] == ["0012", 3.1]
    missing = [{"column": "Código", "op": "=", "value": "nada"}]
    for function, expected in (("sum", None), ("avg", None), ("count", 0), ("max", None)):
        aggregate = [{"function": function, "columns": ["Unidades", "Total"]}]
        assert sales(aggregates=aggregate, filters=missing)["rows"] == [[expected]]


@pytest.mark.parametrize(
    "options, reason",
    [
        ({"columns": ["Precio"]}, "Columns: Código, Ciudad"),
        ({"filters": [{"column": "Total", "op": ">", "value": "mucho"}]}, "not a number"),
        ({"filters": [{"column": "Total", "op": ">", "value": "NaN"}]}, "not a number"),
        ({"filters": [{"column": "Fecha", "op": ">", "value": "ayer"}]}, "YYYY-MM-DD"),
        ({"filters": [{"column": "Total", "op": "; DROP", "value": 1}]}, "unknown op"),
        ({"filters": [{"column": "Total", "value": 1}]}, "exactly"),
        ({"aggregates": [{"function": "sum", "column": "Ciudad"}]}, "column of numbers"),
        ({"aggregates": [{"function": "pg_sleep", "column": "Total"}]}, "function"),
        ({"group_by": ["Ciudad"]}, "at least one aggregate"),
        ({"aggregates": [{"function": "sum", "columns": ["Total", "Ciudad"]}]}, "not a column of numbers"),
        ({"aggregates": [{"function": "sum", "columns": "Total"}]}, "a list"),
        ({"aggregates": [{"function": "sum", "column": "Total", "columns": ["Total"]}]}, "either"),
        ({"limit": 0}, "limit"),
        ({"offset": 4}, "beyond"),
        ({"filters": [{"column": "Total", "op": ["="], "value": 1}]}, "unknown op"),
        ({"aggregates": [{"function": ["sum"], "column": "Total"}]}, "function"),
    ],
)
def test_mistakes_are_explained(sales, options, reason):
    with pytest.raises(tools.InvalidRequest, match=reason):
        sales(**options)


def test_long_results_continue_within_the_budget(db, clients):
    from docuparse.ingest import Column, SectionInput, TableInput

    rows = [[n, f"Fila «{n}» " + "ñ" * (n % 40)] for n in range(500)]
    table = TableInput([Column("N", "number"), Column("Texto", "text")], rows)
    put_document(db, clients["casa-nogal"], "general", "x", "X", [SectionInput("Hoja", "x", table=table)])
    db.execute(f"SET LOCAL ROLE {client_role(clients['casa-nogal'], TEST_DATABASE)}")
    (section,) = db.execute("SELECT section_id FROM docuparse.data_table").fetchone()
    seen, offset = [], 0
    while offset is not None:
        raw = query_table(db, section, offset=offset, max_tokens=700)
        assert tools.estimate_tokens(raw) <= 700
        page = json.loads(raw)
        seen += [row[0] for row in page["rows"]]
        offset = page.get("next_offset")
    assert seen == list(range(500))


def test_small_budget_is_rejected_even_without_rows(sales):
    nothing = [{"column": "Código", "op": "=", "value": "nada"}]
    assert sales(filters=nothing)["rows"] == []
    with pytest.raises(tools.InvalidRequest, match="too small"):
        sales(filters=nothing, columns=["Código"] * 60, max_tokens=200)


def test_another_clients_table_does_not_exist(db, sales, clients):
    (table,) = db.execute("SELECT min(section_id) FROM docuparse.data_table").fetchone()
    db.execute("RESET ROLE")
    db.execute(f"SET LOCAL ROLE {client_role(clients['academia-faro'], TEST_DATABASE)}")
    with pytest.raises(tools.InvalidRequest, match="not a table"):
        query_table(db, table)


def test_agent_queries_have_a_time_limit(agent):
    connection = agent("casa-nogal")
    connection.execute("SET statement_timeout = '50ms'")
    with pytest.raises(psycopg.errors.QueryCanceled):
        connection.execute("SELECT pg_sleep(1)")
    assert agent("casa-nogal").execute("SHOW statement_timeout").fetchone() == ("10s",)
