"""Read Word files: headings by style, by clauses and articles, or by how they look."""

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from docuparse.parsers.common import Content, UnreadableDocument, check_archive, check_size
from docuparse.parsers.structure import Heading, Line, build_sections, legal_headings, split_parts

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
REMOVED = {f"{W}del", f"{W}moveFrom", FALLBACK}
MAX_HEADING = 150
TEXT_PER_IMAGE = 1_000
TYPED_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)\.?\s+\D")
ANNEX = re.compile(r"anexos?\b", re.I)
ROMAN = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
         (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))  # fmt: skip


class _Paragraph(NamedTuple):
    text: str
    outline: int | None  # Level given by its style, from 0
    bold: bool
    depth: int | None  # Level of its automatic number, from 0


def _get(element: Element | None, path: str) -> str | None:
    found = element.find("/".join(W + step for step in path.split("/"))) if element is not None else None
    return found.get(f"{W}val") if found is not None else None


def _is_on(properties: Element | None, name: str) -> bool | None:
    found = properties.find(W + name) if properties is not None else None
    return None if found is None else found.get(f"{W}val", "1") not in ("0", "false", "off")


def _number(value: str | None) -> int | None:
    return int(value) if value is not None and re.fullmatch(r"-?\d{1,9}", value) else None


def _format(number: int, kind: str) -> str:
    if kind in ("upperRoman", "lowerRoman") and 0 < number < 4000:
        text = ""
        for value, letters in ROMAN:
            text += letters * (number // value)
            number %= value
        return text if kind == "upperRoman" else text.lower()
    if kind in ("upperLetter", "lowerLetter") and number > 0:
        letter = chr(ord("A") + (number - 1) % 26) * ((number - 1) // 26 + 1)
        return letter if kind == "upperLetter" else letter.lower()
    return f"{number:02}" if kind == "decimalZero" else str(number)


class _Styles:
    def __init__(self, root: Element | None):
        self.styles = {s.get(f"{W}styleId"): s for s in root.iter(f"{W}style")} if root is not None else {}

    def chain(self, style: str | None) -> Iterator[Element]:
        seen: set[str] = set()
        while style in self.styles and style not in seen:
            seen.add(style)
            yield self.styles[style]
            style = _get(self.styles[style], "basedOn")

    def first(self, style: str | None, path: str) -> str | None:
        return next((v for s in self.chain(style) if (v := _get(s, path)) is not None), None)

    def is_bold(self, style: str | None) -> bool:
        states = (_is_on(s.find(f"{W}rPr"), "b") for s in self.chain(style))
        return next((state for state in states if state is not None), False)

    def is_index(self, style: str | None) -> bool:
        names = (_get(s, "name") or "" for s in self.chain(style))
        return any(re.match(r"(?:toc|tdc) \d", name, re.I) for name in names)


class _Numbering:
    """Word stores "4.2" as a list and a level; the text of the number has to be worked out."""

    def __init__(self, root: Element | None):
        self.levels: dict[str, dict[int, Element]] = {}
        self.lists: dict[str, Element] = {}
        self.counters: dict[str, dict[int, int]] = {}
        self.started: set[str] = set()
        if root is not None:
            for abstract in root.findall(f"{W}abstractNum"):
                levels = {_number(lv.get(f"{W}ilvl")) or 0: lv for lv in abstract.findall(f"{W}lvl")}
                self.levels[abstract.get(f"{W}abstractNumId", "")] = levels
            self.lists = {item.get(f"{W}numId", ""): item for item in root.findall(f"{W}num")}

    def next(self, list_id: str, depth: int) -> str:
        item = self.lists.get(list_id)
        abstract = _get(item, "abstractNumId") or ""
        levels = self.levels.get(abstract, {})
        if item is None or depth not in levels:
            return ""
        counters = self.counters.setdefault(abstract, {})
        if list_id not in self.started:
            self.started.add(list_id)
            for override in item.findall(f"{W}lvlOverride"):
                start = _number(_get(override, "startOverride"))
                if start is not None:
                    counters[_number(override.get(f"{W}ilvl")) or 0] = start - 1

        def begin(level: int) -> int:
            start = _number(_get(levels.get(level), "start"))
            return 1 if start is None else start

        for above in range(depth):  # Showing "2.3" uses up the 2, even if nothing was numbered 2 before
            counters.setdefault(above, begin(above))
        counters[depth] = counters.get(depth, begin(depth) - 1) + 1
        for deeper in [level for level in counters if level > depth]:
            del counters[deeper]
        if _get(levels[depth], "numFmt") in ("bullet", "none"):
            return "-" if _get(levels[depth], "numFmt") == "bullet" else ""

        def fill(match: re.Match[str]) -> str:
            level = int(match[1]) - 1
            return _format(counters.get(level, begin(level)), _get(levels.get(level), "numFmt") or "decimal")

        return re.sub(r"%([1-9])", fill, _get(levels[depth], "lvlText") or "").strip()


class _Reader:
    def __init__(self, archive: zipfile.ZipFile):
        def part(name: str) -> Element | None:
            path = f"word/{name}.xml"
            return fromstring(archive.read(path)) if path in archive.namelist() else None

        document = part("document")
        self.body = document.find(f"{W}body") if document is not None else None
        self.styles, self.numbering = _Styles(part("styles")), _Numbering(part("numbering"))
        self.notes: dict[tuple[str, str], Element] = {}
        for kind in ("footnote", "endnote"):
            root = part(f"{kind}s")
            for note in root.findall(W + kind) if root is not None else ():
                self.notes[kind, note.get(f"{W}id", "")] = note
        changes = (f"{W}{name}" for name in ("ins", "del", "moveFrom", "moveTo"))
        self.has_changes = document is not None and any(next(document.iter(tag), None) is not None for tag in changes)
        # Drawings are a:blip and older pictures v:imagedata.
        pictures = (e for e in document.iter() if e.tag.endswith(("}blip", "}imagedata"))) if document is not None else ()
        self.images = sum(1 for _ in pictures)
        self.has_comments = document is not None and next(document.iter(f"{W}commentReference"), None) is not None

    def pieces(self, element: Element, bold: bool = False) -> Iterator[tuple[str, bool]]:
        """Visible text with its weight, leaving out what the author deleted."""
        for child in element:
            tag = child.tag
            if tag in REMOVED:
                continue
            if tag == f"{W}t":
                yield child.text or "", bold
            elif tag in (f"{W}tab", f"{W}br", f"{W}cr"):
                yield " ", bold
            elif tag == f"{W}noBreakHyphen":
                yield "-", bold
            elif tag in (f"{W}footnoteReference", f"{W}endnoteReference"):
                note = self.notes.get((tag.removeprefix(W).removesuffix("Reference"), child.get(f"{W}id", "")))
                text = " ".join("".join(text for text, _ in self.pieces(note)).split()) if note is not None else ""
                if text:
                    yield f" [Nota: {text}]", bold
            elif tag == f"{W}r":
                properties = child.find(f"{W}rPr")
                state = _is_on(properties, "b")
                if state is None:
                    style = _get(properties, "rStyle")
                    state = self.styles.is_bold(style) or bold
                yield from self.pieces(child, state)
            elif tag == f"{W}p":  # Inside a text box
                yield from self.pieces(child, bold)
                yield " ", bold
            else:
                yield from self.pieces(child, bold)

    def paragraph(self, element: Element) -> _Paragraph | None:
        properties = element.find(f"{W}pPr")
        style = _get(properties, "pStyle")
        if self.styles.is_index(style):
            return None
        pieces = list(self.pieces(element, self.styles.is_bold(style)))
        text = " ".join("".join(text for text, _ in pieces).split())
        list_id = _get(properties, "numPr/numId") or self.styles.first(style, "pPr/numPr/numId")
        depth = None
        if not text:
            return None
        if list_id and list_id != "0":
            level = _number(_get(properties, "numPr/ilvl") or self.styles.first(style, "pPr/numPr/ilvl"))
            number = self.numbering.next(list_id, level or 0)
            if number:
                text = f"{number} {text}"
                depth = None if number == "-" else level or 0
        outline = _number(_get(properties, "outlineLvl") or self.styles.first(style, "pPr/outlineLvl"))
        bold = all(weight for piece, weight in pieces if piece.strip())
        return _Paragraph(text, outline if outline is not None and 0 <= outline < 9 else None, bold, depth)

    def table(self, element: Element) -> Iterator[str]:
        for row in element.iter(f"{W}tr"):
            cells = []
            for cell in row.findall(f"{W}tc"):
                inner = (self.paragraph(p) for p in cell.iter(f"{W}p"))
                cells.append(" ".join(p.text for p in inner if p))
            if any(cells):
                yield " | ".join(cells)

    def blocks(self, element: Element | None) -> Iterator[_Paragraph]:
        for child in element if element is not None else ():
            if child.tag == f"{W}p":
                paragraph = self.paragraph(child)
                if paragraph:
                    yield paragraph
            elif child.tag == f"{W}tbl":
                for row in self.table(child):
                    yield _Paragraph(row, None, False, None)
            elif child.tag not in REMOVED:  # Content controls and similar wrappers
                yield from self.blocks(child)


def _visual_level(paragraph: _Paragraph) -> int | None:
    """Level of a paragraph that looks like a heading: short and entirely in bold."""
    text = paragraph.text
    if not paragraph.bold or len(text) > MAX_HEADING:
        return None
    if ANNEX.match(text):
        return 1
    if text.endswith((".", ";", ",")):
        return None
    if not any(character.isalpha() for character in text):
        return None
    if typed := TYPED_NUMBER.match(text):
        return typed[1].count(".") + 2
    if paragraph.depth is not None:
        return paragraph.depth + 2
    return 1 if text.isupper() else 2


def _headings(paragraphs: list[_Paragraph]) -> dict[int, Heading]:
    lines = [Line(0, paragraph.text) for paragraph in paragraphs]
    headings = legal_headings(lines)
    if headings:
        return headings
    styled = {n: Heading(p.outline + 1, p.text) for n, p in enumerate(paragraphs) if p.outline is not None}
    if len(styled) >= 2:
        return styled
    visual = {n: Heading(level, p.text) for n, p in enumerate(paragraphs) if (level := _visual_level(p))}
    # The first line is the title of the document: as a heading it would repeat in every path.
    if len(visual) > 1:
        visual.pop(0, None)
    return visual


def read_word(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    check_archive(file, name, "a Word file")
    try:
        with zipfile.ZipFile(file) as archive:
            reader = _Reader(archive)
            paragraphs = list(reader.blocks(reader.body))
    except (ParseError, DefusedXmlException, zipfile.BadZipFile, KeyError, RecursionError) as error:
        raise UnreadableDocument(f"{name} is damaged or is not a Word file") from error
    if not paragraphs:
        raise UnreadableDocument(f"{name} has no text")

    warnings = []
    if reader.has_changes:
        warnings.append("it has tracked changes: read as if all were accepted")
    if reader.has_comments:
        warnings.append("its comments were not added")
    if reader.images * TEXT_PER_IMAGE > sum(len(paragraph.text) for paragraph in paragraphs):
        warnings.append(f"it has {reader.images} images and little text: what they say was not read")
    headings = _headings(paragraphs)
    if headings:
        lines = [Line(0, paragraph.text) for paragraph in paragraphs]
        return Content(build_sections(lines, headings, "\n".join), warnings)

    return Content(split_parts([paragraph.text for paragraph in paragraphs]), warnings)
