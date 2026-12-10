"""Postgres storage on Neon. Same interface as MemoryStorage, plus coaches, profiles,
encrypted keys and the job queue.

Every query filters by coach_id. Writes to a job or report check that the row
belongs to the coach named in the call.
"""

import json
import logging

import psycopg

from .. import vault
from ..engine import Keys, hint
from ..engine.context import PROVIDERS
from ..profile import CoachProfile
from . import Busy

log = logging.getLogger("harness")


class PostgresStorage:
    def __init__(self, pool, files=None):
        self.pool = pool        # psycopg_pool.ConnectionPool with dict rows
        self.files = files      # harness.files.Files, optional

    # ---------- coaches ----------

    def create_coach(self, email, name="", daily_limit_usd=2.0):
        with self.pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO coaches (email, name, daily_limit_usd) VALUES (lower(%s), %s, %s) "
                "RETURNING id", (email.strip(), name.strip(), daily_limit_usd)).fetchone()
            return str(row["id"])

    def coach(self, coach_id):
        with self.pool.connection() as conn:
            return conn.execute("SELECT id, email, name, plan, daily_limit_usd, timezone "
                                "FROM coaches WHERE id = %s AND deleted_at IS NULL",
                                (coach_id,)).fetchone()

    def daily_limit(self, coach_id):
        row = self.coach(coach_id)
        return float(row["daily_limit_usd"]) if row else 0.0

    def delete_coach(self, coach_id):
        """Removes the coach and everything they own: rows (cascade) and files."""
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM coaches WHERE id = %s", (coach_id,))
        if self.files:
            self.files.delete_prefix(self.files.key(coach_id, "x")[:-1])

    # ---------- profile ----------

    def save_profile(self, coach_id, profile):
        profile = profile if isinstance(profile, CoachProfile) else CoachProfile.from_dict(profile)
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO coach_profiles (coach_id, data) VALUES (%s, %s) "
                "ON CONFLICT (coach_id) DO UPDATE SET data = EXCLUDED.data, updated_at = now()",
                (coach_id, json.dumps(profile.to_dict())))
        return profile

    def profile(self, coach_id):
        with self.pool.connection() as conn:
            row = conn.execute("SELECT data FROM coach_profiles WHERE coach_id = %s",
                               (coach_id,)).fetchone()
        return CoachProfile.from_dict(row["data"]) if row else None

    # ---------- API keys ----------

    def set_key(self, coach_id, provider, key):
        if provider not in PROVIDERS:
            raise ValueError(f"Unknown provider '{provider}'.")
        key = (key or "").strip()
        if len(key) < 16 or any(c.isspace() for c in key):
            raise ValueError("That doesn't look like an API key.")
        cipher, version = vault.encrypt(key, owner=coach_id, purpose=f"api_key:{provider}")
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO api_keys (coach_id, provider, ciphertext, key_version, hint) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (coach_id, provider) DO UPDATE SET "
                "ciphertext = EXCLUDED.ciphertext, key_version = EXCLUDED.key_version, "
                "hint = EXCLUDED.hint, status = 'unchecked', checked_at = NULL, updated_at = now()",
                (coach_id, provider, cipher, version, hint(key)))
        return hint(key)

    def remove_key(self, coach_id, provider):
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM api_keys WHERE coach_id = %s AND provider = %s",
                         (coach_id, provider))

    def key_hints(self, coach_id):
        """What the dashboard shows. Never the key."""
        with self.pool.connection() as conn:
            return conn.execute("SELECT provider, hint, status, checked_at FROM api_keys "
                                "WHERE coach_id = %s ORDER BY provider", (coach_id,)).fetchall()

    def mark_key(self, coach_id, provider, status):
        with self.pool.connection() as conn:
            conn.execute("UPDATE api_keys SET status = %s, checked_at = now() "
                         "WHERE coach_id = %s AND provider = %s", (status, coach_id, provider))

    def keys(self, coach_id):
        """Decrypted keys for one job. Only the worker should call this."""
        with self.pool.connection() as conn:
            rows = conn.execute("SELECT provider, ciphertext, key_version FROM api_keys "
                                "WHERE coach_id = %s AND status <> 'rejected'",
                                (coach_id,)).fetchall()
        return Keys(**{r["provider"]: vault.decrypt(
            r["ciphertext"], r["key_version"], owner=coach_id,
            purpose=f"api_key:{r['provider']}") for r in rows})

    # ---------- jobs: the Storage interface used by run_job ----------

    def begin_job(self, coach_id, kind, args=None, source="api"):
        """Create a job that starts running now (direct, not queued)."""
        try:
            with self.pool.connection() as conn:
                row = conn.execute(
                    "INSERT INTO jobs (coach_id, kind, args, source, status, started_at, attempts) "
                    "VALUES (%s, %s, %s, %s, 'running', now(), 1) RETURNING id",
                    (coach_id, kind, json.dumps(args or {}), source)).fetchone()
                return row["id"]
        except psycopg.errors.UniqueViolation:
            raise Busy("A research job is already running. You'll get the result soon.") from None

    def end_job(self, coach_id, job_id, status, cost_usd, error="", message=""):
        with self.pool.connection() as conn:
            cur = conn.execute(
                "UPDATE jobs SET status = %s, cost_usd = %s, error = %s, message = %s, "
                "finished_at = now() WHERE id = %s AND coach_id = %s",
                (status, round(cost_usd, 4), error[:500], message[:1000], job_id, coach_id))
            if cur.rowcount != 1:
                raise PermissionError("Job belongs to another coach.")

    def seen_keys(self, coach_id):
        with self.pool.connection() as conn:
            return {r["key"] for r in conn.execute(
                "SELECT key FROM findings WHERE coach_id = %s", (coach_id,))}

    def save_report(self, coach_id, job_id, report):
        with self.pool.connection() as conn, conn.transaction():
            owner = conn.execute("SELECT 1 FROM jobs WHERE id = %s AND coach_id = %s",
                                 (job_id, coach_id)).fetchone()
            if not owner:
                raise PermissionError("Job belongs to another coach.")
            report_id = conn.execute(
                "INSERT INTO reports (coach_id, job_id, kind, title, summary, actions, cost_usd) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (coach_id, job_id, report.kind, report.title, report.summary,
                 json.dumps(report.actions), report.cost_usd)).fetchone()["id"]
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO findings (coach_id, report_id, key, kind, title, detail, "
                    "why_it_matters, source_url, source_date, confidence) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (coach_id, key) DO NOTHING",
                    [(coach_id, report_id, f["key"], f["kind"], f["title"], f["detail"],
                      f["why_it_matters"], f["source_url"], f["source_date"], f["confidence"])
                     for f in report.findings])
        if self.files:  # a copy for download; the job still succeeds if this fails
            try:
                key = self.files.put_text(self.files.key(coach_id, "reports", f"{report_id}.md"),
                                          report.to_markdown())
                with self.pool.connection() as conn:
                    conn.execute("UPDATE reports SET file_key = %s WHERE id = %s AND coach_id = %s",
                                 (key, report_id, coach_id))
            except Exception as error:
                log.warning("report %s file upload failed: %s", report_id, type(error).__name__)
        return report_id

    def reports(self, coach_id, limit=50):
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT id, kind, title, summary, actions, cost_usd, file_key, created_at "
                "FROM reports WHERE coach_id = %s ORDER BY created_at DESC, id DESC LIMIT %s",
                (coach_id, limit)).fetchall()

    def report(self, coach_id, report_id):
        with self.pool.connection() as conn:
            row = conn.execute("SELECT * FROM reports WHERE id = %s AND coach_id = %s",
                               (report_id, coach_id)).fetchone()
            if row:
                row["findings"] = conn.execute(
                    "SELECT id, kind, title, detail, why_it_matters, source_url, source_date, "
                    "confidence, feedback FROM findings WHERE report_id = %s AND coach_id = %s "
                    "ORDER BY id", (report_id, coach_id)).fetchall()
            return row

    def spend_on(self, coach_id, day):
        with self.pool.connection() as conn:
            row = conn.execute("SELECT coalesce(sum(cost_usd), 0) AS usd FROM jobs "
                               "WHERE coach_id = %s AND day = %s", (coach_id, day)).fetchone()
            return float(row["usd"])

    # ---------- the queue ----------

    def enqueue(self, coach_id, kind, args=None, source="api", reply_chat_id=None):
        with self.pool.connection() as conn:
            return conn.execute(
                "INSERT INTO jobs (coach_id, kind, args, source, reply_chat_id) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (coach_id, kind, json.dumps(args or {}), source, reply_chat_id)).fetchone()["id"]

    def claim_next(self):
        """Take the oldest queued job whose coach has nothing running. None if idle.

        SKIP LOCKED lets many workers claim in parallel; the unique index on
        running jobs makes a second job for the same coach impossible.
        """
        with self.pool.connection() as conn:
            for _ in range(5):
                try:
                    with conn.transaction():
                        row = conn.execute(
                            "SELECT j.id FROM jobs j WHERE j.status = 'queued' AND NOT EXISTS "
                            "(SELECT 1 FROM jobs r WHERE r.coach_id = j.coach_id "
                            " AND r.status = 'running') "
                            "ORDER BY j.created_at, j.id LIMIT 1 FOR UPDATE SKIP LOCKED").fetchone()
                        if not row:
                            return None
                        return conn.execute(
                            "UPDATE jobs SET status = 'running', started_at = now(), "
                            "attempts = attempts + 1 WHERE id = %s RETURNING id, coach_id, kind, "
                            "args, source, reply_chat_id", (row["id"],)).fetchone()
                except psycopg.errors.UniqueViolation:
                    continue  # another worker started this coach's job first; try the next
            return None

    def job(self, coach_id, job_id):
        with self.pool.connection() as conn:
            return conn.execute("SELECT id, kind, status, cost_usd, message, created_at, "
                                "finished_at FROM jobs WHERE id = %s AND coach_id = %s",
                                (job_id, coach_id)).fetchone()

    def requeue_stuck(self, minutes=15):
        """Jobs left 'running' by a crashed worker go back to the queue (once)."""
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE jobs SET status = CASE WHEN attempts >= 2 THEN 'failed' ELSE 'queued' END, "
                "error = CASE WHEN attempts >= 2 THEN 'stuck' ELSE error END "
                "WHERE status = 'running' AND started_at < now() - make_interval(mins => %s)",
                (minutes,))
