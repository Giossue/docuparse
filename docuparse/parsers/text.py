"""Read plain text and Markdown."""

import re
from pathlib import Path

from docuparse.parsers.common import Content, UnreadableDocument, check_size
from docuparse.parsers.structure import Heading, Line, build_sections, legal_headings, split_parts

MARKDOWN = re.compile(r"(#{1,6})\s+(.+?)\s*#*")
UNDERLINE = re.compile(r"(=|-){3,}")
FENCE = re.compile(r"(`{3,}|~{3,})")


def decode(content: bytes, name: str) -> tuple[str, list[str]]:
    """The text, and a warning if its encoding had to be guessed."""
    if content.startswith(b"PK\x03\x04"):
        raise UnreadableDocument(f"{name} is not text but an Office or ZIP file with another name: rename it, perhaps to .xlsx")
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]  # Windows programs in Spanish still write the second
    for encoding in encodings:
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" in text:
            break
        guessed = encoding == "cp1252"
        return text, ["it is not UTF-8: read as Windows-1252, check its accents"] if guessed else []
    raise UnreadableDocument(f"{name} is not a text file")


def _markdown_headings(lines: list[str]) -> dict[int, Heading]:
    headings: dict[int, Heading] = {}
    fence = ""
    for number, line in enumerate(lines):
        if mark := FENCE.match(line):  # Inside a block of code, "#" starts a comment
            if not fence:
                fence = mark[1]
            elif line.startswith(fence):
                fence = ""
        elif fence:
            continue
        elif found := MARKDOWN.fullmatch(line):
            headings[number] = Heading(len(found[1]), found[2])
        elif number and (under := UNDERLINE.fullmatch(line)) and lines[number - 1] and number - 1 not in headings:
            if number == 1 or not lines[number - 2]:
                headings[number - 1] = Heading(1 if under[1] == "=" else 2, lines[number - 1])
                headings[number] = Heading(0, "")
    return headings


def read_text(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    text, warnings = decode(file.read_bytes(), name)
    lines = [line.strip() for line in text.splitlines()]
    headings = _markdown_headings(lines)
    # A single title at the top is the name of the document: it would repeat in every path.
    top = [number for number, heading in headings.items() if heading.level == 1]
    if len(top) == 1 and len([h for h in headings.values() if h.level]) > 1 and not any(lines[: top[0]]):
        lines[top[0]] = headings.pop(top[0]).title
    kept = [number for number, line in enumerate(lines) if line]
    if not kept:
        raise UnreadableDocument(f"{name} is empty")
    headings = {place: headings[number] for place, number in enumerate(kept) if number in headings}
    content = [Line(0, lines[number]) for number in kept]
    headings = headings or legal_headings(content)
    if any(heading.level for heading in headings.values()):
        return Content(build_sections(content, headings, "\n".join), warnings)
    return Content(split_parts([line.text for line in content]), warnings)
