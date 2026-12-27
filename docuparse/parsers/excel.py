"""Read spreadsheets as typed tables, each with a section that describes it for search."""

import csv
import io
import itertools
import math
import re
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime, time
from pathlib import Path
from typing import NamedTuple

import openpyxl

from docuparse.content import Column, SectionInput, TableInput
from docuparse.parsers.common import Content, UnreadableDocument, check_archive, check_size
from docuparse.parsers.text import decode

MAX_CELLS = 2_000_000
MAX_COLUMNS = 200
MAX_TITLE = 200
MAX_LISTED = 4_000  # Characters of row labels listed per column, so search can find them
MAX_LABELS = 1_000_000  # Characters of row labels that can be searched in one table
NOTE = re.compile(r"\s*(?:notas?|fuentes?|elabora|source|\*|\(|n\.? ?b\.)", re.I)
PADDED = re.compile(r"0{2,}")
DELIMITERS = ",;\t|"
CODE = re.compile(r"[-+]?0\d")
NUMBERS = {
    ".": re.compile(r"[-+]?[$€]?\s?[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s?€?"),
    ",": re.compile(r"[-+]?[$€]?\s?[-+]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?\s?€?"),
}
DATES = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d")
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


def _is_series(block: list[Row]) -> bool:
    """A single column of figures or dates under its name."""
    values = [next(value for value in row if value is not None) for row in block]
    return len(values) > 2 and isinstance(values[0], str) and not any(isinstance(v, str) for v in values[1:])


def _split_notes(body: list[Row], width: int) -> tuple[list[Row], list[str]]:
    """Text alone at the end of a table comments on it. Anywhere else it is part of the data."""
    end = len(body)
    while end and _filled(body[end - 1]) == 1:
        [text] = _texts([body[end - 1]])
        alone = next(value for value in body[end - 1] if value is not None)
        if not isinstance(alone, str) or not (width > 2 or NOTE.match(text)):
            break
        end -= 1
    return body[:end], _texts(body[end:])


def _find_tables(rows: Sequence[Row]) -> tuple[list[_Table], list[str]]:
    """Tables of a sheet, with the text above as their title and the text below as notes."""
    tables: list[_Table] = []
    pending: list[str] = []
    for block in _blocks(rows):
        width = max(map(_filled, block))
        needed = max(2, math.ceil(width / 2))
        start = next((n for n, row in enumerate(block) if _filled(row) >= needed), len(block))
        if width == 1 and _is_series(block):
            start = 0
        header, body = block[start] if start < len(block) else [], block[start + 1 :]
        previous = tables[-1] if tables else None
        if header and _is_header(header) and any(_filled(row) >= min(width, 2) for row in body):
            if previous:  # What follows a table is its notes until something else begins
                notes = list(itertools.takewhile(NOTE.match, pending))
                previous.notes.extend(notes)
                pending = pending[len(notes) :]
            body, notes = _split_notes(body, width)
            # Row labels often have no name above them, and data may go beyond the last name.
            used = [n for row in [header, *body] for n, value in enumerate(row) if value is not None]
            left, right = min(used), max(used) + 1
            names = _unique_names(header[left:right])
            rows_of_table = [row[left:right] for row in body]
            tables.append(_Table([*pending, *_texts(block[:start])], names, rows_of_table, notes, left))
            pending = []
        elif previous and not pending and header and not _is_header(header):
            # Rows after a blank line inside the same table.
            body, notes = _split_notes(block, len(previous.names))
            last = max(n for row in body for n, value in enumerate(row) if value is not None) + 1
            first = min(n for row in body for n, value in enumerate(row) if value is not None)
            if first < previous.left or last > previous.left + len(previous.names):
                pending += _texts(block)
                continue
            previous.rows.extend(row[previous.left : previous.left + len(previous.names)] for row in body)
            previous.notes.extend(notes)
        else:
            pending += _texts(block)
    if tables:
        tables[-1].notes.extend(pending)
        pending = []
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


def _labels(data: TableInput, index: int, limit: int) -> tuple[list[str], bool]:
    """Different texts of a column, up to a total length, and whether some were left out."""
    labels: dict[str, None] = {}
    size = 0
    for row in data.rows:
        value = row[index]
        if value is None or str(value) in labels:
            continue
        size += len(str(value)) + 2
        if size > limit:
            return list(labels), True
        labels[str(value)] = None
    return list(labels), False


def _describe(table: _Table, data: TableInput) -> str:
    lines = [*table.title, f"Tabla de {len(data.rows)} filas. Columnas: {', '.join(table.names)}."]
    for index, column in enumerate(data.columns):
        if column.kind == "text":
            shown, cut = _labels(data, index, MAX_LISTED)
            if shown:
                lines.append(f"{column.name}: {'; '.join(shown)}{'; …' if cut else ''}")
    return "\n".join([*lines, *table.notes])


def _all_labels(data: TableInput) -> tuple[str, bool]:
    """Labels the description leaves out, so search still finds the table by any of them."""
    left, found, cut = MAX_LABELS, [], False
    for index, column in enumerate(data.columns):
        if column.kind == "text" and _labels(data, index, MAX_LISTED)[1]:
            labels, more = _labels(data, index, left)
            found += labels
            left -= sum(len(label) + 2 for label in labels)
            cut = cut or more
    return "\n".join(found), cut


def _value(cell: object) -> object:
    """What the sheet shows when it differs from what it stores: codes such as 0012."""
    value = cell.value
    if type(value) is int and value >= 0 and PADDED.fullmatch(cell.number_format or ""):
        return str(value).zfill(len(cell.number_format))
    return _clean(value)


def _sheet(rows: list[Row], title: str, percent: set[int]) -> Content:
    """Sections of one sheet: one for each table, and another for text outside them."""
    sections: list[SectionInput] = []
    warnings: list[str] = []
    width = max(map(len, rows), default=0)
    for row in rows:
        row.extend([None] * (width - len(row)))
    tab = re.sub(r"\s*>\s*", " ", title).strip()
    tables, loose = _find_tables(rows)
    for number, table in enumerate(tables, 1):
        above = re.sub(r"\s*>\s*", " ", ". ".join(table.title))
        label = above[:MAX_TITLE] or (f"Tabla {number}" if len(tables) > 1 else "")
        data = _to_table(table.names, table.rows)
        shares = [
            column.name
            for n, column in enumerate(data.columns, table.left)
            if n in percent and column.kind == "number"
        ]
        if shares:
            table.notes.insert(0, f"Porcentajes guardados como fracción (0.25 = 25 %): {', '.join(shares)}.")
        data = data._replace(notes=" ".join(table.notes))
        labels, cut = _all_labels(data)
        if cut:
            warnings.append(f"sheet {title} has too many labels: some cannot be searched")
        path = f"{tab} > {label}" if label else tab
        sections.append(SectionInput(path, _describe(table, data), table=data, labels=labels))
    if loose:
        sections.append(SectionInput(tab, "\n".join(loose)))
    return Content(sections, warnings)


def read_excel(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    check_archive(file, name, "an Excel file")
    try:
        # Read-only mode streams the cells; formulas give the result Excel saved last.
        # An open file, because isolated files lose the extension openpyxl looks for in a path.
        source = file.open("rb")
        workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    except Exception as error:  # openpyxl raises many kinds of error on malformed files
        raise UnreadableDocument(f"{name} is damaged or is not an Excel file") from error
    sections: list[SectionInput] = []
    warnings: list[str] = []
    cells = 0
    try:
        for sheet in workbook.worksheets:
            sheet.reset_dimensions()  # The size a file declares for a sheet may be wrong
            rows: list[Row] = []
            percent: set[int] = set()
            for line in sheet.iter_rows():
                if len(line) > MAX_COLUMNS and any(cell.value is not None for cell in line[MAX_COLUMNS:]):
                    raise UnreadableDocument(f"{name}: sheet {sheet.title} has over {MAX_COLUMNS} columns")
                line = line[:MAX_COLUMNS]
                rows.append([None if cell.value is None else _value(cell) for cell in line])
                percent |= {
                    n for n, cell in enumerate(line) if cell.value is not None and "%" in (cell.number_format or "")
                }
                cells += len(rows[-1])
                if cells > MAX_CELLS:
                    raise UnreadableDocument(f"{name} has more than {MAX_CELLS} cells")
            if sheet.sheet_state != "visible":
                warnings.append(f"sheet {sheet.title} is hidden in the file, but it was added")
            found, problems = _sheet(rows, sheet.title, percent)
            sections += found
            warnings += problems
    except UnreadableDocument:
        raise
    except Exception as error:
        raise UnreadableDocument(f"{name} is damaged") from error
    finally:
        workbook.close()
        source.close()
    if not sections:
        raise UnreadableDocument(f"{name} is empty")
    return Content(sections, warnings)


def _delimiter(text: str) -> str:
    """The separator that gives the most lines the same number of columns, above one."""

    def score(delimiter: str) -> tuple[int, int]:
        sample = itertools.islice(csv.reader(io.StringIO(text), delimiter=delimiter), 200)
        widths = Counter(len(row) for row in sample if len(row) > 1)
        width, lines = max(widths.items(), key=lambda item: (item[1], item[0]), default=(0, 0))
        return lines, width

    return max(DELIMITERS, key=score)


def _number_style(values: Sequence[str]) -> str | None:
    """How a column writes its numbers, if all of them are numbers: the decimal mark, "." or ","."""
    if any(CODE.match(value) or sum(map(str.isdigit, value)) > 15 for value in values):
        return None  # 0012 is a code: as a number it would lose its zeros, and a very long one its last digits
    styles = [mark for mark, pattern in NUMBERS.items() if all(pattern.fullmatch(value) for value in values)]
    if len(styles) == 2 and any("," in value or "." in value for value in values):
        # Only thousands or only decimals: "1,234" and "1.234" read differently in each style.
        return None if any(re.search(r"[.,]\d{3}$", value) for value in values) else styles[0]
    return styles[0] if styles else None


def _typed(column: list[str | None]) -> list[object]:
    """A CSV only has text: numbers and dates are recognized if the whole column agrees."""
    values = [value for value in column if value is not None and value.lower() not in MISSING]
    if not values:
        return list(column)
    if mark := _number_style(values):

        def convert(value: str) -> object:
            plain = re.sub(r"[$€\s]", "", value).replace("," if mark == "." else ".", "").replace(",", ".")
            return float(plain) if "." in plain else int(plain)

    elif style := next((s for s in DATES if all(_as_date(value, s) for value in values)), None):

        def convert(value: str) -> object:
            return _as_date(value, style)

    else:
        return list(column)
    return [convert(value) if value is not None and value.lower() not in MISSING else value for value in column]


def _as_date(value: str, style: str) -> date | None:
    try:
        return datetime.strptime(value, style).date()
    except ValueError:
        return None


def read_csv(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    text, warnings = decode(file.read_bytes(), name)
    csv.field_size_limit(MAX_LABELS)
    try:
        lines = list(csv.reader(io.StringIO(text), delimiter=_delimiter(text)))
    except csv.Error as error:
        raise UnreadableDocument(f"{name} is not a CSV file") from error
    width = max(map(len, lines), default=0)
    if width > MAX_COLUMNS:
        raise UnreadableDocument(f"{name} has over {MAX_COLUMNS} columns")
    if width * len(lines) > MAX_CELLS:
        raise UnreadableDocument(f"{name} has more than {MAX_CELLS} cells")
    rows: list[Row] = [[_clean(cell) for cell in line] + [None] * (width - len(line)) for line in lines]
    # The first row with every column is the header. What is above is a title, not data.
    header = next((n for n, row in enumerate(rows) if _filled(row) >= max(2, math.ceil(width / 2))), 0)
    for index in range(width):
        for row, value in zip(rows[header + 1 :], _typed([row[index] for row in rows[header + 1 :]]), strict=True):
            row[index] = value
    sections, problems = _sheet(rows, Path(name).stem, set())
    if not sections:
        raise UnreadableDocument(f"{name} is empty")
    return Content(sections, warnings + problems)
