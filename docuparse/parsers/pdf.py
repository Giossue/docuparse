"""Read PDF files that contain text. No OCR and no layout models."""

import ctypes
import re
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from docuparse.ingest import SectionInput
from docuparse.parsers.layout import Box, reading_order
from docuparse.parsers.structure import Line, split_sections

MAX_BYTES = 50_000_000
MAX_PAGES = 2_000
MIN_CHARACTERS_PER_PAGE = 20


class UnreadableDocument(ValueError):
    """The file cannot be stored; the message says why."""


def _clean(text: str) -> str:
    # PDFium returns UTF-16 units, so symbols such as "𝑃" arrive as two halves.
    text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    text = text.replace("\xa0", " ").replace("\x02", "\xad").replace("\ufffe", "\xad")
    text = re.sub(r"(?<=\.)\xad", "-", text)  # Some files use it as the dash in "Title.-"
    text = re.sub(r"\xad(?=.)", "", text)  # Invisible inside a line, meaningful only at its end
    return re.sub(r"[^\S\n]+", " ", "".join(c for c in text if c >= " ")).strip()


def _page_lines(page: pdfium.PdfPage, number: int) -> list[Line]:
    text_page = page.get_textpage()
    lines: list[Line] = []
    boxes: list[Box] = []
    characters: list[str] = []
    sizes: Counter[float] = Counter()
    edges: list[tuple[float, float, float, float]] = []

    def finish() -> None:
        if edges:  # Lines of spaces have no size and no place on the page
            lines.append(Line(number, _clean("".join(characters)), sizes.most_common(1)[0][0]))
            left, _, right, top = zip(*edges, strict=True)
            boxes.append(Box(min(left), max(top), max(right)))
        characters.clear()
        sizes.clear()
        edges.clear()

    for index in range(text_page.count_chars()):
        character = chr(raw.FPDFText_GetUnicode(text_page, index))
        if character in "\r\n":
            finish()
            continue
        characters.append(character)
        if not character.isspace():
            sizes[round(raw.FPDFText_GetFontSize(text_page, index), 1)] += 1
            edges.append(text_page.get_charbox(index))
    finish()
    return [lines[index] for index in reading_order(boxes)]


class PdfContent(NamedTuple):
    sections: list[SectionInput]
    pages_without_text: list[int]  # Blank or scanned


def read_pdf(file: Path) -> PdfContent:
    if file.stat().st_size > MAX_BYTES:
        raise UnreadableDocument(f"{file.name} is larger than {MAX_BYTES // 1_000_000} MB")
    try:
        document = pdfium.PdfDocument(file)
    except pdfium.PdfiumError as error:
        locked = raw.FPDF_GetLastError() == raw.FPDF_ERR_PASSWORD or "password" in str(error).lower()
        reason = "is protected with a password" if locked else "is damaged or is not a PDF"
        raise UnreadableDocument(f"{file.name} {reason}") from error
    try:
        if len(document) > MAX_PAGES:
            raise UnreadableDocument(f"{file.name} has more than {MAX_PAGES} pages")
        lines = [line for number, page in enumerate(document, 1) for line in _page_lines(page, number)]
        written = Counter()
        for line in lines:
            written[line.page] += len(line.text)
        if written.total() < MIN_CHARACTERS_PER_PAGE * max(len(document), 1):
            raise UnreadableDocument(f"{file.name} has almost no text: it is probably scanned and needs OCR")
        sections = split_sections(lines)
        if not sections:
            raise UnreadableDocument(f"{file.name} has no text besides headers and footers")
        return PdfContent(sections, [n for n in range(1, len(document) + 1) if not written[n]])
    except pdfium.PdfiumError as error:
        raise UnreadableDocument(f"{file.name} is damaged") from error
    finally:
        document.close()
