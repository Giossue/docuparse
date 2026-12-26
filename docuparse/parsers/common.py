"""What every reader returns, and how it fails."""

from pathlib import Path
from typing import NamedTuple

from docuparse.content import SectionInput

MAX_BYTES = 50_000_000


class UnreadableDocument(ValueError):
    """The file cannot be stored; the message says why."""


class Content(NamedTuple):
    sections: list[SectionInput]
    warnings: list[str]


def printable(text: str) -> str:
    """Safe to print: names could hide control sequences for the terminal."""
    return "".join(character if character.isprintable() else " " for character in text)


def check_size(file: Path, name: str) -> None:
    if file.stat().st_size > MAX_BYTES:
        raise UnreadableDocument(f"{name} is larger than {MAX_BYTES // 1_000_000} MB")
