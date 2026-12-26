"""Choose the reader of each kind of file."""

from pathlib import Path

from docuparse.parsers.common import Content, UnreadableDocument
from docuparse.parsers.excel import read_excel
from docuparse.parsers.pdf import read_pdf

READERS = {".pdf": read_pdf, ".xlsx": read_excel, ".xlsm": read_excel}


def read_file(file: Path) -> Content:
    reader = READERS.get(file.suffix.lower())
    if reader is None:
        raise UnreadableDocument(f"{file.name}: only {', '.join(READERS)} files are supported for now")
    return reader(file)
