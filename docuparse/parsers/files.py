"""Read any supported file, isolated from everything else."""

import json
import math
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from docuparse.content import Column, SectionInput, TableInput
from docuparse.parsers.common import Content, UnreadableDocument, check_size, printable
from docuparse.parsers.sandbox import run_isolated
from docuparse.parsers.worker import READERS
from docuparse.settings import settings

MAX_MESSAGE = 300
OLD_FORMATS = {".doc": ".docx", ".xls": ".xlsx", ".ppt": ".pptx"}


def _text(value: object) -> str:
    if not isinstance(value, str) or "\0" in value:
        raise ValueError("not a text")
    value.encode()  # Fails on broken characters the database would reject
    return value


def _message(value: object) -> str:
    return printable(_text(value))[:MAX_MESSAGE]


def _check_cell(cell: object, kind: str) -> None:
    if cell is None:
        return
    if isinstance(cell, bool) or not isinstance(cell, int | float if kind == "number" else str):
        raise ValueError("a value does not match its column")
    if isinstance(cell, float) and not math.isfinite(cell):
        raise ValueError("a number is not finite")
    if isinstance(cell, str):
        _text(cell)
    if kind == "date":
        datetime.fromisoformat(cell)


def _table(value: list) -> TableInput:
    columns, rows, notes = value
    checked = [Column(_text(name), kind) for name, kind in columns]
    names = {" ".join(column.name.split()).casefold() for column in checked}
    if not checked or len(names) < len(checked):
        raise ValueError("columns are missing or repeated")
    if any(column.kind not in ("number", "date", "text") for column in checked) or not isinstance(rows, list):
        raise ValueError("wrong columns or rows")
    for row in rows:
        if not isinstance(row, list):
            raise ValueError("wrong row")
        for cell, column in zip(row, checked, strict=True):
            _check_cell(cell, column.kind)
    return TableInput(checked, rows, _text(notes))


def _section(value: list) -> SectionInput:
    path, body, pages, table, labels = value
    if pages is not None:
        first, last = pages
        if type(first) is not int or type(last) is not int or not 1 <= first <= last < 2**31:
            raise ValueError("wrong pages")
        pages = (first, last)
    return SectionInput(_text(path), _text(body), pages, _table(table) if table is not None else None, _text(labels))


def read_file(file: Path) -> Content:
    suffix, name = file.suffix.lower(), printable(file.name)
    if suffix in OLD_FORMATS:
        raise UnreadableDocument(f"{name}: open it and save it as {OLD_FORMATS[suffix]} first")
    if suffix not in READERS:
        raise UnreadableDocument(f"{name}: only {', '.join(READERS)} files are supported for now")
    if file.is_symlink():
        raise UnreadableDocument(f"{name} is a link to another file; add the original")
    check_size(file, name)
    isolate = settings().get("DOCUPARSE_SANDBOX", "on").lower() != "off"
    command = [sys.executable, "-m", "docuparse.parsers.worker", suffix, name]
    try:
        done = run_isolated(command, file, isolate)
    except subprocess.TimeoutExpired as error:
        raise UnreadableDocument(f"{name} takes too long to read") from error
    if done.returncode != 0:
        raise UnreadableDocument(f"{name} could not be read (exit code {done.returncode})")
    try:
        answer = json.loads(done.stdout)
        if "error" in answer:
            raise UnreadableDocument(_message(answer["error"]))
        sections = [_section(section) for section in answer["sections"]]
        warnings = [_message(warning) for warning in answer["warnings"]]
    except UnreadableDocument:
        raise
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise UnreadableDocument(f"{name} gave an unexpected result") from error
    if not sections:
        raise UnreadableDocument(f"{name} is empty")
    return Content(sections, warnings)
