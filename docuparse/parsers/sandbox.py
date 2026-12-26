"""Run code that opens untrusted files where it can do no harm: no network, secrets or writing."""

import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Sequence
from pathlib import Path

PACKAGE = Path(__file__).parent.parent
TIMEOUT_SECONDS = 120


class SandboxUnavailable(RuntimeError):
    """Files cannot be isolated on this system."""


def isolated_command(command: Sequence[str], file: Path) -> list[str]:
    """`command` with a view of the system limited to Python, this package and one file as /input."""
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        raise SandboxUnavailable(
            "Bubblewrap is needed to open files safely: install the package bubblewrap."
            " For files you trust, set DOCUPARSE_SANDBOX=off."
        )
    arguments = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    for folder in ("/usr", "/lib", "/lib64", "/bin"):
        path = Path(folder)
        if path.is_symlink():
            arguments += ["--symlink", str(path.readlink()), folder]
        elif path.exists():
            arguments += ["--ro-bind", folder, folder]
    # The virtual environment may live beside .env: only its own folders are shown.
    python = {sys.prefix, sys.base_prefix, *(sysconfig.get_path(kind) for kind in ("purelib", "platlib"))}
    for folder in sorted(python):
        if not Path(folder).is_relative_to("/usr"):
            arguments += ["--ro-bind", folder, folder]
    arguments += ["--ro-bind", str(PACKAGE), "/app/docuparse", "--setenv", "PYTHONPATH", "/app"]
    arguments += ["--ro-bind", str(file.resolve()), "/input", "--proc", "/proc", "--dev", "/dev"]
    arguments += ["--remount-ro", "/"]
    return [*arguments, "--chdir", "/", "--", *command]


def run_isolated(command: Sequence[str], file: Path, isolate: bool = True) -> subprocess.CompletedProcess[bytes]:
    if isolate:
        arguments, environment = isolated_command([*command, "/input"], file), {}
    else:
        arguments, environment = [*command, str(file.resolve())], {"PYTHONPATH": str(PACKAGE.parent)}
    # A file instead of a pipe: the worker's own limit on file size then caps its answer.
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            arguments,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.DEVNULL,
        ) as process:
            try:
                process.wait(timeout=TIMEOUT_SECONDS)
            except BaseException:
                process.kill()
                raise
        output.seek(0)
        return subprocess.CompletedProcess(arguments, process.returncode, output.read())
