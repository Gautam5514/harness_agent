"""Load local env files for development. In production the host sets real env vars."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = (".env.local", "secrets.env")  # Neon vars, then app secrets; both gitignored


def load(root=ROOT):
    for name in FILES:
        path = Path(root) / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            key, sep, value = line.partition("=")
            key = key.strip().removeprefix("export ").strip()
            if sep and key and not key.startswith("#"):
                os.environ.setdefault(key, value.strip().strip("\"'"))
