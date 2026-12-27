"""Read PDF files that contain text. No OCR and no layout models."""

import ctypes
import re
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from docuparse.parsers.common import Content, UnreadableDocument, check_size
from docuparse.parsers.layout import Box, reading_order
from docuparse.parsers.structure import Line, split_sections

MAX_PAGES = 2_000
MIN_CHARACTERS_PER_PAGE = 20
BOLD = 600
VOWELS = frozenset("aeiouyáéíóúüàèìòùâêîôûäëïöãõ")
MIN_VOWELS = 0.25  # Close to half of the letters in Spanish, and under a fifth in text scrambled by its fonts
MIN_LETTERS = 200  # With fewer, a page of codes or acronyms could look scrambled
BULLETS = {0xF0B7: "•", 0xF0A7: "▪", 0xF0D8: "‣", 0xF0FC: "✓"}  # Symbol fonts keep them in a private area


def _clean(text: str) -> str:
    # PDFium returns UTF-16 units, so symbols such as "𝑃" arrive as two halves.
    text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    text = text.replace("\xa0", " ").replace("\x02", "\xad").replace("\ufffe", "\xad")
    text = re.sub(r"(?<=\.)\xad", "-", text)  # Some files use it as the dash in "Title.-"
    text = re.sub(r"\xad(?=.)", "", text)  # Invisible inside a line, meaningful only at its end
    text = "".join(c for c in text.translate(BULLETS) if c >= " " and not "\ue000" <= c <= "\uf8ff")
    return re.sub(r"[^\S\n]+", " ", text).strip()


def _is_scrambled(text: str) -> bool:
    """Whether the letters are not the ones that can be seen: some fonts give each one another code."""
    letters = [c for c in text.lower() if c.isalpha() and c < "\u0250"]
    return len(letters) >= MIN_LETTERS and sum(c in VOWELS for c in letters) < MIN_VOWELS * len(letters)


def _page_lines(page: pdfium.PdfPage, number: int) -> list[Line]:
    text_page = page.get_textpage()
    lines: list[Line] = []
    boxes: list[Box] = []
    characters: list[str] = []
    sizes: Counter[float] = Counter()
    heavy: list[bool] = []
    edges: list[tuple[float, float, float, float]] = []

    def finish() -> None:
        if edges:  # Lines of spaces have no size and no place on the page
            lines.append(Line(number, _clean("".join(characters)), sizes.most_common(1)[0][0], all(heavy)))
            left, _, right, top = zip(*edges, strict=True)
            boxes.append(Box(min(left), max(top), max(right)))
        characters.clear()
        sizes.clear()
        heavy.clear()
        edges.clear()

    for index in range(text_page.count_chars()):
        character = chr(raw.FPDFText_GetUnicode(text_page, index))
        if character in "\r\n":
            finish()
            continue
        characters.append(character)
        if not character.isspace():
            sizes[round(raw.FPDFText_GetFontSize(text_page, index), 1)] += 1
            heavy.append(raw.FPDFText_GetFontWeight(text_page, index) >= BOLD)
            edges.append(text_page.get_charbox(index))
    finish()
    return [lines[index] for index in reading_order(boxes)]


def read_pdf(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    try:
        document = pdfium.PdfDocument(file)
    except pdfium.PdfiumError as error:
        locked = raw.FPDF_GetLastError() == raw.FPDF_ERR_PASSWORD or "password" in str(error).lower()
        reason = "is protected with a password" if locked else "is damaged or is not a PDF"
        raise UnreadableDocument(f"{name} {reason}") from error
    try:
        if len(document) > MAX_PAGES:
            raise UnreadableDocument(f"{name} has more than {MAX_PAGES} pages")
        lines = [line for number, page in enumerate(document, 1) for line in _page_lines(page, number)]
        written = Counter()
        for line in lines:
            written[line.page] += len(line.text)
        if written.total() < MIN_CHARACTERS_PER_PAGE * max(len(document), 1):
            raise UnreadableDocument(f"{name} has almost no text: it is probably scanned and needs OCR")
        texts: dict[int, str] = {}
        for line in lines:
            texts[line.page] = f"{texts.get(line.page, '')} {line.text}"
        scrambled = {page for page, text in texts.items() if _is_scrambled(text)}
        if len(scrambled) > len(texts) / 2:
            raise UnreadableDocument(f"{name} hides its letters behind its fonts: it needs OCR")
        sections = split_sections([line for line in lines if line.page not in scrambled])
        if not sections:
            raise UnreadableDocument(f"{name} has no text besides headers and footers")
        warnings = []
        if empty := [str(n) for n in range(1, len(document) + 1) if not written[n]]:
            warnings.append(f"no text on pages {', '.join(empty)}, blank or scanned")
        if scrambled:
            warnings.append(f"pages {', '.join(map(str, sorted(scrambled)))} left out: their fonts hide the letters")
        return Content(sections, warnings)
    except pdfium.PdfiumError as error:
        raise UnreadableDocument(f"{name} is damaged") from error
    finally:
        document.close()
