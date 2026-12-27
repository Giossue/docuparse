import json
import os
import shutil
import sys

import pytest

from docuparse.parsers import files, sandbox
from docuparse.parsers.common import UnreadableDocument
from docuparse.parsers.excel import read_excel
from docuparse.parsers.files import read_file
from docuparse.parsers.pdf import read_pdf
from docuparse.settings import PACKAGE, settings
from tests.pdf_files import make_pdf
from tests.test_tables import SALES, save

needs_sandbox = pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is not installed")

PROBE = """
import json, os, socket, sys
from pathlib import Path

def reached(action):
    try:
        action()
        return True
    except OSError:
        return False

root, port = Path({root!r}), {port}
print(json.dumps({{
    "file": reached(lambda: Path(sys.argv[1]).read_bytes()),
    "secrets": reached(lambda: (root / ".env").read_text()),
    "project": reached(lambda: (root / "pyproject.toml").read_text()),
    "home": reached(lambda: os.listdir(Path({home!r}) / ".config")),
    "system": reached(lambda: Path("/etc/passwd").read_text()),
    "database": reached(lambda: socket.create_connection(("127.0.0.1", port), 2)),
    "write": reached(lambda: Path("/x").write_text("x")),
    "write input": reached(lambda: Path(sys.argv[1]).write_text("x")),
    "environment": sorted(set(os.environ) - {{"PWD", "LC_CTYPE", "PYTHONPATH"}}),
}}))
"""


@pytest.fixture
def pdf(tmp_path):
    file = tmp_path / "guía.pdf"
    file.write_bytes(make_pdf([[("Horario de verano de la oficina central.", 10)]]))
    return file


@needs_sandbox
def test_isolated_code_only_reaches_its_file(pdf, monkeypatch):
    monkeypatch.setenv("SECRET", "value")
    port = int(settings().get("DOCUPARSE_DB_PORT", "56432"))
    code = PROBE.format(root=str(PACKAGE.parent), port=port, home=os.path.expanduser("~"))
    done = sandbox.run_isolated([sys.executable, "-c", code], pdf)
    reached = json.loads(done.stdout)
    assert reached.pop("file") is True
    assert reached.pop("environment") == []
    assert not any(reached.values()), reached


@needs_sandbox
def test_result_is_the_same_as_reading_directly(pdf, tmp_path):
    assert read_file(pdf) == read_pdf(pdf)
    excel = save(tmp_path / "ventas.xlsx", Ventas=SALES)
    assert read_file(excel) == read_excel(excel)


@needs_sandbox
def test_reasons_come_back_with_the_name_of_the_file(tmp_path):
    bad = tmp_path / "malo.xlsx"
    bad.write_bytes(b"nada")
    with pytest.raises(UnreadableDocument, match=r"^malo\.xlsx is damaged"):
        read_file(bad)


def test_without_isolation_nothing_is_read_unless_asked(pdf, monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    with pytest.raises(sandbox.SandboxUnavailable, match="install the package bubblewrap"):
        read_file(pdf)
    monkeypatch.setenv("DOCUPARSE_SANDBOX", "off")
    assert read_file(pdf) == read_pdf(pdf)


def answer_with(monkeypatch, code):
    def run(command, file, isolate):
        return original([sys.executable, "-c", code], file, isolate)

    original = files.run_isolated
    monkeypatch.setattr(files, "run_isolated", run)


@needs_sandbox
@pytest.mark.parametrize(
    "answer",
    [
        "nada",
        "[]",
        "{}",
        '{"sections": [], "warnings": []}',
        '{"sections": [["A", 5, null, null, ""]], "warnings": []}',
        '{"sections": [["A", "b", [3, 1], null, ""]], "warnings": []}',
        '{"sections": [["A", "b\\u0000", null, null, ""]], "warnings": []}',
        '{"sections": [["A", "b\\ud800", null, null, ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "number"]], [["x"]], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "sql"]], [[1]], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "number"]], [[1e999]], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "number"]], [[NaN]], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "text"]], ["x"], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "date"]], [["ayer"]], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "text"], [" n", "text"]], [["x", "y"]], ""], ""]], "warnings": []}',
        '{"sections": [["A", "b", null, [[["N", "number"]], [[1, 2]], ""], ""]], "warnings": []}',
    ],
)
def test_a_manipulated_answer_is_rejected(pdf, monkeypatch, answer):
    answer_with(monkeypatch, f"print({answer!r})")
    with pytest.raises(UnreadableDocument):
        read_file(pdf)


@needs_sandbox
def test_crashes_and_endless_files_only_reject_that_file(pdf, monkeypatch):
    with monkeypatch.context() as patch:
        answer_with(patch, "import os; os.abort()")
        with pytest.raises(UnreadableDocument, match="could not be read"):
            read_file(pdf)
    with monkeypatch.context() as patch:
        answer_with(patch, "while True: pass")
        patch.setattr(sandbox, "TIMEOUT_SECONDS", 1)
        with pytest.raises(UnreadableDocument, match="too long"):
            read_file(pdf)
    assert read_file(pdf).sections


@needs_sandbox
def test_messages_cannot_control_the_terminal(pdf, monkeypatch):
    answer_with(monkeypatch, r"""print('{"error": "malo \\u001b[2J\\u0007 fin"}')""")
    with pytest.raises(UnreadableDocument) as caught:
        read_file(pdf)
    assert str(caught.value).isprintable()


@needs_sandbox
def test_an_enormous_answer_is_cut_off(pdf, monkeypatch):
    worker = (
        "import docuparse.parsers.worker as w, sys; w.MAX_ANSWER_BYTES = 1_000;"
        "w.READERS['.pdf'] = ('huge', 'read');"
        "import types; m = types.ModuleType('docuparse.parsers.huge');"
        "m.read = lambda f, n: w.importlib.import_module('docuparse.parsers.common').Content(['x' * 5_000_000], []);"
        "sys.modules['docuparse.parsers.huge'] = m; sys.argv = ['w', '.pdf', 'n', sys.argv[1]]; w.main()"
    )
    answer_with(monkeypatch, worker)
    with pytest.raises(UnreadableDocument, match="could not be read"):
        read_file(pdf)


@needs_sandbox
def test_a_reader_cannot_multiply(pdf):
    code = (
        "import os, docuparse.parsers.worker as w; w.limit_resources(); n = 0\n"
        "try:\n"
        " while n < 500:\n"
        "  if os.fork() == 0: import time; time.sleep(5); os._exit(0)\n"
        "  n += 1\n"
        "except OSError: pass\n"
        "print(n)"
    )
    assert int(sandbox.run_isolated([sys.executable, "-c", code], pdf).stdout) < 20


def test_links_and_names_cannot_deceive(pdf, tmp_path):
    link = tmp_path / "enlace.pdf"
    link.symlink_to(pdf)
    with pytest.raises(UnreadableDocument, match="link to another file"):
        read_file(link)
    with pytest.raises(UnreadableDocument) as caught:
        read_file(tmp_path / "nota\x1b[2J.zip")
    assert str(caught.value).isprintable()
