import json
import os
import stat

import pytest

from docuparse import add, cli, settings
from docuparse.clients import client_password
from docuparse.database import connect_admin, connect_client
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
    (tmp_path / "nota.txt").write_text("hola")
    first, same_name = pdf(tmp_path, "Guía Útil.pdf"), pdf(tmp_path / "otra", "guia-util.pdf")
    try:
        code, output, errors = run("add", "--client", "academia-faro", "--date", "2026-03-01",
                                   tmp_path / "nota.txt", first, same_name)
        assert code == 1  # Something was left out, and it says what
        assert "nota.txt: only .pdf" in errors and "would replace" in errors and "Guía Útil.pdf: 1 sections" in output
        assert "guia-util\tGuía Útil\tgeneral\t2026-03-01\tversion 1" in run("list", "--client", "academia-faro")[1]
        assert "unchanged" in run("add", "--client", "academia-faro", first)[1]
        pdf(tmp_path, "Guía Útil.pdf", "Horario de invierno de la oficina central.")
        assert run("add", "--client", "academia-faro", first)[0] == 0
        assert "guia-util\tGuía Útil\tgeneral\tno date\tversion 2" in run("list", "--client", "academia-faro")[1]
    finally:
        code, output, _ = run("remove", "--client", "academia-faro", "guia-util")
    assert (code, output) == (0, "Removed guia-util: Guía Útil\n")
    assert "guia-util" not in run("list", "--client", "academia-faro")[1]
    with connect_admin(TEST_DATABASE) as connection:
        assert connection.execute("SELECT count(*) FROM docuparse.term WHERE word = 'invierno'").fetchone() == (0,)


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


def test_configuration_is_private_random_and_never_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUPARSE_CONFIG", str(tmp_path / "a" / "env"))
    file = settings.create_config(5000)
    assert stat.S_IMODE(os.stat(file).st_mode) == 0o600
    values = settings.settings()
    assert values["DOCUPARSE_DB_PORT"] == "5000"
    assert len({values["DOCUPARSE_DB_PASSWORD"], values["DOCUPARSE_CLIENT_KEY"]}) == 2
    with pytest.raises(FileExistsError):
        settings.create_config(5001)
    monkeypatch.setenv("DOCUPARSE_CONFIG", str(tmp_path / "b" / "env"))
    settings.create_config(5000)
    assert settings.settings()["DOCUPARSE_CLIENT_KEY"] != values["DOCUPARSE_CLIENT_KEY"]


def test_start_does_not_guess_when_the_password_is_wrong(monkeypatch, capsys):
    monkeypatch.setenv("DOCUPARSE_DB_PASSWORD", "otra")
    assert cli.main(["start"]) == 1
    assert "is not its own" in capsys.readouterr().err


def test_a_stopped_database_says_how_to_start_it(monkeypatch, capsys):
    monkeypatch.setenv("DOCUPARSE_DB_PORT", "1")
    assert cli.main(["list"]) == 1
    assert "docuparse start" in capsys.readouterr().err


def test_another_computer_is_only_reached_with_encryption(monkeypatch):
    used = {}
    monkeypatch.setenv("DOCUPARSE_DB_HOST", "db.example.org")
    monkeypatch.setattr("docuparse.database.psycopg.connect", lambda **options: used.update(options))
    connect_admin()
    assert used["host"] == "db.example.org" and used["sslmode"] == "require"


def test_dates_are_checked(run):
    with pytest.raises(SystemExit):
        run("add", "--client", "x", "--date", "ayer", "a.pdf")
