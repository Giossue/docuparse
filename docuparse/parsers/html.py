"""Extract sections from locally saved HTML without loading any resources."""

import re
from html.parser import HTMLParser
from pathlib import Path

from docuparse.parsers.common import Content, UnreadableDocument, check_size
from docuparse.parsers.structure import Heading, Line, build_sections, legal_headings, split_parts
from docuparse.parsers.text import decode

HEADINGS = {f"h{level}": level for level in range(1, 7)}
BLOCKS = frozenset("address article aside blockquote caption dd div dl dt figcaption figure footer header li main ol "
                   "p pre section table ul".split())
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
SKIP = frozenset("head title script style template noscript nav menu".split())
CELLS = {"td", "th"}
HEAD_CONTENT = {"base", "link", "meta", "noscript", "script", "style", "template", "title"}
CLOSE_PARAGRAPH = BLOCKS | HEADINGS.keys() | {
    "details", "dialog", "fieldset", "form", "hr", "menu", "search", "summary",
}
ROWS = {"tr", "tbody", "thead", "tfoot"}
# HTML lets these omit their end tag: what may start after each one, what ends it from outside, and
# the containers that keep the search from leaving a nested list or table.
OPTIONAL_END = (
    ({"p"}, CLOSE_PARAGRAPH | CELLS | ROWS, BLOCKS | CELLS | ROWS | {"body", "form"}, {"button", "table", "template"}),
    ({"li"}, {"li"}, {"ol", "ul", "menu"}, {"ol", "ul", "menu", "template"}),
    ({"dt", "dd"}, {"dt", "dd"}, {"dl"}, {"dl", "template"}),
    (CELLS, CELLS | ROWS, ROWS | {"table"}, {"table", "template"}),
    ({"tr"}, ROWS, ROWS | {"table"}, {"table", "template"}),
    ({"tbody", "thead", "tfoot"}, {"tbody", "thead", "tfoot"}, {"table"}, {"table", "template"}),
)
# HTML treats these labels as Windows-1252, including the historic ASCII and Latin-1 aliases.
WINDOWS_1252_LABELS = frozenset(
    "ansi_x3.4-1968 ascii cp1252 cp819 csisolatin1 ibm819 iso-8859-1 iso-ir-100 "
    "iso8859-1 iso88591 iso_8859-1 iso_8859-1:1987 l1 latin1 us-ascii windows-1252 x-cp1252".split()
)
CHARSET = re.compile(r"""\bcharset\s*=\s*["']?([^\s;"']+)""", re.I)
HIDDEN_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?:;|$)", re.I)


class _Metadata(HTMLParser):
    charset: str | None = None

    def handle_starttag(self, tag, attrs):
        if tag != "meta" or self.charset:
            return
        meta = dict(attrs)
        self.charset = (meta.get("charset") or "").strip() or None
        if not self.charset and (meta.get("http-equiv") or "").lower() == "content-type":
            if match := CHARSET.search(meta.get("content") or ""):
                self.charset = match[1]


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines: list[Line] = []
        self.headings: dict[int, Heading] = {}
        self.hidden: list[str] = []
        self.fragments: list[str] = []
        self.cells: list[str] | None = None
        self.in_cell = False
        self.nested_tables = 0
        self.heading = 0

    def _text(self) -> str:
        text = " ".join("".join(self.fragments).split())
        self.fragments.clear()
        return text

    def _line(self):
        if text := self._text():
            if self.heading:
                self.headings[len(self.lines)] = Heading(self.heading, text)
            self.lines.append(Line(0, text))
        self.heading = 0

    def _boundary(self):
        if self.cells is None:
            self._line()
        else:
            self.fragments.append(" ")

    def _end_cell(self):
        if self.cells is not None and self.in_cell:
            self.cells.append(self._text())
            self.in_cell = False

    def _end_row(self):
        self._end_cell()
        if self.cells is not None and any(self.cells):
            self.lines.append(Line(0, " | ".join(self.cells)))
        if self.cells is not None:
            self.fragments.clear()
        self.cells = None

    def _end_hidden(self, tags: set[str], stops: set[str] | frozenset[str] = frozenset()) -> bool:
        for index in range(len(self.hidden) - 1, -1, -1):
            current = self.hidden[index]
            if current in tags:
                del self.hidden[index:]
                return True
            if current in stops:
                break
        return False

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            for elements, followers, _, stops in OPTIONAL_END:
                if tag in followers:
                    self._end_hidden(elements, stops)
        if self.hidden == ["head"] and tag not in HEAD_CONTENT and tag != "html":
            self.hidden.pop()
        attr = dict(attrs)
        hide = (tag in SKIP or "hidden" in attr or (attr.get("aria-hidden") or "").lower() == "true"
                or (attr.get("role") or "").lower() == "navigation" or HIDDEN_STYLE.search(attr.get("style") or ""))
        if self.hidden or hide:
            if tag not in VOID:
                self.hidden.append(tag)
            return
        # Keep the nested table's text inside the active outer cell.
        if tag == "table" and self.in_cell:
            self.nested_tables += 1
            self._boundary()
            return
        if self.nested_tables:
            if tag in BLOCKS or tag in CELLS or tag in HEADINGS or tag in {"br", "hr", "tr"}:
                self._boundary()
            return
        if tag == "tr":
            self._end_row()
            self._line()
            self.cells = []
        elif tag in CELLS and self.cells is not None:
            self._end_cell()
            self.fragments.clear()
            self.in_cell = True
        elif tag in HEADINGS and self.cells is None:
            self._line()
            self.heading = HEADINGS[tag]
        elif tag in BLOCKS or tag in {"br", "hr"}:
            self._boundary()

    def handle_endtag(self, tag):
        if self.hidden:
            if self._end_hidden({tag}):
                return
            # The end of a container that was already open also ends what is hidden inside it.
            first = self.hidden[0]
            if not any(first in elements and tag in parents for elements, _, parents, _ in OPTIONAL_END):
                return
            self.hidden.clear()
        if self.nested_tables:
            if tag == "table":
                self.nested_tables -= 1
            if tag in BLOCKS or tag in CELLS or tag in HEADINGS or tag == "tr":
                self._boundary()
            return
        if tag in CELLS:
            self._end_cell()
        elif tag in {"tr", "table"}:
            self._end_row()
        elif tag in BLOCKS or tag in HEADINGS:
            self._boundary()

    def handle_data(self, data):
        if self.hidden == ["head"] and data.strip():  # Text cannot be in the head: the body has begun
            self.hidden.pop()
        if not self.hidden and (self.cells is None or self.in_cell):
            self.fragments.append(data)

    def finish(self):
        self.close()
        self._end_row()
        self._line()


def _decode_html(raw: bytes, name: str) -> tuple[str, list[str]]:
    if raw.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff", b"PK\x03\x04")):
        return decode(raw, name)
    metadata = _Metadata()
    metadata.feed(raw[:1024].decode("latin-1"))
    if not metadata.charset:
        return decode(raw, name)
    charset = metadata.charset
    encoding = "cp1252" if charset.lower() in WINDOWS_1252_LABELS else charset
    try:
        text = raw.decode(encoding)
    except (LookupError, UnicodeError) as error:
        raise UnreadableDocument(f"{name} could not be decoded as {metadata.charset}") from error
    if "\0" in text:
        raise UnreadableDocument(f"{name} is not a text file")
    return text, []


def read_html(file: Path, name: str = "") -> Content:
    name = name or file.name
    check_size(file, name)
    text, warnings = _decode_html(file.read_bytes(), name)
    page = _Page()
    page.feed(text)
    page.finish()
    if not page.lines:
        raise UnreadableDocument(f"{name} is empty")
    headings = page.headings | legal_headings(page.lines)
    if headings:
        return Content(build_sections(page.lines, headings, "\n".join), warnings)
    return Content(split_parts([line.text for line in page.lines]), warnings)
