"""Read spreadsheets as typed tables, each with a section that describes it for search."""

import math
import re
import zipfile
from collections.abc import Sequence
from datetime import date, datetime, time
from pathlib import Path
from typing import NamedTuple

import openpyxl

from docuparse.ingest import Column, SectionInput, TableInput
from docuparse.parsers.common import Content, UnreadableDocument, check_size

MAX_UNPACKED_BYTES = 500_000_000
MAX_CELLS = 2_000_000
MAX_COLUMNS = 200
MAX_TITLE = 200
MAX_LISTED = 4_000  # Characters of row labels listed per column, so search can find them
MISSING = {"-", "--", "–", "—", "n/a", "n/d", "n.d.", "na", "nd", "s/d", "..", "...", "…"}

Value = str | int | float | bool | None
Row = list[object]


class _Table(NamedTuple):
    title: list[str]
    names: list[str]
    rows: list[Row]
    notes: list[str]
    left: int  # First column of the sheet that belongs to the table


def _clean(value: object) -> object:
    if isinstance(value, str):
        return " ".join(value.split()) or None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _filled(row: Row) -> int:
    return sum(value is not None for value in row)


def _is_header(row: Row) -> bool:
    """Names, or periods such as years and dates used as names."""
    values = [value for value in row if value is not None]
    names = [v for v in values if isinstance(v, str) and v.lower() not in MISSING]
    periods = [v for v in values if isinstance(v, date) or (type(v) is int and 1900 <= v <= 2100)]
    return bool(names) and len(names) + len(periods) == len(values)


def _name(value: object) -> str:
    if isinstance(value, datetime):
        value = value.date()
    return value.isoformat() if isinstance(value, date) else str(value)


def _unique_names(header: Row) -> list[str]:
    names: list[str] = []
    for number, value in enumerate(header, 1):
        base = name = f"Columna {number}" if value is None else _name(value)
        repeated = 1
        while name.casefold() in (other.casefold() for other in names):
            repeated += 1
            name = f"{base} ({repeated})"
        names.append(name)
    return names


def _blocks(rows: Sequence[Row]) -> list[list[Row]]:
    blocks: list[list[Row]] = [[]]
    for row in rows:
        if _filled(row):
            blocks[-1].append(row)
        elif blocks[-1]:
            blocks.append([])
    return [block for block in blocks if block]


def _texts(rows: Sequence[Row]) -> list[str]:
    return [" ".join(_name(value) for value in row if value is not None) for row in rows]


def _find_tables(rows: Sequence[Row]) -> tuple[list[_Table], list[str]]:
    """Tables of a sheet, with the text above as their title and the text below as notes."""
    tables: list[_Table] = []
    pending: list[str] = []
    for block in _blocks(rows):
        width = max(map(_filled, block))
        needed = max(2, math.ceil(width / 2))
        start = next((n for n, row in enumerate(block) if _filled(row) >= needed), len(block))
        body = block[start + 1 :]
        previous = tables[-1] if tables else None
        if start < len(block) and _is_header(block[start]) and any(_filled(row) >= 2 for row in body):
            header = block[start]
            columns = [n for n, value in enumerate(header) if value is not None]
            left, right = columns[0], columns[-1] + 1
            for row in body:  # Data may go beyond the last named column
                right = max([right, *(n + 1 for n, value in enumerate(row) if value is not None)])
            names = _unique_names(header[left:right])
            table = _Table([*pending, *_texts(block[:start])], names, [], [], left)
            tables.append(table)
            pending = []
        elif previous and not pending and width >= 2 and not _is_header(block[start]):
            table, body = previous, block  # Rows after a blank line inside the same table
        else:
            text = _texts(block)
            if previous and width == 1 and not pending and not previous.notes:
                previous.notes.extend(text)
            else:
                pending += text
            continue
        for row in body:
            cells = row[table.left : table.left + len(table.names)]
            alone = _filled(row) == 1 and len(table.names) > 2
            if alone and isinstance(next(v for v in row if v is not None), str):
                table.notes.extend(_texts([row]))
            else:
                table.rows.append(cells)
    return tables, pending


def _to_table(names: Sequence[str], rows: Sequence[Row]) -> TableInput:
    columns: list[Column] = []
    stored: list[list[Value]] = [[] for _ in rows]
    for index, name in enumerate(names):
        values = [
            None if isinstance(row[index], str) and row[index].lower() in MISSING else row[index] for row in rows
        ]
        present = [value for value in values if value is not None]
        if present and all(isinstance(v, int | float) and not isinstance(v, bool) for v in present):
            kind = "number"
        elif present and all(isinstance(v, date) for v in present):
            kind = "date"
        else:
            # Keep the original marks: in a column of text, "-" may mean something.
            kind, values = "text", [row[index] for row in rows]
        columns.append(Column(name, kind))
        for cells, value in zip(stored, values, strict=True):
            if value is None or kind == "number":
                cells.append(value)
            elif isinstance(value, date | time):
                midnight = isinstance(value, datetime) and value.time() == time()
                cells.append((value.date() if midnight else value).isoformat())
            else:
                cells.append(str(value))
    return TableInput(columns, stored)


def _describe(table: _Table, data: TableInput) -> str:
    lines = [*table.title, f"Tabla de {len(data.rows)} filas. Columnas: {', '.join(table.names)}."]
    for index, column in enumerate(data.columns):
        if column.kind == "text":
            labels = "; ".join(dict.fromkeys(str(row[index]) for row in data.rows if row[index] is not None))
            if labels:
                shown = labels if len(labels) <= MAX_LISTED else labels[:MAX_LISTED].rpartition(";")[0] + "; …"
                lines.append(f"{column.name}: {shown}")
    return "\n".join([*lines, *table.notes])


def _check_archive(file: Path) -> None:
    try:
        with zipfile.ZipFile(file) as archive:
            unpacked = sum(entry.file_size for entry in archive.infolist())
    except (zipfile.BadZipFile, OSError) as error:
        raise UnreadableDocument(f"{file.name} is damaged, protected or is not an Excel file") from error
    if unpacked > MAX_UNPACKED_BYTES:
        raise UnreadableDocument(f"{file.name} is too large once unpacked")


def read_excel(file: Path) -> Content:
    check_size(file)
    _check_archive(file)
    try:
        # Read-only mode streams the cells; formulas give the result Excel saved last.
        workbook = openpyxl.load_workbook(file, read_only=True, data_only=True)
    except Exception as error:  # openpyxl raises many kinds of error on malformed files
        raise UnreadableDocument(f"{file.name} is damaged or is not an Excel file") from error
    sections: list[SectionInput] = []
    warnings: list[str] = []
    cells = 0
    try:
        for sheet in workbook.worksheets:
            sheet.reset_dimensions()  # The size a file declares for a sheet may be wrong
            rows: list[Row] = []
            for values in sheet.iter_rows(values_only=True):
                if len(values) > MAX_COLUMNS and any(v is not None for v in values[MAX_COLUMNS:]):
                    raise UnreadableDocument(f"{file.name}: sheet {sheet.title} has over {MAX_COLUMNS} columns")
                rows.append([_clean(value) for value in values[:MAX_COLUMNS]])
                cells += len(rows[-1])
                if cells > MAX_CELLS:
                    raise UnreadableDocument(f"{file.name} has more than {MAX_CELLS} cells")
            width = max(map(len, rows), default=0)
            for row in rows:
                row.extend([None] * (width - len(row)))
            if sheet.sheet_state != "visible":
                warnings.append(f"sheet {sheet.title} is hidden in the file, but it was added")
            name = re.sub(r"\s*>\s*", " ", sheet.title).strip()
            tables, loose = _find_tables(rows)
            for number, table in enumerate(tables, 1):
                title = re.sub(r"\s*>\s*", " ", ". ".join(table.title))
                label = title[:MAX_TITLE] or (f"Tabla {number}" if len(tables) > 1 else "")
                data = _to_table(table.names, table.rows)._replace(notes=" ".join(table.notes))
                path = f"{name} > {label}" if label else name
                sections.append(SectionInput(path, _describe(table, data), table=data))
            if loose:
                sections.append(SectionInput(f"{name} > Texto" if tables else name, "\n".join(loose)))
    except UnreadableDocument:
        raise
    except Exception as error:
        raise UnreadableDocument(f"{file.name} is damaged") from error
    finally:
        workbook.close()
    if not sections:
        raise UnreadableDocument(f"{file.name} is empty")
    return Content(sections, warnings)
