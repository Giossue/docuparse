"""Configuration."""

import os
from pathlib import Path

ROOT = Path(__file__).parent.parent


def settings() -> dict[str, str]:
    """Values from .env, overridden by the environment."""
    file = ROOT / ".env"
    lines = file.read_text("utf-8").splitlines() if file.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs} | dict(os.environ)
