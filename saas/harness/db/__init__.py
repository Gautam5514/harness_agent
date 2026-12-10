"""Postgres connection and migrations.

Application traffic uses the pooled DATABASE_URL; migrations use the direct
DATABASE_URL_UNPOOLED, as Neon recommends.
"""

import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

MIGRATIONS = Path(__file__).parent / "migrations"


def connect(url=None, **kw):
    # prepare_threshold=None: the pooled endpoint (PgBouncer, transaction mode)
    # does not keep server-side prepared statements between transactions.
    return psycopg.connect(url or os.environ["DATABASE_URL"], row_factory=dict_row,
                           prepare_threshold=None, **kw)


def pool(url=None, min_size=1, max_size=10):
    return ConnectionPool(url or os.environ["DATABASE_URL"], min_size=min_size,
                          max_size=max_size, open=True,
                          kwargs={"row_factory": dict_row, "prepare_threshold": None})


def migrate(url=None):
    """Apply every migrations/*.sql not applied yet, each in one transaction."""
    url = url or os.environ.get("DATABASE_URL_UNPOOLED") or os.environ["DATABASE_URL"]
    applied = []
    with psycopg.connect(url, autocommit=False) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                     "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        conn.execute("SELECT pg_advisory_xact_lock(4242)")  # one migrator at a time
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        conn.commit()
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name in done:
                continue
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(4242)")
                conn.execute(path.read_text())
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied
