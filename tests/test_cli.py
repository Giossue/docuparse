import itertools
import json
import os
import stat
from contextlib import nullcontext

import psycopg
import pytest

from docuparse import add, cli, settings
from docuparse.clients import client_password
from docuparse.database import connect_admin, connect_client
from docuparse.memory import remember
from tests.conftest import TEST_DATABASE
from tests.pdf_files import make_pdf


@pytest.fixture
def run(clients, monkeypatch, capsys):
    """Run a command on the test database and return (code, output, errors)."""
    for module in (add, cli):
        monkeypatch.setattr(module, "connect_admin", lambda: connect_admin(TEST_DATABASE))

    def execute(*arguments):
        code = cli.main([str(argument) for argument in arguments])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return execute


def pdf(folder, name, text="Horario de verano de la oficina central."):
    file = folder / name
    file.write_bytes(make_pdf([[(text, 10)]]))
    return file


def test_documents_can_be_added_listed_replaced_and_removed(run, tmp_path):
    (tmp_path / "otra").mkdir()
    (tmp_path / "nota.zip").write_text("hola")
    first, same_name = pdf(tmp_path, "Guía Útil.pdf"), pdf(tmp_path / "otra", "guia-util.pdf")
    try:
        code, output, errors = run("add", "--client", "academia-faro", "--date", "2026-03-01",
                                   tmp_path / "nota.zip", first, same_name)
        assert code == 1  # Something was left out, and it says what
        assert "nota.zip: only .pdf" in errors and "would replace" in errors and "Guía Útil.pdf: 1 sections" in output
        assert "guia-util\tGuía Útil\tgeneral\t2026-03-01\tversion 1" in run("list", "--client", "academia-faro")[1]
        assert "unchanged" in run("add", "--client", "academia-faro", first)[1]
        pdf(tmp_path, "Guía Útil.pdf", "Horario de invierno de la oficina central.")
        assert run("add", "--client", "academia-faro", first)[0] == 0
        assert "guia-util\tGuía Útil\tgeneral\tno date\tversion 2" in run("list", "--client", "academia-faro")[1]
        with connect_admin(TEST_DATABASE) as connection:
            stored = "SELECT body FROM docuparse.section JOIN docuparse.document ON document.id = document_id"
            bodies = connection.execute(f"{stored} WHERE slug = 'guia-util'").fetchall()
        assert bodies == [("Horario de invierno de la oficina central.",)]
    finally:
        code, output, _ = run("remove", "--client", "academia-faro", "guia-util")
    assert (code, output) == (0, "Removed guia-util: Guía Útil\n")
    assert "guia-util" not in run("list", "--client", "academia-faro")[1]
    with connect_admin(TEST_DATABASE) as connection:
        assert connection.execute("SELECT count(*) FROM docuparse.term WHERE word = 'invierno'").fetchone() == (0,)


def test_replaced_and_removed_documents_leave_no_trace_in_the_scores(run, clients, tmp_path):
    def add(text):
        assert run("add", "--client", "academia-faro", pdf(tmp_path, "aviso.pdf", text))[0] == 0

    def scores():
        with connect_admin(TEST_DATABASE) as connection:
            connection.execute("SET enable_sort = off")
            return connection.execute(
                "SELECT section <@> bm25_query('docuparse.section_bm25', bm25_field('search_text', 'horario beca'))"
                " AS score FROM docuparse.section WHERE client_id = %s ORDER BY score LIMIT 5",
                (clients["academia-faro"],),
            ).fetchall()

    try:
        empty = scores()
        add("Horario de verano de la oficina central.")
        first = scores()
        for _ in range(3):
            add("La beca de verano se pide en la oficina con el horario de la beca.")
        add("Horario de verano de la oficina central.")
        assert scores() == first != empty
    finally:
        run("remove", "--client", "academia-faro", "aviso")
    assert scores() == empty


def test_a_folder_adds_what_it_can_and_says_what_it_cannot(run, tmp_path):
    folder = tmp_path / "docs"
    (folder / "2026" / ".git").mkdir(parents=True)
    pdf(folder, "guia.pdf")
    (folder / "2026" / "horario.MD").write_text("# Horario\nDe 9 a 5.")
    (folder / "2026" / ".git" / "secreto.txt").write_text("no")
    (folder / ".oculto.txt").write_text("no")
    (folder / "~$guia.docx").write_text("no")
    (folder / "foto.jpg").write_text("no")
    (folder / "viejo.doc").write_text("no")
    (folder / "enlace.txt").symlink_to(folder / "viejo.doc")
    try:
        code, output, errors = run("add", "--client", "academia-faro", folder)
        assert code == 1 and "viejo.doc: open it and save it as .docx" in errors
        assert "left out: 1 .jpg" in errors and "secreto" not in output + errors
        assert output.splitlines() == ["horario.MD: 1 sections", "guia.pdf: 1 sections"]
    finally:
        run("remove", "--client", "academia-faro", "guia", "horario")
    (tmp_path / "vacia").mkdir()
    assert "nothing to add" in run("add", "--client", "academia-faro", tmp_path / "vacia")[2]


def test_many_files_are_added_in_order_and_only_a_few_are_read_ahead(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(add, "read_file", lambda file: asked.append(file) or file.name)
    files = [tmp_path / f"{n}.txt" for n in range(100)]
    reading = add._read_ahead(files)
    assert [content() for _, content in itertools.islice(reading, 3)] == ["0.txt", "1.txt", "2.txt"]
    reading.close()
    assert len(asked) <= 3 + 2 * add.READERS_AT_ONCE
    assert [content() for _, content in add._read_ahead(files)] == [file.name for file in files]


def test_a_whole_client_can_be_removed_with_its_login(run, tmp_path, monkeypatch):
    add_one = ("add", "--client", "efimero", pdf(tmp_path, "aviso.pdf"))
    assert run(*add_one)[0] == 0
    environment = json.loads(run("connect", "efimero")[1])["mcpServers"]["docuparse-efimero"]["env"]
    client, password = int(environment["DOCUPARSE_CLIENT_ID"]), environment["DOCUPARSE_CLIENT_PASSWORD"]
    connect_client(client, password, TEST_DATABASE).close()
    for command in (("--client", "efimero"), ("--client", "efimero", "--all", "aviso")):
        assert "or use --all" in run("remove", *command)[2]
    monkeypatch.setattr("builtins.input", lambda _: "otro")
    assert run("remove", "--client", "efimero", "--all")[0] == 1 and "efimero" in run("list")[1]
    monkeypatch.setattr("builtins.input", lambda _: "efimero")
    assert "with its 1 documents" in run("remove", "--client", "efimero", "--all")[1]
    assert "efimero" not in run("list")[1]
    with pytest.raises(psycopg.OperationalError):
        connect_client(client, password, TEST_DATABASE)
    with connect_admin(TEST_DATABASE) as connection:
        assert connection.execute("SELECT to_regclass(%s)", (f"docuparse.section_c{client}",)).fetchone() == (None,)
    assert run(*add_one)[0] == 0 and run("remove", "--client", "efimero", "--all", "--yes")[0] == 0


def test_mistakes_are_explained_and_change_nothing(run, tmp_path):
    code, output, errors = run("remove", "--client", "academia-faro", "cobros-y-becas", "no-existe")
    assert (code, output) == (1, "") and "nothing was removed" in errors
    assert "cobros-y-becas" in run("list", "--client", "academia-faro")[1]
    code, _, errors = run("connect", "nadie")
    assert code == 1 and "academia-faro, casa-nogal" in errors
    assert run("add", "--client", "nuevo", tmp_path / "falta.pdf")[0] == 1
    assert "nuevo" not in run("list")[1]


def test_connect_gives_credentials_that_only_open_that_client(run, clients):
    code, output, errors = run("connect", "casa-nogal")
    server = json.loads(output)["mcpServers"]["docuparse-casa-nogal"]
    environment = server["env"]
    assert code == 0 and "do not publish" in errors and server["args"] == ["-m", "docuparse.server"]
    client = int(environment["DOCUPARSE_CLIENT_ID"])
    assert client == clients["casa-nogal"]
    assert environment["DOCUPARSE_CLIENT_PASSWORD"] == client_password(client, TEST_DATABASE)
    assert not {"DOCUPARSE_CLIENT_KEY", "DOCUPARSE_DB_PASSWORD"} & set(environment)
    with connect_client(client, environment["DOCUPARSE_CLIENT_PASSWORD"], TEST_DATABASE) as connection:
        assert connection.execute("SELECT DISTINCT client_id FROM docuparse.section").fetchall() == [(client,)]


def test_learned_words_can_be_reviewed_and_forgotten(run, clients):
    assert "DOCUPARSE_LEARN" not in run("connect", "casa-nogal")[1]
    assert json.loads(run("connect", "casa-nogal", "--learn")[1])["mcpServers"]["docuparse-casa-nogal"]["env"]["DOCUPARSE_LEARN"] == "on"
    assert "Nothing learned yet" in run("memory", "casa-nogal")[1]
    client = clients["casa-nogal"]
    try:
        with connect_client(client, client_password(client, TEST_DATABASE), TEST_DATABASE, learn=True) as connection:
            section = connection.execute("SELECT id FROM docuparse.section WHERE path = 'Nota de crédito'").fetchone()[0]
            remember(connection, "hoja rosa", "nota de crédito", section)
        output = run("memory", "casa-nogal")[1]
        assert '"hoja rosa" means "nota de crédito"\tpolitica-devoluciones > Nota de crédito\ttaught 1x' in output
        assert "not used" not in output and "Nothing learned yet" in run("memory", "academia-faro")[1]
        number = output.split("\t")[0]
        for command in (("--client", "academia-faro", number), ("--client", "casa-nogal", number, "999999")):
            code, _, errors = run("forget", *command)
            assert code == 1 and "nothing was forgotten" in errors
        assert run("forget", "--client", "casa-nogal", number)[1] == f'Forgotten {number}: "hoja rosa"\n'
        assert "Nothing learned yet" in run("memory", "casa-nogal")[1]
    finally:
        with connect_admin(TEST_DATABASE) as connection:
            connection.execute("DELETE FROM docuparse.alias")


def test_configuration_is_private_random_and_never_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUPARSE_CONFIG", str(tmp_path / "a" / "env"))
    file = settings.create_config(5000, "podman", "uno")
    assert stat.S_IMODE(os.stat(file).st_mode) == 0o600
    values = settings.settings()
    assert values["DOCUPARSE_DB_PORT"] == "5000"
    assert len({values["DOCUPARSE_DB_PASSWORD"], values["DOCUPARSE_CLIENT_KEY"]}) == 2
    with pytest.raises(FileExistsError):
        settings.create_config(5001, "podman", "dos")
    assert settings.settings() == values and os.listdir(file.parent) == ["env"]
    monkeypatch.setenv("DOCUPARSE_CONFIG", str(tmp_path / "b" / "env"))
    settings.create_config(5000, "podman", "uno")
    assert settings.settings()["DOCUPARSE_CLIENT_KEY"] != values["DOCUPARSE_CLIENT_KEY"]


def test_start_does_not_guess_when_the_password_is_wrong(monkeypatch, capsys):
    monkeypatch.setenv("DOCUPARSE_DB_PASSWORD", "otra")
    assert cli.main(["start"]) == 1
    assert "is not its own" in capsys.readouterr().err


@pytest.fixture
def engine(monkeypatch, tmp_path):
    """A fake container engine that records what it is asked."""
    calls, containers = [], {}

    def fake(*command, secret=None):
        calls.append(command[1:])
        if command[1] == "ps":
            return "\n".join(containers)
        if command[1] == "inspect":
            return containers[command[-1]]
        if command[1] == "rm":
            del containers[command[-1]]
        if command[1] == "run":
            assert secret and secret not in " ".join(command)  # Others can see the arguments of a process
            containers[command[command.index("--name") + 1]] = command[command.index("--publish") + 1].split(":")[1]
        return ""

    monkeypatch.setenv("DOCUPARSE_CONFIG", str(tmp_path / "env"))
    monkeypatch.setattr(cli, "_run", fake)
    monkeypatch.setattr(cli.shutil, "which", lambda name: name)
    monkeypatch.setattr(cli, "migrate", lambda connection: [])
    monkeypatch.setattr(cli, "connect_admin", lambda: nullcontext())
    monkeypatch.setattr(cli, "_is_ready", lambda: any(call[0] in ("run", "start") for call in calls))
    return calls, containers


def test_a_second_installation_does_not_take_over_the_first(engine):
    calls, containers = engine
    containers["docuparse-db"] = "56432"
    assert cli.main(["start"]) == 0
    [name] = set(containers) - {"docuparse-db"}
    assert settings.settings()["DOCUPARSE_CONTAINER"] == name and f"{name}-data:/var/lib/postgresql" in calls[-1]


def test_changing_the_port_keeps_the_documents(engine):
    calls, containers = engine
    settings.create_config(5000, "podman", "docuparse-db")
    containers["docuparse-db"] = "4000"
    assert cli.main(["start"]) == 0
    assert containers == {"docuparse-db": "5000"}
    assert not any("volume" in call for call in calls) and "docuparse-db-data:/var/lib/postgresql" in calls[-1]


def test_start_needs_both_secrets(engine, monkeypatch, capsys):
    monkeypatch.setenv("DOCUPARSE_DB_PASSWORD", "una")
    monkeypatch.delenv("DOCUPARSE_CLIENT_KEY", raising=False)
    assert cli.main(["start"]) == 1
    assert "DOCUPARSE_CLIENT_KEY missing" in capsys.readouterr().err


def test_a_stopped_database_says_how_to_start_it(monkeypatch, capsys):
    monkeypatch.setenv("DOCUPARSE_DB_PORT", "1")
    assert cli.main(["list"]) == 1
    assert "docuparse start" in capsys.readouterr().err


def test_another_computer_is_only_reached_with_encryption(monkeypatch):
    used = {}
    monkeypatch.setenv("DOCUPARSE_DB_HOST", "db.example.org")
    monkeypatch.setattr("docuparse.database.psycopg.connect", lambda **options: used.update(options))
    connect_admin()
    assert used["host"] == "db.example.org" and used["sslmode"] == "verify-full"


def test_dates_are_checked(run):
    with pytest.raises(SystemExit):
        run("add", "--client", "x", "--date", "ayer", "a.pdf")
