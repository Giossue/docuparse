"""What every reader returns, and how it fails."""

import zipfile
from pathlib import Path
from typing import NamedTuple

from docuparse.content import SectionInput

MAX_BYTES = 50_000_000
MAX_UNPACKED_BYTES = 500_000_000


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


def check_archive(file: Path, name: str, kind: str) -> None:
    """Office files are ZIP archives, which can grow enormously when opened."""
    try:
        with zipfile.ZipFile(file) as archive:
            unpacked = sum(entry.file_size for entry in archive.infolist())
    except (zipfile.BadZipFile, OSError) as error:
        raise UnreadableDocument(f"{name} is damaged, protected or is not {kind}") from error
    if unpacked > MAX_UNPACKED_BYTES:
        raise UnreadableDocument(f"{name} is too large once unpacked")
