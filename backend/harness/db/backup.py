"""Our own copy of the app's data, on top of Neon's point-in-time restore.

    python -m harness.db backup [folder]          -> backups/harness-<branch>-<time>.tar.gz
    python -m harness.db restore <file> --yes     into an EMPTY, migrated database

The file holds every app table as CSV from one consistent snapshot. API keys and bot
tokens stay encrypted in it: restoring them needs the same HARNESS_MASTER_KEYS.
Sign-in data (the neon_auth schema: password hashes, sessions, signing keys) is left
out on purpose; Neon's own restore covers it.
"""

import datetime as dt
import io
import json
import os
import tarfile
from pathlib import Path

import psycopg

# parents before children, so foreign keys hold during restore
TABLES = ["coaches", "coach_profiles", "api_keys", "bots", "schedules", "jobs", "reports",
          "findings"]
IDENTITY = ["jobs", "reports", "findings"]


def _url(url=None):
    return url or os.environ.get("DATABASE_URL_UNPOOLED") or os.environ["DATABASE_URL"]


def backup(folder="backups", url=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    branch = os.environ.get("NEON_BRANCH", "db")
    path = folder / f"harness-{branch}-{stamp}.tar.gz"
    manifest = {"created_at": stamp, "branch": branch, "tables": {}}
    with psycopg.connect(_url(url)) as conn:
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ  # one snapshot
        conn.read_only = True
        with conn.transaction():
            manifest["migrations"] = [r[0] for r in conn.execute(
                "SELECT name FROM schema_migrations ORDER BY name")]
            files = {}
            for table in TABLES:
                data = bytearray()
                with conn.cursor().copy(f"COPY (SELECT * FROM {table} ORDER BY 1) TO STDOUT "
                                        "WITH (FORMAT csv, HEADER)") as copy:
                    for chunk in copy:
                        data += chunk
                files[f"{table}.csv"] = bytes(data)
                manifest["tables"][table] = max(0, data.count(b"\n") - 1)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
        files = {"manifest.json": json.dumps(manifest, indent=2).encode(), **files}
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o600
            tar.addfile(info, io.BytesIO(data))
    return path, manifest


def read(path):
    with tarfile.open(path, "r:gz") as tar:
        members = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
    return json.loads(members.pop("manifest.json")), members


def restore(path, url=None, schema=None):
    """Load a backup into empty tables. Refuses if any table already has rows or the
    database is on different migrations than the backup."""
    manifest, files = read(path)
    with psycopg.connect(_url(url)) as conn, conn.transaction():
        if schema:
            conn.execute(f'SET LOCAL search_path TO "{schema}", public')
        here = [r[0] for r in conn.execute("SELECT name FROM schema_migrations ORDER BY name")]
        if here != manifest["migrations"]:
            raise RuntimeError(f"Migrations differ: backup {manifest['migrations']}, database {here}. "
                               "Run `python -m harness.db migrate` to the same version first.")
        for table in TABLES:
            if conn.execute(f"SELECT EXISTS (SELECT 1 FROM {table})").fetchone()[0]:
                raise RuntimeError(f"Table {table} is not empty. Restore only into a new branch.")
        for table in TABLES:
            with conn.cursor().copy(f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER)") as copy:
                copy.write(files[f"{table}.csv"])
        for table in IDENTITY:  # new rows continue after the restored ids
            conn.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                         f"coalesce((SELECT max(id) FROM {table}), 0) + 1, false)")
    return manifest
