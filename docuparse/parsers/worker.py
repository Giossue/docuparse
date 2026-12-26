"""Read one file and write its content as JSON. Runs isolated: see sandbox.py."""

import importlib
import json
import resource
import sys
from pathlib import Path

from docuparse.parsers.common import UnreadableDocument

READERS = {
    ".pdf": ("pdf", "read_pdf"),
    ".docx": ("word", "read_word"),
    ".docm": ("word", "read_word"),
    ".xlsx": ("excel", "read_excel"),
    ".xlsm": ("excel", "read_excel"),
}
MAX_MEMORY = 3_000_000_000
MAX_CPU_SECONDS = 110
MAX_ANSWER_BYTES = 400_000_000


def main() -> None:
    suffix, name, file = sys.argv[1:]
    for limit, value in (
        (resource.RLIMIT_AS, MAX_MEMORY),
        (resource.RLIMIT_CPU, MAX_CPU_SECONDS),
        (resource.RLIMIT_FSIZE, MAX_ANSWER_BYTES),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(limit, (value, value))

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
