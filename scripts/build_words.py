"""Write the migrations with word families and synonyms, from open dictionaries.

    python -m scripts.build_words docuparse/migrations/016_word_families.sql docuparse/migrations/017_synonyms.sql

Needs the local database, because Postgres decides which words already share a stem. A published
migration is never rewritten: to update the words, write new files and empty the old groups in them.
"""

import hashlib
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from urllib.request import urlopen

import psycopg

from docuparse.database import connect_admin

MORPHYNET = "https://raw.githubusercontent.com/kbatsuren/MorphyNet/main/spa/"
OMW = "https://raw.githubusercontent.com/omwn/omw-data/main/wns/mcr/"
SOURCES = {
    MORPHYNET + "spa.inflectional.v1.part1.tsv": "135afd6bfad6c1e2774349cde2eba052a35c5d697e89ae92a526521ede83a057",
    MORPHYNET + "spa.inflectional.v1.part2.tsv": "accad9db6e5f9b8a4691fc3aefc6af06ef30fbfc6a1b8d42950c8a08ce211f6a",
    OMW + "wn-data-spa.tab": "0ec37ce94ee2acc63ad6b120e1051f9841d172778cc24adc0023fb8dccf0a7cd",
}
FAMILIES = """\
-- Verbs with the forms and nouns that Postgres gives different stems: devolver, devuelva, devolución.
-- One family per line. Written by scripts/build_words.py from MorphyNet (https://github.com/kbatsuren/MorphyNet),
-- by Khuyagbaatar Batsuren and others, extracted from Wiktionary. Unlike the rest of the project, this
-- file is under CC BY-SA 3.0: https://creativecommons.org/licenses/by-sa/3.0/

-- The same for every client: it comes from dictionaries, never from their documents.
CREATE TABLE docuparse.word_group (
    kind text NOT NULL CHECK (kind IN ('family', 'synonym')),
    stems text[] NOT NULL
);
"""
SYNONYMS = """\
-- Words that share a meaning, one meaning per line. Written by scripts/build_words.py from the Spanish
-- WordNet of the Multilingual Central Repository 3.0 (http://adimen.si.ehu.es/web/MCR/), by Aitor
-- Gonzalez-Agirre, Egoitz Laparra and German Rigau, as published by the Open Multilingual Wordnet.
-- Unlike the rest of the project, this file is under CC BY 3.0: https://creativecommons.org/licenses/by/3.0/
"""
INDEX = "\nCREATE INDEX word_group_stems ON docuparse.word_group USING gin (stems);\nANALYZE docuparse.word_group;\n"

# Nouns that Spanish derives from a verb, by its ending. Only those in the dictionaries are used.
NOUNS = [
    ("olver", ("olución", "uelta")), ("over", ("oción",)), ("ucir", ("ucción",)), ("cribir", ("cripción",)),
    ("struir", ("strucción",)), ("cluir", ("clusión",)), ("buir", ("bución",)), ("tuir", ("tución",)),
    ("tener", ("tención",)), ("venir", ("vención",)), ("traer", ("tracción",)), ("poner", ("posición",)),
    ("facer", ("facción",)), ("ger", ("cción",)), ("gir", ("cción", "gencia")), ("quirir", ("quisición",)),
    ("sumir", ("sunción",)), ("mitir", ("misión", "miso")), ("dir", ("sión",)), ("ceder", ("cesión", "ceso")),
    ("nder", ("nsión", "nso", "nta")), ("erder", ("erdida",)), ("tir", ("sión",)), ("romper", ("ruptura",)),
    ("primir", ("presión",)), ("ir", ("ición", "imiento", "ida", "encia")),
    ("er", ("ición", "imiento", "ida", "encia")),
    ("ar", ("ación", "amiento", "aje", "ancia", "ada", "adura")),
]  # fmt: skip
IRREGULAR = {"morir": {"muerte"}, "prestar": {"prestamo"}, "deber": {"deuda"}}
TOO_COMMON = {"ser", "ir", "haber", "estar"}


def download(url: str) -> list[str]:
    file = Path.home() / ".cache" / "docuparse" / "words" / url.rsplit("/", 1)[1]
    if not file.exists():
        with urlopen(url, timeout=30) as answer:
            content = answer.read()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
    content = file.read_bytes()
    if hashlib.sha256(content).hexdigest() != SOURCES[url]:
        raise SystemExit(f"{url} is not the version these words were taken from. Its copy is in {file}")
    return content.decode("utf-8").splitlines()


def fold(word: str) -> str:
    """Same as docuparse.fold."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", word) if not unicodedata.combining(c)).lower()
    return re.sub(r"([cs])ion$", r"\1ión", plain)


def plural(noun: str) -> str:
    return noun[:-3] + "iones" if noun.endswith("ión") else noun + "s"


def read_words() -> tuple[list[list[str]], list[list[str]]]:
    """Families and synonyms, each group with its clearest words first."""
    *inflections, wordnet = map(download, SOURCES)
    forms: dict[str, set[str]] = defaultdict(set)
    nouns: set[str] = set()
    for line in (line for part in inflections for line in part):
        lemma, form, kind = line.split("\t")[:3]
        # Postgres already removes attached pronouns. "Vosotros" forms are left out to save space.
        if "PRO" in kind or "2;PL" in kind or " " in lemma + form:
            continue
        if kind.startswith("V"):
            forms[fold(lemma)].add(fold(form))
        elif kind.startswith("N"):
            nouns.update((fold(lemma), fold(form)))

    meanings: dict[str, set[str]] = defaultdict(set)
    for line in wordnet[1:]:
        meaning, kind, word = line.split("\t")[:3]
        if kind == "spa:lemma" and re.fullmatch(r"[^\W\d_]+", word):
            meanings[meaning].add(fold(word))
            if meaning.endswith("n"):
                nouns.add(fold(word))

    families = []
    for verb in sorted(forms.keys() - TOO_COMMON):
        possible = {verb.removesuffix(end) + noun for end, options in NOUNS if verb.endswith(end) for noun in options}
        derived = possible & nouns | IRREGULAR.get(verb, set())
        words = forms[verb] | derived | {plural(noun) for noun in derived}
        families.append(sorted(words | {verb}, key=lambda w: (w != verb, w not in derived, len(w), w)))
    return families, [sorted(words, key=lambda w: (len(w), w)) for _, words in sorted(meanings.items())]


def one_per_stem(connection: psycopg.Connection, groups: list[list[str]]) -> list[str]:
    """Lines with one word for each stem. Groups that Postgres already joins are left out."""
    words = sorted({word for group in groups for word in group})
    stems = dict(
        connection.execute(
            "SELECT word, tsvector_to_array(to_tsvector('pg_catalog.spanish', word)) FROM unnest(%s::text[]) AS word", (words,)
        ).fetchall()
    )
    lines = {}
    for group in groups:
        chosen: dict[str, str] = {}
        for word in group:
            if len(stems[word]) == 1:
                chosen.setdefault(stems[word][0], word)
        if len(chosen) > 1:
            lines[" ".join(chosen.values())] = None
    return list(lines)


def as_sql(kind: str, lines: Iterable[str]) -> str:
    return (
        "INSERT INTO docuparse.word_group (kind, stems)\n"
        f"SELECT '{kind}', tsvector_to_array(to_tsvector('pg_catalog.spanish', words))\n"
        "FROM regexp_split_to_table($words$" + "\n".join(lines) + "$words$, '\\n') AS words;\n"
    )


def main() -> None:
    first, second = map(Path, sys.argv[1:])
    families, synonyms = read_words()
    with connect_admin() as connection:
        first.write_text(FAMILIES + as_sql("family", one_per_stem(connection, families)), "utf-8")
        second.write_text(SYNONYMS + as_sql("synonym", one_per_stem(connection, synonyms)) + INDEX, "utf-8")


if __name__ == "__main__":
    main()
