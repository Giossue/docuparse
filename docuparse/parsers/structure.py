"""Split lines of text into sections, by legal numbering or by font size."""

import itertools
import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from typing import NamedTuple

from docuparse.content import SectionInput


class Line(NamedTuple):
    page: int
    text: str
    size: float = 10.0
    bold: bool = False


class Heading(NamedTuple):
    level: int
    title: str
    keep: str = ""  # Text of the same line that belongs to the body
    root: bool = False  # Starts again at the top, whatever came before


ARTICLE = re.compile(r"^(?:art[íi]culo|arts?|ar)\b\.?\s*(\d{1,4})((?:\.\d{1,2})*)\s*\.?\s*[-–—]+\s*", re.I)
# Ecuadorian reforms add articles without a number: "Art. (...).- Del teletrabajo", "Art. ... (2).-".
UNNUMBERED = re.compile(r"^art[.íi]?[a-z]*\.?\s*\(?(?:\.{3}|…)\)?\s*(\(\d{1,2}\))?\s*\.?\s*[-–—]+\s*", re.I)
ARTICLE_TITLE = re.compile(r"([^(].{2,200}?)\.+\s*[-–—»]+(?=[\s(])")
DIVISION = re.compile(
    r"^(libro|parte|t[íi]tulo|cap[íi]tulo|secci[óo]n|par[áa]grafo)\s+"
    r"(?:[ivxlc]+|\d+|[úu]nic[oa]|(?:primer|segund|tercer|cuart|quint|sext|s[ée]ptim|octav|noven|d[ée]cim)[oa]?)"
    r"[\s.:–—-]*",
    re.I,
)
DIVISION_LEVELS = {"libro": 1, "parte": 1, "titulo": 2, "capitulo": 3, "seccion": 4, "paragrafo": 5}
PROVISIONS = re.compile(
    r"^(?:DISPOSICI(?:ÓN|ON|ONES)(?: [A-ZÁÉÍÓÚÑ]+){1,4}"
    r"|(?i:disposici(?:[óo]n|ones) (?:general|transitoria|reformatoria|derogatoria|final|[úu]nica)(?:e?s)?))[.:]?$"
)
CLOSING = re.compile(r"general|transitoria|reform|derogatoria|final|[úu]nica", re.I)
PROVISION = re.compile(
    r"^((?:primer|segund|tercer|cuart|quint|sext|s[ée]ptim|octav|noven|(?:un|duo)?d[ée]cim|vig[ée]sim"
    r"|trig[ée]sim)[oa]?(?: [a-záéíóú]+)?|[úu]nica)\s*\.\s*[-–—]+\s",
    re.I,
)
# "CLÁUSULA PRIMERA.- OBJETO: text", "Cláusula 4: text" or, in capitals, "PRIMERA.- OBJETO.- text".
ORDINAL = (
    r"(?:(?:d[ée]cim|vig[ée]sim|trig[ée]sim)[oa][\s-]*)?(?:primer|segund|tercer|cuart|quint|sext|s[ée]ptim"
    r"|octav|noven|(?:un|duo)?d[ée]cim|vig[ée]sim|trig[ée]sim)[oa]"
)
CAPITAL_ORDINAL = ORDINAL.upper().replace(r"\S", r"\s")
CLAUSE = re.compile(
    rf"^(?:(?i:cl[áa]usula\s+(?:{ORDINAL}|\d{{1,2}}[ªa]?))\b|{CAPITAL_ORDINAL}(?=\s*[.:]?\s*[-–—:]))[\s.:ª–—-]*"
)
CLAUSE_TITLE = re.compile(r"(.{3,120}?)\s*(?:[.:]\s*[-–—]+|[.:](?=\s|$)|$)")
MIN_CLAUSES = 3
ARTICLE_LEVEL = 6
MIN_ARTICLES = 5
SHORT_RULING = 25_000
MAX_ARTICLE_GAP = 20
MAX_HEADING_LENGTH = 150
TITLE = re.compile(r"[¿¡\"“(]?[A-ZÁÉÍÓÚÑ\d].*[^.,;:\s]")
UNFINISHED = re.compile(r"\s(?:de|del|la|las|el|los|en|un|una|al|con|por|que|y|a|o)$")
SENTENCE_END = re.compile(r"[.:;!?)»”\"]\s*(?:\[?\(?\d+(?:[-–,]\d+)*\)?\]?)?$")
INDEX_ENTRY = re.compile(r"(?:\.\s?){5,}\s*\d*\s*$")
UNTITLED = "Inicio"
INDEX_TITLE = re.compile(r"^(?:contenidos?|[íi]ndice|tabla de contenidos?|lista de)\b", re.I)
MAX_COVER_LINES = 5
NEVER_PARENT = 99
PART_LENGTH = 3_000
MAX_SECTION = 8_000  # A longer one is split, so search can tell which part answers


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
    needed = 2 if len(pages) == 2 else max(3, len(pages) / 2)
    repeated = {kind for kind, count in seen.items() if count >= needed}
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


def _looks_like_title(text: str) -> bool:
    return text[:1].isupper() and len(text) <= MAX_HEADING_LENGTH and not text.endswith((".", ",", ";", ":"))


def _article_title(lines: Sequence[Line], number: int, start: int, label: str) -> str:
    """The label with the name of the article, which may take several lines."""
    following = itertools.takewhile(
        lambda text: not (ARTICLE.match(text) or DIVISION.match(text) or UNNUMBERED.match(text)),
        (line.text for line in lines[number + 1 : number + 4]),
    )
    text = join_lines([lines[number].text, *following])[start:].replace("\n", " ")
    named = ARTICLE_TITLE.match(text)
    return f"{label}. {named[1]}" if named else label


def _article_headings(lines: Sequence[Line]) -> dict[int, Heading]:
    headings: dict[int, Heading] = {}
    last_article = 0
    in_provisions = False  # In the closing part, where articles quoted from other laws are not its own
    below_provisions = False
    may_restart = False  # A new title or annex can start again from article 1
    for number, line in enumerate(lines):
        if number in headings:  # The name of the division above
            continue
        if division := DIVISION.match(line.text):
            rest = line.text[division.end() :]
            following = lines[number + 1].text if number + 1 < len(lines) else ""
            after = lines[number + 2].text if number + 2 < len(lines) else ""
            named_below = following.isupper() or (
                _looks_like_title(following) and bool(ARTICLE.match(after) or DIVISION.match(after))
            )
            if not rest and named_below and not DIVISION.match(following) and not ARTICLE.match(following):
                rest = following
                headings[number + 1] = Heading(0, "")  # Already part of this heading
            elif rest and not _looks_like_title(rest):
                continue  # A sentence that mentions a chapter
            label = line.text[: division.end()].strip(" .:–—-")
            title = f"{label}. {rest}" if rest else label
            headings[number] = Heading(DIVISION_LEVELS[_plain(division[1])], title, root=below_provisions)
            in_provisions, below_provisions, may_restart = False, False, True
        elif PROVISIONS.match(line.text):
            headings[number] = Heading(1, line.text.rstrip(".:"), root=True)
            # Some laws open with "Disposiciones fundamentales" or "generales", followed by their articles.
            in_provisions = last_article > 0 and bool(CLOSING.search(line.text))
            below_provisions = True
        elif in_provisions and (provision := PROVISION.match(line.text)):
            headings[number] = Heading(ARTICLE_LEVEL, provision[1], line.text)
        elif not in_provisions and (article := ARTICLE.match(line.text)):
            if may_restart and int(article[1]) == 1:
                last_article = 0
            # Quoted articles of other laws break the numbering.
            main, added = int(article[1]), article[2]
            # One added later, such as 152.1, is not always printed after its own: it does not count.
            if not (-1 if added else 0) < main - last_article <= MAX_ARTICLE_GAP:
                continue
            if not added:
                last_article, may_restart = main, False
            label = f"Art. {main}{added}"
            headings[number] = Heading(ARTICLE_LEVEL, _article_title(lines, number, article.end(), label), line.text)
        elif not in_provisions and last_article and (article := UNNUMBERED.match(line.text)):
            label = f"Art. innumerado {article[1] or ''}".rstrip() + f", tras el {last_article}"
            headings[number] = Heading(ARTICLE_LEVEL, _article_title(lines, number, article.end(), label), line.text)
    return headings


def _clause_headings(lines: Sequence[Line]) -> dict[int, Heading]:
    headings = {}
    for number, line in enumerate(lines):
        if clause := CLAUSE.match(line.text):
            label = line.text[: clause.end()].strip(" .:ª–—-")
            named = CLAUSE_TITLE.match(line.text[clause.end() :])
            title = f"{label}. {named[1]}" if named and named[1][:1].isupper() else label
            headings[number] = Heading(ARTICLE_LEVEL, title, line.text)
    return headings


def _is_short_ruling(lines: Sequence[Line]) -> bool:
    """A decision with two to four articles, and not a longer text that quotes some."""
    numbers = [int(match[1]) for line in lines if (match := ARTICLE.match(line.text)) and not match[2]]
    in_order = len(numbers) > 1 and numbers == list(range(numbers[0], numbers[0] + len(numbers))) and numbers[0] <= 2
    return in_order and sum(len(line.text) for line in lines) <= SHORT_RULING


def legal_headings(lines: Sequence[Line]) -> dict[int, Heading]:
    """Articles of a law or clauses of a contract; empty if the text is neither."""
    articles = {match[1] for line in lines if (match := ARTICLE.match(line.text))}
    if len(articles) >= MIN_ARTICLES or _is_short_ruling(lines):
        return _article_headings(lines)
    clauses = _clause_headings(lines)
    return clauses if len(clauses) >= MIN_CLAUSES else {}


def _bold_headings(lines: Sequence[Line], body: float) -> set[int]:
    """Lines in bold, no smaller than the text, that read as a title and not as an emphasized sentence."""
    found: set[int] = set()
    for (_, size, bold), run in itertools.groupby(range(len(lines)), key=lambda n: lines[n][::2] + (lines[n].bold,)):
        numbers = list(run)
        text = " ".join(lines[number].text for number in numbers)
        before = lines[numbers[0] - 1] if numbers[0] else None
        # Bold words at the start of a line may be the rest of the sentence above.
        inside = before is not None and before.page == lines[numbers[0]].page and not before.bold
        if inside and before.size == size and not SENTENCE_END.search(before.text):
            continue
        is_title = TITLE.fullmatch(text) and not UNFINISHED.search(text)
        if bold and size >= body and len(text) <= MAX_HEADING_LENGTH and is_title:
            found.update(numbers)
    return found


def _font_headings(lines: Sequence[Line]) -> dict[int, Heading]:
    weight = Counter()
    for line in lines:
        weight[line.size] += len(line.text)
    body = weight.most_common(1)[0][0]
    # In a text mostly in bold, it means nothing.
    in_bold = _bold_headings(lines, body) if sum(len(line.text) for line in lines if line.bold) < weight.total() / 2 else set()
    bold_lines = {id(lines[number]) for number in in_bold}

    def is_heading(line: Line) -> bool:
        letters = sum(character.isalpha() for character in line.text)
        large = line.size >= body * 1.1 or id(line) in bold_lines
        return large and letters >= 3 and len(line.text) <= MAX_HEADING_LENGTH

    # A cover only repeats the title; nesting everything under it would add noise to each path.
    first_page = [line for line in lines if line.page == lines[0].page]
    has_cover = len(first_page) < len(lines) and sum(not is_heading(line) for line in first_page) <= MAX_COVER_LINES
    sizes = sorted({line.size for line in lines if is_heading(line)}, reverse=True)
    headings: dict[int, Heading] = {}
    previous = None
    for number, line in enumerate(lines):
        if not is_heading(line):
            previous = None
            continue
        if previous is not None and lines[previous][::2] == line[::2]:  # Same page and size
            joined = f"{headings[previous].title} {line.text}"
            if len(joined) <= MAX_HEADING_LENGTH:
                headings[previous] = headings[previous]._replace(title=joined)
                headings[number] = Heading(0, "")
                continue
        if has_cover and line.page == lines[0].page:
            headings[number] = Heading(0, "")
            continue
        is_index = INDEX_TITLE.match(line.text)
        headings[number] = Heading(NEVER_PARENT if is_index else sizes.index(line.size) + 1, line.text)
        previous = number
    return headings


def split_sections(lines: Sequence[Line]) -> list[SectionInput]:
    lines = remove_noise(lines)
    if not lines:
        return []
    headings = legal_headings(lines) or _font_headings(lines)
    if not any(heading.level for heading in headings.values()):
        pages = dict.fromkeys(line.page for line in lines)
        texts = {page: join_lines(line.text for line in lines if line.page == page) for page in pages}
        return [SectionInput(f"Página {page}", text, (page, page)) for page, text in texts.items()]
    return build_sections(lines, headings, join_lines)


def split_parts(paragraphs: Iterable[str]) -> list[SectionInput]:
    """Sections of similar length, for text without any visible structure."""
    parts: list[list[str]] = [[]]
    for paragraph in paragraphs:
        if parts[-1] and sum(map(len, parts[-1])) + len(paragraph) > PART_LENGTH:
            parts.append([])
        parts[-1].append(paragraph)
    return [SectionInput(f"Parte {n}", "\n".join(part)) for n, part in enumerate(parts, 1)]


def _split_long(body: list[Line]) -> list[list[Line]]:
    """The lines of a section, in parts if it is very long. Each part ends with a sentence if possible."""
    if sum(len(line.text) for line in body) <= MAX_SECTION:
        return [body]
    parts: list[list[Line]] = [[]]
    size = 0
    for line in body:
        ended = parts[-1] and parts[-1][-1].text.endswith((".", ":", ";", ")"))
        if (size > PART_LENGTH and ended) or size > MAX_SECTION * 3 / 4:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line.text)
    if len(parts) > 1 and size < PART_LENGTH / 3:  # A short end goes with the part before
        last = parts.pop()
        parts[-1] += last
    return parts


def build_sections(
    lines: Sequence[Line], headings: dict[int, Heading], join: Callable[[Iterable[str]], str]
) -> list[SectionInput]:
    """Sections with the path of headings above them. Page 0 means the file has no pages."""
    sections: list[SectionInput] = []
    path: list[Heading] = []
    body: list[Line] = []
    alone = False  # The last heading has neither text nor headings below yet

    def flush(following: Heading | None = None) -> None:
        name = " > ".join(heading.title for heading in path) or UNTITLED
        if body:
            parts = _split_long(body)
            for number, part in enumerate(parts, 1):
                pages = (part[0].page, part[-1].page) if part[0].page else None
                label = f"{name} (parte {number} de {len(parts)})" if len(parts) > 1 else name
                sections.append(SectionInput(label, join(line.text for line in part), pages))
        elif alone and (following is None or following.root or following.level <= path[-1].level):
            if not INDEX_TITLE.match(path[-1].title):  # Otherwise nobody could find it
                sections.append(SectionInput(name, path[-1].title))
        body.clear()

    for number, line in enumerate(lines):
        heading = headings.get(number)
        if heading is None:
            body.append(line)
            alone = False
        elif heading.level:
            flush(heading)
            parents = [] if heading.root else [parent for parent in path if parent.level < heading.level]
            path = [*parents, heading]
            alone = not heading.keep
            if heading.keep:
                body.append(line)
    flush()
    return sections
