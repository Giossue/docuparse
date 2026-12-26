"""Configuration: the environment first, then one file."""

import os
import secrets
from pathlib import Path

PACKAGE = Path(__file__).parent


def config_file() -> Path:
    """DOCUPARSE_CONFIG, the .env of a source checkout, or the user's configuration folder."""
    if chosen := os.environ.get("DOCUPARSE_CONFIG"):
        return Path(chosen)
    if (PACKAGE.parent / "pyproject.toml").exists():
        return PACKAGE.parent / ".env"
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return folder / "docuparse" / "env"


def settings() -> dict[str, str]:
    file = config_file()
    lines = file.read_text("utf-8").splitlines() if file.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs} | dict(os.environ)


def create_config(port: int) -> Path:
    """Write new random secrets. Never replaces a file: the stored data depends on them."""
    file = config_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "# Contraseñas de DocuParse. Sin este archivo no podrás abrir tus datos: guarda una copia segura.\n"
        f"DOCUPARSE_DB_PASSWORD={secrets.token_urlsafe(24)}\n"
        f"DOCUPARSE_CLIENT_KEY={secrets.token_urlsafe(32)}\n"
        f"DOCUPARSE_DB_PORT={port}\n"
    )
    descriptor = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write(content)
    return file
