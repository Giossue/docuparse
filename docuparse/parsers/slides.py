"""Read PowerPoint files: one section per slide, with its title, tables and notes."""

import posixpath
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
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


def _slide(archive: zipfile.ZipFile, part: str, number: int) -> tuple[SectionInput | None, bool]:
    """The section of a slide, if it has any text, and whether the slide is hidden."""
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
    hidden = root.get("show") in ("0", "false")
    if not title and not body:
        return None, hidden
    label = re.sub(r"\s*>\s*", " ", title)
    path = f"Diapositiva {number}. {label}" if label else f"Diapositiva {number}"
    return SectionInput(path, "\n".join(body) or title, (number, number)), hidden


def read_slides(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    check_archive(file, name, "a PowerPoint file")
    sections, empty, hidden = [], [], []
    try:
        with zipfile.ZipFile(file) as archive:
            main = "ppt/presentation.xml"
            order = fromstring(archive.read(main)).iterfind(f"{P}sldIdLst/{P}sldId")
            parts = _related(archive, main)
            for number, item in enumerate(order, 1):
                section, is_hidden = _slide(archive, parts[item.get(f"{R}id", "")][1], number)
                if section:
                    sections.append(section)
                (hidden if is_hidden else []).append(number)
                if section is None:
                    empty.append(number)
    except (ParseError, DefusedXmlException, zipfile.BadZipFile, KeyError, RecursionError) as error:
        raise UnreadableDocument(f"{name} is damaged or is not a PowerPoint file") from error
    if not sections:
        raise UnreadableDocument(f"{name} has no text: its slides are only images")
    warnings = []
    if empty:
        warnings.append(f"slides without text, perhaps images, were left out: {', '.join(map(str, empty))}")
    if hidden:
        warnings.append(f"hidden slides were added: {', '.join(map(str, hidden))}")
    return Content(sections, warnings)
