"""Command line: docuparse start | add | list | remove | memory | forget | connect | stop"""

import argparse
import fcntl
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import psycopg

from docuparse.add import add_files, expand
from docuparse.clients import client_password, delete_client, find_client
from docuparse.database import connect_admin, migrate
from docuparse.ingest import finish
from docuparse.parsers.common import printable
from docuparse.settings import PACKAGE, config_file, create_config, settings

IMAGE = "localhost/docuparse-db:pg18-textsearch1.7.0"
DEFAULT_PORT = 56432
START_SECONDS = 60


class CommandError(Exception):
    """Something the user can fix; the message says how."""


def _engine() -> str:
    if chosen := settings().get("DOCUPARSE_ENGINE"):
        if shutil.which(chosen):
            return chosen
        raise CommandError(f"your documents are in a {chosen} container, and {chosen} is not installed")
    for name in ("podman", "docker"):
        if shutil.which(name):
            return name
    raise CommandError("install Podman or Docker first: the database runs in a container")


@contextmanager
def _one_at_a_time() -> Iterator[None]:
    """Two start or stop at once would each see the work of the other half done."""
    folder = config_file().parent
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".docuparse.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _run(*command: str, secret: str | None = None) -> str:
    environment = os.environ | ({"POSTGRES_PASSWORD": secret} if secret else {})
    done = subprocess.run(command, capture_output=True, text=True, env=environment)
    if done.returncode != 0:
        raise CommandError(f"{' '.join(command[:3])} failed:\n{done.stderr.strip()[-1_500:]}")
    return done.stdout.strip()


def _free_port() -> int:
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 50):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise CommandError(f"no free port between {DEFAULT_PORT} and {DEFAULT_PORT + 49}")


def _containers(engine: str) -> list[str]:
    return _run(engine, "ps", "--all", "--format", "{{.Names}}").split()


def _container() -> str:
    return settings().get("DOCUPARSE_CONTAINER", "docuparse-db")


def _create_config() -> None:
    engine, name = _engine(), _container()
    if name in _containers(engine):  # Another installation uses it
        name = f"{name}-{secrets.token_hex(3)}"
    print(f"Created {create_config(_free_port(), engine, name)} with new passwords. Keep a copy of it.")


def _is_ready() -> bool:
    try:
        with connect_admin():
            return True
    except psycopg.OperationalError as error:
        if "password authentication failed" in str(error):
            raise CommandError(
                f"a database answers on port {settings().get('DOCUPARSE_DB_PORT', DEFAULT_PORT)}, but the password in"
                f" {config_file()} is not its own. Restore the original file, or choose another port in it."
            ) from error
        return False


def start(_: argparse.Namespace) -> None:
    with _one_at_a_time():
        _start()


def _start() -> None:
    if not config_file().exists() and "DOCUPARSE_DB_PASSWORD" not in os.environ:
        _create_config()
    missing = [name for name in ("DOCUPARSE_DB_PASSWORD", "DOCUPARSE_CLIENT_KEY") if not settings().get(name)]
    if missing:
        raise CommandError(f"{' and '.join(missing)} missing in {config_file()} and in the environment")
    if not _is_ready():
        if settings().get("DOCUPARSE_DB_HOST", "127.0.0.1") not in ("127.0.0.1", "localhost"):
            raise CommandError("the database does not answer; it is on another computer, so start it there")
        _start_container()
    with connect_admin() as connection:
        applied = migrate(connection)
    print(f"DocuParse is ready{f' ({len(applied)} updates applied)' if applied else ''}.")
    print("Next: docuparse add --client NAME file.pdf")


def _start_container() -> None:
    engine, name, config = _engine(), _container(), settings()
    port = str(config.get("DOCUPARSE_DB_PORT", DEFAULT_PORT))
    exists = name in _containers(engine)
    if exists:
        binding = '{{(index (index .HostConfig.PortBindings "5432/tcp") 0).HostPort}}'
        if _run(engine, "inspect", "--format", binding, name) != port:
            _run(engine, "rm", "--force", name)  # The port changed. The documents are in the volume
            exists = False
    if exists:
        _run(engine, "start", name)
    else:
        if subprocess.run([engine, "image", "inspect", IMAGE], capture_output=True).returncode != 0:
            print("Preparing the database. The first time takes a few minutes...", flush=True)
            context = str(PACKAGE / "deploy")
            _run(engine, "build", "--tag", IMAGE, "--file", f"{context}/Containerfile", context)
        _run(
            engine, "run", "--detach", "--name", name, "--restart", "unless-stopped",
            "--publish", f"127.0.0.1:{port}:5432",
            "--volume", f"{name}-data:/var/lib/postgresql",
            "--env", "POSTGRES_USER=docuparse", "--env", "POSTGRES_DB=docuparse", "--env", "POSTGRES_PASSWORD",
            IMAGE, secret=config["DOCUPARSE_DB_PASSWORD"],
        )  # fmt: skip
    deadline = time.monotonic() + START_SECONDS
    while not _is_ready():
        if time.monotonic() > deadline:
            raise CommandError(f"the database did not start; see: {engine} logs {name}")
        time.sleep(0.5)


def stop(_: argparse.Namespace) -> None:
    with _one_at_a_time():
        _run(_engine(), "stop", _container())
    print("Stopped. Your documents are kept; use docuparse start to continue.")


def add(options: argparse.Namespace) -> int:
    files = expand(options.files)
    if not files:
        raise CommandError("there is nothing to add there")
    if options.title and len(files) > 1:
        raise CommandError("--title needs a single file")
    return add_files(files, options.client, options.collection, options.title, options.date)


def _client(connection: psycopg.Connection, name: str) -> int:
    client = find_client(connection, name)
    if client is None:
        names = [slug for (slug,) in connection.execute("SELECT slug FROM docuparse.client ORDER BY slug")]
        raise CommandError(f"there is no client {name!r}. Clients: {', '.join(names) or 'none yet'}")
    return client


def list_all(options: argparse.Namespace) -> None:
    with connect_admin() as connection:
        if options.client is None:
            rows = connection.execute(
                "SELECT slug, (SELECT count(*) FROM docuparse.document WHERE client_id = client.id)"
                " FROM docuparse.client ORDER BY slug"
            ).fetchall()
            for slug, count in rows:
                print(f"{printable(slug)}\t{count} documents")
            if not rows:
                print("No clients yet. Add one with: docuparse add --client NAME file.pdf")
            return
        for slug, title, name, dated, version in connection.execute(
            "SELECT document.slug, title, name, document_date, version FROM docuparse.document"
            " JOIN docuparse.collection ON collection.client_id = document.client_id AND collection.id = collection_id"
            " WHERE document.client_id = %s ORDER BY name, title",
            (_client(connection, options.client),),
        ):
            shown = "\t".join(map(printable, (slug, title, name)))
            print(f"{shown}\t{dated or 'no date'}\tversion {version}")


def _remove_client(name: str, confirmed: bool) -> None:
    with connect_admin() as connection:
        client = _client(connection, name)
        (count,) = connection.execute("SELECT count(*) FROM docuparse.document WHERE client_id = %s", (client,)).fetchone()
        if not confirmed:
            question = f"This deletes {printable(name)}, its {count} documents and what it learned. Type its name to go on: "
            try:
                answer = input(question)
            except EOFError:
                answer = ""
            if answer.strip() != name:
                raise CommandError("nothing was removed")
        delete_client(connection, client)
    print(f"Removed {printable(name)} with its {count} documents. Agents connected to it no longer work.")


def remove(options: argparse.Namespace) -> None:
    if options.all == bool(options.documents):
        raise CommandError("name the documents to remove, or use --all to remove the whole client")
    if options.all:
        return _remove_client(options.client, options.yes)
    with connect_admin() as connection:
        client = _client(connection, options.client)
        removed = []
        for document in options.documents:
            deleted = connection.execute(
                "DELETE FROM docuparse.document WHERE client_id = %s AND slug = %s RETURNING title", (client, document)
            ).fetchone()
            if deleted is None:
                raise CommandError(f"{options.client} has no document {document!r}; nothing was removed")
            removed.append(printable(f"Removed {document}: {deleted[0]}"))
        finish(connection, client)
    print("\n".join(removed))


def memory(options: argparse.Namespace) -> None:
    with connect_admin() as connection:
        rows = connection.execute(
            """
            SELECT alias.id, said, means, slug, alias.path, times, confirmed_at::date,
                   EXISTS (SELECT FROM docuparse.section WHERE section.client_id = alias.client_id
                           AND section.document_id = alias.document_id AND section.path = alias.path
                           AND docuparse.stems(search_text) @> docuparse.stems(means))
            FROM docuparse.alias
            JOIN docuparse.document ON document.client_id = alias.client_id AND document.id = document_id
            WHERE alias.client_id = %s ORDER BY alias.id
            """,
            (_client(connection, options.client),),
        ).fetchall()
    for number, said, means, document, path, times, confirmed, backed in rows:
        phrase, place = printable(f'"{said}" means "{means}"'), printable(f"{document} > {path}")
        state = "" if backed else ", not used: the document changed"
        print(f"{number}\t{phrase}\t{place}\ttaught {times}x, last {confirmed}{state}")
    if not rows:
        print("Nothing learned yet. An agent only learns if you connect it with --learn")


def forget(options: argparse.Namespace) -> None:
    with connect_admin() as connection:
        client = _client(connection, options.client)
        rows = connection.execute(
            "DELETE FROM docuparse.alias WHERE client_id = %s AND id = ANY (%s) RETURNING id, said", (client, options.ids)
        ).fetchall()
        if missing := set(options.ids) - {number for number, _ in rows}:
            connection.rollback()
            raise CommandError(f"{options.client} never learned {', '.join(map(str, sorted(missing)))}; nothing was forgotten")
    for number, said in rows:
        print(printable(f'Forgotten {number}: "{said}"'))


def connect(options: argparse.Namespace) -> None:
    with connect_admin() as connection:
        client = _client(connection, options.client)
        password = client_password(client, connection.info.dbname)
    config = settings()
    environment = {"DOCUPARSE_CLIENT_ID": str(client), "DOCUPARSE_CLIENT_PASSWORD": password}
    if options.learn:
        environment["DOCUPARSE_LEARN"] = "on"
    for name in ("DOCUPARSE_DB_HOST", "DOCUPARSE_DB_PORT"):
        if name in config:
            environment[name] = config[name]
    server = {"command": sys.executable, "args": ["-m", "docuparse.server"], "env": environment}
    print(json.dumps({"mcpServers": {f"docuparse-{options.client}": server}}, indent=2, ensure_ascii=False))
    print(
        f"\nPaste it in your agent's MCP configuration. It contains the password of {options.client}, which only"
        " opens its own documents: do not publish it.",
        file=sys.stderr,
    )


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docuparse", description="Search your documents from an AI agent.")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    def command(name: str, action, text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=text, description=text)
        sub.set_defaults(action=action)
        return sub

    command("start", start, "Start the database, or update it after installing a new version")
    command("stop", stop, "Stop the database without deleting anything")
    sub = command("add", add, "Add files or folders, or replace those with the same name")
    sub.add_argument("files", nargs="+", type=Path)
    sub.add_argument("--client", required=True, help="Whose documents they are. Created if it does not exist")
    sub.add_argument("--collection", default="general")
    sub.add_argument("--title", help="Only with a single file. Defaults to the file name")
    sub.add_argument("--date", type=date.fromisoformat, metavar="YYYY-MM-DD", help="Date the documents state")
    sub = command("list", list_all, "List the clients, or the documents of one")
    sub.add_argument("--client")
    sub = command("remove", remove, "Remove documents by the name that list shows")
    sub.add_argument("documents", nargs="*")
    sub.add_argument("--all", action="store_true", help="Remove the client itself, with everything it has")
    sub.add_argument("--yes", action="store_true", help="Do not ask before --all")
    sub.add_argument("--client", required=True)
    sub = command("memory", memory, "Show the words an agent learned for one client")
    sub.add_argument("client")
    sub = command("forget", forget, "Delete learned words by the number that memory shows")
    sub.add_argument("ids", nargs="+", type=int)
    sub.add_argument("--client", required=True)
    sub = command("connect", connect, "Show the configuration to connect an agent to one client")
    sub.add_argument("client")
    sub.add_argument(
        "--learn", action="store_true", help="Let it remember what people call things. Not for agents that talk to the public"
    )

    options = parser.parse_args(arguments)
    try:
        return options.action(options) or 0
    except CommandError as error:
        print(f"error: {error}", file=sys.stderr)
    except psycopg.OperationalError:
        print("error: the database does not answer. Start it with: docuparse start", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
