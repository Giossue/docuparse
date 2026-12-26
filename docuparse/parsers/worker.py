"""Read one file and write its content as JSON. Runs isolated: see sandbox.py."""

import json
import resource
import sys
from pathlib import Path

from docuparse.parsers.common import UnreadableDocument

MAX_MEMORY = 3_000_000_000
MAX_CPU_SECONDS = 110


def main() -> None:
    suffix, name, file = sys.argv[1:]
    for limit, value in (
        (resource.RLIMIT_AS, MAX_MEMORY),
        (resource.RLIMIT_CPU, MAX_CPU_SECONDS),
        (resource.RLIMIT_FSIZE, 0),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(limit, (value, value))

    from docuparse.parsers.files import READERS  # After the limits, which cover the libraries too

    try:
        content = READERS[suffix](Path(file), name)
        answer = {"sections": content.sections, "warnings": content.warnings}
    except UnreadableDocument as error:
        answer = {"error": str(error)}
    except MemoryError:
        answer = {"error": f"{name} needs too much memory"}
    json.dump(answer, sys.stdout, ensure_ascii=True, allow_nan=False)


if __name__ == "__main__":
    main()
