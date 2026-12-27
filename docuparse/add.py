"""Add files to a client."""

import itertools
import os
import re
import sys
from collections import Counter, deque
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date
from pathlib import Path

from docuparse.clients import ensure_client
from docuparse.database import connect_admin
from docuparse.ingest import finish, put_document
from docuparse.parsers.common import Content, UnreadableDocument, printable
from docuparse.parsers.files import OLD_FORMATS, read_file
from docuparse.parsers.sandbox import SandboxUnavailable
from docuparse.parsers.worker import READERS

READERS_AT_ONCE = min(8, max(1, (os.cpu_count() or 2) // 2))  # Each one is a separate process

def make_slug(name: str) -> str:
    plain = name.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "documento"


def expand(paths: Sequence[Path]) -> list[Path]:
    """The files themselves, and those inside folders. Says how many of each kind a folder has that cannot be read."""
    files: list[Path] = []
    for path in paths:
        if not path.is_dir():
            files.append(path)
            continue
        left_out: Counter[str] = Counter()
        for file in sorted(path.rglob("*")):
            hidden = any(part.startswith((".", "~$")) for part in file.relative_to(path).parts)
            if hidden or file.is_symlink() or not file.is_file():
                continue
            if file.suffix.lower() in (*READERS, *OLD_FORMATS):  # The old ones, to say how to convert them
                files.append(file)
            else:
                left_out[file.suffix.lower() or "no extension"] += 1
        if left_out:
            kinds = ", ".join(f"{count} {kind}" for kind, count in left_out.most_common())
            print(printable(f"warning: {path}: files of other kinds were left out: {kinds}"), file=sys.stderr)
    return files


def _read_ahead(files: Sequence[Path]) -> Iterator[tuple[Path, Callable[[], Content]]]:
    """Files in order, each with a way to get its content, while the next ones are being read."""
    with ThreadPoolExecutor(READERS_AT_ONCE) as pool:
        waiting: deque[tuple[Path, Future[Content]]] = deque()
        remaining = iter(files)
        try:
            while True:
                for file in itertools.islice(remaining, 2 * READERS_AT_ONCE - len(waiting)):
                    waiting.append((file, pool.submit(read_file, file)))
                if not waiting:
                    return
                file, content = waiting.popleft()
                yield file, content.result
        finally:  # Interrupted: do not read the rest
            pool.shutdown(cancel_futures=True)


def add_files(
    files: Sequence[Path], client_name: str, collection: str, title: str | None = None, dated: date | None = None
) -> int:
    """Add what can be read and report the rest. Return 1 if some file was not added."""
    failed = False
    with connect_admin() as connection:
        client = ensure_client(connection, client_name)
        added: dict[str, Path] = {}
        any_changed = False
        for file, content in _read_ahead(files):
            slug = make_slug(file.stem)
            try:
                if slug in added:
                    raise UnreadableDocument(f"{file}: would replace {added[slug]}; rename one of them")
                sections, warnings = content()
            except SandboxUnavailable as error:
                print(f"error: {error}", file=sys.stderr)
                connection.rollback()
                return 1
            except (UnreadableDocument, OSError) as error:
                print(f"error: {printable(str(error))}", file=sys.stderr)
                failed = True
                continue
            added[slug] = file
            changed = put_document(connection, client, collection, slug, title or file.stem, sections, dated)
            any_changed = any_changed or changed
            print(f"{printable(file.name)}: {len(sections)} sections" + ("" if changed else " (unchanged)"))
            for warning in warnings:
                print(f"warning: {printable(file.name)}: {warning}", file=sys.stderr)
        if not added:  # Do not leave an empty client behind
            connection.rollback()
            return 1
        if any_changed:
            finish(connection, client)
    return int(failed)
