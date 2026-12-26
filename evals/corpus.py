"""Read the evaluation corpus and its questions."""

import json
from dataclasses import dataclass
from pathlib import Path

from docuparse.database import connect_admin
from docuparse.ingest import SectionInput, put_document

ROOT = Path(__file__).parent


@dataclass(frozen=True)
class Section:
    client: str
    document: str
    path: str  # Headings below the document title, joined with " > "
    title: str  # Document title
    body: str


@dataclass(frozen=True)
class Question:
    id: str
    client: str
    kind: str
    text: str
    document: str | None
    section: str | None
    evidence: str | None


def parse_markdown(client: str, document: str, text: str) -> list[Section]:
    title = ""
    headings: list[str] = []
    body: list[str] = []
    sections: list[Section] = []

    def flush() -> None:
        content = "\n".join(body).strip()
        if content:
            sections.append(Section(client, document, " > ".join(headings), title, content))
        body.clear()

    for line in text.splitlines():
        marks, _, heading = line.partition(" ")
        if marks and set(marks) == {"#"} and heading:
            flush()
            level = len(marks)
            if level == 1:
                title, headings = heading.strip(), []
            else:
                headings = [*headings[: level - 2], heading.strip()]
        else:
            body.append(line)
    flush()
    return sections


def load_sections() -> list[Section]:
    return [
        section
        for file in sorted((ROOT / "corpus").glob("*/*.md"))
        for section in parse_markdown(file.parent.name, file.stem, file.read_text("utf-8"))
    ]


def load_questions() -> list[Question]:
    lines = (ROOT / "questions.jsonl").read_text("utf-8").splitlines()
    return [Question(**json.loads(line)) for line in lines if line.strip()]


def ingest(connection) -> dict[str, int]:
    """Load the whole corpus and return each client's id."""
    documents: dict[tuple[str, str], list[Section]] = {}
    for section in load_sections():
        documents.setdefault((section.client, section.document), []).append(section)

    clients: dict[str, int] = {}
    for (client, document), sections in documents.items():
        if client not in clients:
            found = connection.execute("SELECT id FROM docuparse.client WHERE slug = %s", (client,))
            row = found.fetchone() or connection.execute(
                "SELECT docuparse.create_client(%s)", (client,)
            ).fetchone()
            clients[client] = row[0]
        put_document(
            connection,
            clients[client],
            "general",
            document,
            sections[0].title,
            [SectionInput(s.path, s.body) for s in sections],
        )
    for client_id in clients.values():
        connection.execute("SELECT docuparse.refresh_terms(%s)", (client_id,))
    return clients


if __name__ == "__main__":
    with connect_admin() as admin:
        for slug, client_id in ingest(admin).items():
            print(f"{slug}: DOCUPARSE_CLIENT_ID={client_id}")
