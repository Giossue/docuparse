"""Read PowerPoint files: one section per slide, with its title, tables and notes."""

import posixpath
import re
import zipfile
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from docuparse.content import SectionInput
from docuparse.parsers.common import Content, UnreadableDocument, check_archive, check_size

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
MAX_TITLE = 150
MAX_GUESSED = 100
REPEATED = 3  # Slides with the same text: a name or a slogan, not a title
DECORATION = {"ftr", "dt", "sldNum", "hdr"}


def _related(archive: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """Parts that `part` uses, by id: their kind and their path."""
    folder, file = posixpath.split(part)
    path = f"{folder}/_rels/{file}.rels"
    if path not in archive.namelist():
        return {}
    return {
        item.get("Id", ""): (
            item.get("Type", "").rsplit("/", 1)[-1],
            posixpath.normpath(posixpath.join("/", folder, item.get("Target", ""))).lstrip("/"),
        )
        for item in fromstring(archive.read(path))
        if item.get("TargetMode") != "External"
    }


def _paragraph(element: Element) -> str:
    pieces = [
        piece.text or "" if piece.tag == f"{A}t" else " " for piece in element.iter() if piece.tag in (f"{A}t", f"{A}br")
    ]
    return " ".join("".join(pieces).split())


def _texts(element: Element) -> Iterator[str]:
    """Paragraphs in the order of the file, and tables row by row."""
    for child in element:
        if child.tag == f"{A}p":
            if text := _paragraph(child):
                yield text
        elif child.tag == f"{A}tr":
            cells = [" ".join(_texts(cell)) for cell in child.findall(f"{A}tc")]
            if any(cells):
                yield " | ".join(cells)
        elif child.tag != FALLBACK:
            yield from _texts(child)


def _shapes(tree: Element) -> Iterator[tuple[str | None, Element]]:
    """Every shape with its role, such as "title", also inside groups."""
    for child in tree:
        if child.tag in (f"{P}sp", f"{P}graphicFrame"):
            holder = child.find(f"./*/{P}nvPr/{P}ph")
            yield holder.get("type", "body") if holder is not None else None, child
        elif child.tag != FALLBACK:
            yield from _shapes(child)


class _Slide(NamedTuple):
    number: int
    title: str
    body: list[str]
    hidden: bool


def _read(archive: zipfile.ZipFile, part: str, number: int) -> _Slide:
    root = fromstring(archive.read(part))
    title, body = "", []
    for role, shape in _shapes(root):
        if role in DECORATION:
            continue
        texts = list(_texts(shape))
        if role in ("title", "ctrTitle") and texts and not title:
            title = " ".join(texts)
        else:
            body += texts
    notes = []
    for kind, path in _related(archive, part).values():
        if path not in archive.namelist():
            continue
        if kind == "diagramData":  # The text of SmartArt is in a file of its own
            body += _texts(fromstring(archive.read(path)))
        elif kind == "notesSlide":
            shapes = _shapes(fromstring(archive.read(path)))
            notes = [text for role, shape in shapes if role == "body" for text in _texts(shape)]
    if notes:
        body.append(f"Notas del orador: {' '.join(notes)}")
    if len(title) > MAX_TITLE:
        title, body = "", [title, *body]
    return _Slide(number, title, body, root.get("show") in ("0", "false"))


def _is_title(text: str) -> bool:
    return len(text) <= MAX_GUESSED and "://" not in text and not text.endswith((".", ",", ";")) and sum(map(str.isalpha, text)) > 3


def _sections(slides: list[_Slide]) -> Iterator[SectionInput]:
    # Many authors write the title in a plain box: the first short text that is not on every slide will do.
    seen = Counter(text for slide in slides for text in set(slide.body))
    for number, title, body, _ in slides:
        if title or body:
            label = re.sub(r"\s*>\s*", " ", title or next((t for t in body if _is_title(t) and seen[t] < REPEATED), ""))
            path = f"Diapositiva {number}. {label}" if label else f"Diapositiva {number}"
            yield SectionInput(path, "\n".join(body) or title, (number, number))


def read_slides(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    check_archive(file, name, "a PowerPoint file")
    slides: list[_Slide] = []
    try:
        with zipfile.ZipFile(file) as archive:
            main = "ppt/presentation.xml"
            order = fromstring(archive.read(main)).iterfind(f"{P}sldIdLst/{P}sldId")
            parts = _related(archive, main)
            for number, item in enumerate(order, 1):
                slides.append(_read(archive, parts[item.get(f"{R}id", "")][1], number))
    except (ParseError, DefusedXmlException, zipfile.BadZipFile, KeyError, RecursionError) as error:
        raise UnreadableDocument(f"{name} is damaged or is not a PowerPoint file") from error
    sections = list(_sections(slides))
    if not sections:
        raise UnreadableDocument(f"{name} has no text: its slides are only images")
    warnings = []
    if empty := [str(slide.number) for slide in slides if not slide.title and not slide.body]:
        warnings.append(f"slides without text, perhaps images, were left out: {', '.join(empty)}")
    if hidden := [str(slide.number) for slide in slides if slide.hidden]:
        warnings.append(f"hidden slides were added: {', '.join(hidden)}")
    return Content(sections, warnings)
