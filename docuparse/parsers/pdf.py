"""Read PDF files that contain text. No OCR and no layout models."""

import ctypes
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from docuparse.ingest import SectionInput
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


def _page_lines(page: pdfium.PdfPage, number: int) -> Iterator[Line]:
    text_page = page.get_textpage()
    characters: list[str] = []
    sizes: Counter[float] = Counter()
    for index in range(text_page.count_chars()):
        character = chr(raw.FPDFText_GetUnicode(text_page, index))
        if character in "\r\n":
            if characters:
                yield Line(number, _clean("".join(characters)), sizes.most_common(1)[0][0] if sizes else 0)
            characters, sizes = [], Counter()
            continue
        characters.append(character)
        if not character.isspace():
            sizes[round(raw.FPDFText_GetFontSize(text_page, index), 1)] += 1
    if characters:
        yield Line(number, _clean("".join(characters)), sizes.most_common(1)[0][0] if sizes else 0)


def read_pdf(file: Path) -> list[SectionInput]:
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
        if sum(len(line.text) for line in lines) < MIN_CHARACTERS_PER_PAGE * len(document):
            raise UnreadableDocument(f"{file.name} has almost no text: it is probably scanned and needs OCR")
        return split_sections(lines)
    finally:
        document.close()
