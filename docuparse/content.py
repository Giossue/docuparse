"""Content of a document, between the readers and the database. Loaded by isolated readers: keep it light."""

from typing import NamedTuple


class Column(NamedTuple):
    name: str
    kind: str  # number, date or text


class TableInput(NamedTuple):
    columns: list[Column]
    rows: list[list[str | int | float | None]]
    notes: str = ""


class SectionInput(NamedTuple):
    path: str
    body: str
    pages: tuple[int, int] | None = None
    table: TableInput | None = None
    labels: str = ""  # Searched with the body, but not shown
