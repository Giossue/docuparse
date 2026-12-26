"""Read any supported file, isolated from everything else."""

import json
import subprocess
import sys
from pathlib import Path

from docuparse.content import Column, SectionInput, TableInput
from docuparse.parsers.common import Content, UnreadableDocument, check_size
from docuparse.parsers.sandbox import run_isolated
from docuparse.parsers.worker import READERS
from docuparse.settings import settings

KINDS = {"number": int | float | None, "date": str | None, "text": str | None}
MAX_MESSAGE = 300
OLD_FORMATS = {".doc": ".docx", ".xls": ".xlsx"}


def _text(value: object) -> str:
    if not isinstance(value, str) or "\0" in value:
        raise ValueError("not a text")
    value.encode()  # Fails on broken characters the database would reject
    return value


def _message(value: object) -> str:
    """Safe to print: a file could hide control sequences for the terminal in its names."""
    return "".join(c if c.isprintable() else " " for c in _text(value))[:MAX_MESSAGE]


def _table(value: list) -> TableInput:
    columns, rows, notes = value
    checked = [Column(_text(name), kind) for name, kind in columns]
    if not checked:
        raise ValueError("no columns")
    kinds = [KINDS[column.kind] for column in checked]
    for row in rows:
        for cell, kind in zip(row, kinds, strict=True):
            if isinstance(cell, bool) or not isinstance(cell, kind):
                raise ValueError("a value does not match its column")
            if isinstance(cell, str):
                _text(cell)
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
    suffix = file.suffix.lower()
    if suffix in OLD_FORMATS:
        raise UnreadableDocument(f"{file.name}: open it and save it as {OLD_FORMATS[suffix]} first")
    if suffix not in READERS:
        raise UnreadableDocument(f"{file.name}: only {', '.join(READERS)} files are supported for now")
    check_size(file, file.name)
    isolate = settings().get("DOCUPARSE_SANDBOX", "on").lower() != "off"
    command = [sys.executable, "-m", "docuparse.parsers.worker", suffix, file.name]
    try:
        done = run_isolated(command, file, isolate)
    except subprocess.TimeoutExpired as error:
        raise UnreadableDocument(f"{file.name} takes too long to read") from error
    if done.returncode != 0:
        raise UnreadableDocument(f"{file.name} could not be read (exit code {done.returncode})")
    try:
        answer = json.loads(done.stdout)
        if "error" in answer:
            raise UnreadableDocument(_message(answer["error"]))
        sections = [_section(section) for section in answer["sections"]]
        warnings = [_message(warning) for warning in answer["warnings"]]
    except UnreadableDocument:
        raise
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise UnreadableDocument(f"{file.name} gave an unexpected result") from error
    if not sections:
        raise UnreadableDocument(f"{file.name} is empty")
    return Content(sections, warnings)
