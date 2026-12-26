"""Split lines of text into sections, by legal numbering or by font size."""

import itertools
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from docuparse.ingest import SectionInput


class Line(NamedTuple):
    page: int
    text: str
    size: float = 10.0


class _Heading(NamedTuple):
    level: int
    title: str
    keep: str = ""  # Text of the same line that belongs to the body


ARTICLE = re.compile(r"^(?:art[íi]culo|arts?|ar)\b\.?\s*(\d{1,4})\s*\.?\s*[-–—]+\s*", re.I)
ARTICLE_TITLE = re.compile(r"(.{3,200}?)\.\s*[-–—»]+\s")
DIVISION = re.compile(
    r"^(libro|parte|t[íi]tulo|cap[íi]tulo|secci[óo]n|par[áa]grafo)\s+"
    r"(?:[ivxlc]+|\d+|[úu]nic[oa]|(?:primer|segund|tercer|cuart|quint|sext|s[ée]ptim|octav|noven|d[ée]cim)[oa]?)"
    r"[\s.:–—-]*",
    re.I,
)
DIVISION_LEVELS = {"libro": 1, "parte": 1, "titulo": 2, "capitulo": 3, "seccion": 4, "paragrafo": 5}
PROVISIONS = re.compile(r"^DISPOSICI(?:ÓN|ON|ONES)(?: [A-ZÁÉÍÓÚÑ]+){1,4}[.:]?$")
PROVISION = re.compile(
    r"^((?:primer|segund|tercer|cuart|quint|sext|s[ée]ptim|octav|noven|(?:un|duo)?d[ée]cim|vig[ée]sim"
    r"|trig[ée]sim)[oa]?(?: [a-záéíóú]+)?|[úu]nica)\s*\.\s*[-–—]+\s",
    re.I,
)
ARTICLE_LEVEL = 6
MIN_ARTICLES = 5
MAX_ARTICLE_GAP = 20
MAX_HEADING_LENGTH = 150
INDEX_ENTRY = re.compile(r"(?:\.\s?){5,}\s*\d*\s*$")
UNTITLED = "Inicio"
INDEX_TITLE = re.compile(r"^(?:contenidos?|[íi]ndice|tabla de contenidos?|lista de)\b", re.I)
MAX_COVER_LINES = 5
NEVER_PARENT = 99


def _plain(word: str) -> str:
    return word.lower().translate(str.maketrans("áéíóú", "aeiou"))


def remove_noise(lines: Sequence[Line]) -> list[Line]:
    """Drop index entries and the headers and footers repeated on most pages."""
    pages: dict[int, list[Line]] = {}
    for line in lines:
        if line.text.strip():
            pages.setdefault(line.page, []).append(line)

    def shape(line: Line) -> str:
        return re.sub(r"\d+", "#", line.text.strip())

    seen = Counter(kind for page in pages.values() for kind in {shape(line) for line in page})
    repeated = {kind for kind, count in seen.items() if count >= max(3, len(pages) / 2)}
    kept = []
    for page in pages.values():
        for number, line in enumerate(page):
            at_edge = number < 3 or number >= len(page) - 3
            if at_edge and shape(line) in repeated:
                continue
            if not INDEX_ENTRY.search(line.text):
                kept.append(line._replace(text=line.text.strip()))
    return kept


def join_lines(lines: Iterable[str]) -> str:
    """Rebuild paragraphs from lines cut by the page width."""
    text = ""
    for line in lines:
        if text.endswith("\xad"):  # Word split between two lines
            text = text[:-1] + line
        elif not text:
            text = line
        else:
            text += ("\n" if re.search(r"[.:;»”\"]-?$", text) else " ") + line
    return text.rstrip("\xad")


def _legal_headings(lines: Sequence[Line]) -> dict[int, _Heading]:
    headings: dict[int, _Heading] = {}
    last_article = 0
    in_provisions = False
    for number, line in enumerate(lines):
        if division := DIVISION.match(line.text):
            rest = line.text[division.end() :]
            following = lines[number + 1].text if number + 1 < len(lines) else ""
            if not rest and following.isupper() and not DIVISION.match(following):
                rest = following
                headings[number + 1] = _Heading(0, "")  # Already part of this heading
            elif rest and not rest.isupper():
                continue  # A sentence that mentions a chapter
            label = line.text[: division.end()].strip(" .:–—-")
            title = f"{label}. {rest}" if rest else label
            headings[number] = _Heading(DIVISION_LEVELS[_plain(division[1])], title)
            in_provisions = False
        elif PROVISIONS.match(line.text):
            headings[number] = _Heading(1, line.text.rstrip(".:"))
            in_provisions = True
        elif in_provisions and (provision := PROVISION.match(line.text)):
            headings[number] = _Heading(ARTICLE_LEVEL, provision[1], line.text)
        elif not in_provisions and (article := ARTICLE.match(line.text)):
            # Quoted articles of other laws break the numbering.
            if not 0 < int(article[1]) - last_article <= MAX_ARTICLE_GAP:
                continue
            last_article = int(article[1])
            following = itertools.takewhile(
                lambda text: not ARTICLE.match(text) and not DIVISION.match(text),
                (line.text for line in lines[number + 1 : number + 4]),
            )
            start = join_lines([line.text, *following])
            named = ARTICLE_TITLE.match(start[article.end() :].replace("\n", " "))
            title = f"Art. {last_article}. {named[1]}" if named else f"Art. {last_article}"
            headings[number] = _Heading(ARTICLE_LEVEL, title, line.text)
    return headings


def _font_headings(lines: Sequence[Line]) -> dict[int, _Heading]:
    weight = Counter()
    for line in lines:
        weight[line.size] += len(line.text)
    body = weight.most_common(1)[0][0]

    def is_heading(line: Line) -> bool:
        letters = sum(character.isalpha() for character in line.text)
        return line.size >= body * 1.1 and letters >= 3 and len(line.text) <= MAX_HEADING_LENGTH

    # A cover only repeats the title; nesting everything under it would add noise to each path.
    first_page = [line for line in lines if line.page == lines[0].page]
    has_cover = len(first_page) < len(lines) and sum(not is_heading(line) for line in first_page) <= MAX_COVER_LINES
    sizes = sorted({line.size for line in lines if is_heading(line)}, reverse=True)
    headings: dict[int, _Heading] = {}
    previous = None
    for number, line in enumerate(lines):
        if not is_heading(line):
            previous = None
            continue
        if previous is not None and lines[previous][::2] == line[::2]:  # Same page and size
            joined = f"{headings[previous].title} {line.text}"
            if len(joined) <= MAX_HEADING_LENGTH:
                headings[previous] = headings[previous]._replace(title=joined)
                headings[number] = _Heading(0, "")
                continue
        if has_cover and line.page == lines[0].page:
            headings[number] = _Heading(0, "")
            continue
        is_index = INDEX_TITLE.match(line.text)
        headings[number] = _Heading(NEVER_PARENT if is_index else sizes.index(line.size) + 1, line.text)
        previous = number
    return headings


def split_sections(lines: Sequence[Line]) -> list[SectionInput]:
    lines = remove_noise(lines)
    if not lines:
        return []
    articles = {match[1] for line in lines if (match := ARTICLE.match(line.text))}
    headings = _legal_headings(lines) if len(articles) >= MIN_ARTICLES else _font_headings(lines)

    sections: list[SectionInput] = []
    if not any(heading.level for heading in headings.values()):
        for page in dict.fromkeys(line.page for line in lines):
            text = join_lines(line.text for line in lines if line.page == page)
            sections.append(SectionInput(f"Página {page}", text, (page, page)))
        return sections

    path: list[_Heading] = []
    body: list[Line] = []

    def flush() -> None:
        if body:
            name = " > ".join(heading.title for heading in path) or UNTITLED
            text = join_lines(line.text for line in body)
            sections.append(SectionInput(name, text, (body[0].page, body[-1].page)))
        body.clear()

    for number, line in enumerate(lines):
        heading = headings.get(number)
        if heading is None:
            body.append(line)
        elif heading.level:
            flush()
            path = [parent for parent in path if parent.level < heading.level] + [heading]
            if heading.keep:
                body.append(line)
    flush()
    return sections
