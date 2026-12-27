"""Read one file and write its content as JSON. Runs isolated: see sandbox.py."""

import importlib
import json
import sys
from pathlib import Path

from docuparse.parsers.common import UnreadableDocument

READERS = {
    ".pdf": ("pdf", "read_pdf"),
    ".docx": ("word", "read_word"),
    ".docm": ("word", "read_word"),
    ".xlsx": ("excel", "read_excel"),
    ".xlsm": ("excel", "read_excel"),
    ".csv": ("excel", "read_csv"),
    ".pptx": ("slides", "read_slides"),
    ".pptm": ("slides", "read_slides"),
    ".md": ("text", "read_text"),
    ".txt": ("text", "read_text"),
    ".html": ("html", "read_html"),
    ".htm": ("html", "read_html"),
}
MAX_MEMORY = 3_000_000_000
MAX_CPU_SECONDS = 110
MAX_ANSWER_BYTES = 100_000_000
MAX_PROCESSES = 16  # No reader starts others: this stops a fork bomb, which would dodge the other limits


def limit_resources() -> None:
    try:
        import resource
    except ImportError:  # Not on Windows, where files can only be read without isolation
        return
    for limit, value in (
        (resource.RLIMIT_AS, MAX_MEMORY),
        (resource.RLIMIT_CPU, MAX_CPU_SECONDS),
        (resource.RLIMIT_FSIZE, MAX_ANSWER_BYTES),
        (resource.RLIMIT_NPROC, MAX_PROCESSES),
        (resource.RLIMIT_CORE, 0),
    ):
        inherited = [current for current in resource.getrlimit(limit) if current != resource.RLIM_INFINITY]
        value = min([value, *inherited])  # Never looser than what the caller already set
        resource.setrlimit(limit, (value, value))


def main() -> None:
    suffix, name, file = sys.argv[1:]
    limit_resources()

    module, function = READERS[suffix]
    try:
        # Loaded after the limits, which cover the libraries too.
        read = getattr(importlib.import_module(f"docuparse.parsers.{module}"), function)
        content = read(Path(file), name)
        answer = {"sections": content.sections, "warnings": content.warnings}
    except UnreadableDocument as error:
        answer = {"error": str(error)}
    except MemoryError:
        answer = {"error": f"{name} needs too much memory"}
    json.dump(answer, sys.stdout, ensure_ascii=True, allow_nan=False)


if __name__ == "__main__":
    main()
