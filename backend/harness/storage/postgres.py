"""Postgres storage on Neon. Same interface as MemoryStorage, plus coaches, profiles,
encrypted keys and the job queue.

Every query filters by coach_id. Writes to a job or report check that the row
belongs to the coach named in the call.
"""

import datetime as dt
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
            return conn.execute(
                "SELECT j.id, j.kind, j.status, j.cost_usd, j.message, j.created_at, "
                "j.finished_at, r.id AS report_id FROM jobs j "
                "LEFT JOIN reports r ON r.job_id = j.id AND r.coach_id = j.coach_id "
                "WHERE j.id = %s AND j.coach_id = %s", (job_id, coach_id)).fetchone()

    def requeue_stuck(self, minutes=15):
        """Jobs left 'running' by a crashed worker go back to the queue (once)."""
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE jobs SET status = CASE WHEN attempts >= 2 THEN 'failed' ELSE 'queued' END, "
                "error = CASE WHEN attempts >= 2 THEN 'stuck' ELSE error END "
                "WHERE status = 'running' AND started_at < now() - make_interval(mins => %s)",
                (minutes,))

    # ---------- sign-in (Neon Auth) ----------

    def coach_for_auth(self, auth_user_id, email, name="", email_verified=False):
        """The coach for a signed-in Neon Auth user; created on first sign-in.

        An existing coach row with the same email (made by an admin, not yet linked)
        is only taken over when the email is verified, so nobody can claim another
        person's account by signing up with their address.
        """
        with self.pool.connection() as conn:
            row = conn.execute("SELECT id FROM coaches WHERE auth_user_id = %s "
                               "AND deleted_at IS NULL", (auth_user_id,)).fetchone()
            if row:
                return str(row["id"])
            row = conn.execute(
                "INSERT INTO coaches (email, name, auth_user_id) VALUES (lower(%s), %s, %s) "
                "ON CONFLICT (email) DO UPDATE SET auth_user_id = EXCLUDED.auth_user_id "
                "WHERE coaches.auth_user_id IS NULL AND %s RETURNING id",
                (email.strip(), (name or "").strip()[:200], auth_user_id,
                 bool(email_verified))).fetchone()
            if not row:
                # Either a parallel first request for this same user created the row a
                # moment ago (the dashboard loads several things at once), or the
                # email really belongs to a different sign-in account.
                row = conn.execute("SELECT id FROM coaches WHERE auth_user_id = %s "
                                   "AND deleted_at IS NULL", (auth_user_id,)).fetchone()
                if not row:
                    raise PermissionError("This email is already linked to another account.")
            return str(row["id"])

    def set_daily_limit(self, coach_id, usd):
        with self.pool.connection() as conn:
            conn.execute("UPDATE coaches SET daily_limit_usd = %s WHERE id = %s", (usd, coach_id))

    # ---------- Telegram bots ----------

    def connect_bot(self, coach_id, telegram_bot_id, username, token, webhook_secret_hash,
                    pairing_code, managed=False, owner_chat_id=None):
        """Store a coach's bot (token encrypted). With owner_chat_id the bot is paired at
        once (one-tap setup knows who created it); otherwise it waits for the pairing code."""
        cipher, version = vault.encrypt(token, owner=coach_id, purpose="bot_token")
        status = "active" if owner_chat_id else "pending"
        with self.pool.connection() as conn:
            taken = conn.execute("SELECT coach_id FROM bots WHERE telegram_bot_id = %s",
                                 (telegram_bot_id,)).fetchone()
            if taken and str(taken["coach_id"]) != coach_id:
                raise PermissionError("This bot is already connected to another account.")
            conn.execute(
                "INSERT INTO bots (coach_id, telegram_bot_id, username, token_cipher, key_version, "
                "webhook_secret_hash, pairing_code, pairing_created_at, status, owner_chat_id, managed) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, now(), %s, %s, %s) "
                "ON CONFLICT (coach_id) DO UPDATE SET telegram_bot_id = EXCLUDED.telegram_bot_id, "
                "username = EXCLUDED.username, token_cipher = EXCLUDED.token_cipher, "
                "key_version = EXCLUDED.key_version, webhook_secret_hash = EXCLUDED.webhook_secret_hash, "
                "pairing_code = EXCLUDED.pairing_code, pairing_created_at = now(), "
                "owner_chat_id = EXCLUDED.owner_chat_id, status = EXCLUDED.status, "
                "managed = EXCLUDED.managed, last_update_id = NULL",
                (coach_id, telegram_bot_id, username, cipher, version, webhook_secret_hash,
                 pairing_code, status, owner_chat_id, managed))

    def bot(self, coach_id):
        """Bot info for the dashboard. No token."""
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT telegram_bot_id, username, status, owner_chat_id IS NOT NULL AS paired, "
                "pairing_code, managed FROM bots WHERE coach_id = %s", (coach_id,)).fetchone()

    def bot_by_telegram_id(self, telegram_bot_id):
        """For the webhook: the bot row incl. secret hash. Token stays encrypted."""
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT b.coach_id, b.telegram_bot_id, b.username, b.webhook_secret_hash, "
                "b.owner_chat_id, b.pairing_code, b.pairing_created_at, b.status "
                "FROM bots b JOIN coaches c ON c.id = b.coach_id "
                "WHERE b.telegram_bot_id = %s AND c.deleted_at IS NULL",
                (telegram_bot_id,)).fetchone()
        if row:
            row["coach_id"] = str(row["coach_id"])
        return row

    def bot_token(self, coach_id):
        with self.pool.connection() as conn:
            row = conn.execute("SELECT token_cipher, key_version FROM bots WHERE coach_id = %s",
                               (coach_id,)).fetchone()
        if not row:
            return None
        return vault.decrypt(row["token_cipher"], row["key_version"], owner=coach_id,
                             purpose="bot_token")

    def claim_update(self, telegram_bot_id, update_id):
        """True the first time an update_id is seen for a bot; False on Telegram retries."""
        with self.pool.connection() as conn:
            cur = conn.execute(
                "UPDATE bots SET last_update_id = %s WHERE telegram_bot_id = %s "
                "AND (last_update_id IS NULL OR last_update_id < %s)",
                (update_id, telegram_bot_id, update_id))
            return cur.rowcount == 1

    def pair_bot(self, coach_id, chat_id, code):
        """Set the owner chat if the code matches and is under 24 hours old."""
        with self.pool.connection() as conn:
            cur = conn.execute(
                "UPDATE bots SET owner_chat_id = %s, status = 'active', pairing_code = NULL "
                "WHERE coach_id = %s AND owner_chat_id IS NULL AND pairing_code = %s "
                "AND pairing_created_at > now() - interval '24 hours'",
                (chat_id, coach_id, code))
            return cur.rowcount == 1

    def new_pairing_code(self, coach_id, code):
        with self.pool.connection() as conn:
            conn.execute("UPDATE bots SET pairing_code = %s, pairing_created_at = now(), "
                         "owner_chat_id = NULL, status = 'pending' WHERE coach_id = %s",
                         (code, coach_id))

    def disconnect_bot(self, coach_id):
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM bots WHERE coach_id = %s", (coach_id,))

    # ---------- one-tap Telegram setup ----------

    def new_setup_code(self, coach_id, code):
        """A fresh code for t.me/<setup bot>?start=<code>; older ones stop working."""
        with self.pool.connection() as conn, conn.transaction():
            conn.execute("DELETE FROM setup_codes WHERE coach_id = %s OR "
                         "created_at < now() - interval '1 day'", (coach_id,))
            conn.execute("INSERT INTO setup_codes (code, coach_id) VALUES (%s, %s)", (code, coach_id))

    def link_telegram_user(self, code, telegram_user_id, minutes=30):
        """Use a setup code: remember this Telegram account as the coach's. -> coach id or None.
        One Telegram account belongs to one coach; a newer link moves it."""
        with self.pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "DELETE FROM setup_codes WHERE code = %s AND "
                "created_at > now() - make_interval(mins => %s) RETURNING coach_id",
                (code, minutes)).fetchone()
            if not row:
                return None
            conn.execute("UPDATE coaches SET telegram_user_id = NULL "
                         "WHERE telegram_user_id = %s AND id <> %s", (telegram_user_id, row["coach_id"]))
            conn.execute("UPDATE coaches SET telegram_user_id = %s WHERE id = %s",
                         (telegram_user_id, row["coach_id"]))
            return str(row["coach_id"])

    def coach_by_telegram_user(self, telegram_user_id):
        with self.pool.connection() as conn:
            row = conn.execute("SELECT id FROM coaches WHERE telegram_user_id = %s "
                               "AND deleted_at IS NULL", (telegram_user_id,)).fetchone()
        return str(row["id"]) if row else None

    # ---------- weekly brief ----------

    def schedule(self, coach_id):
        """The coach's weekly brief settings, in their own time zone."""
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT s.enabled, s.weekday, s.hour, s.args, s.last_run_on, c.timezone "
                "FROM coaches c LEFT JOIN schedules s ON s.coach_id = c.id AND s.kind = 'brief' "
                "WHERE c.id = %s AND c.deleted_at IS NULL", (coach_id,)).fetchone()
        if not row:
            return None
        return {"enabled": bool(row["enabled"]), "weekday": row["weekday"] if row["weekday"] is not None else 0,
                "hour": row["hour"] if row["hour"] is not None else 9,
                "days": int((row["args"] or {}).get("days", 7)), "timezone": row["timezone"],
                "last_run_on": row["last_run_on"]}

    def set_schedule(self, coach_id, enabled, weekday, hour, days=7, timezone=None):
        with self.pool.connection() as conn, conn.transaction():
            if timezone:
                known = conn.execute("SELECT 1 FROM pg_timezone_names WHERE name = %s",
                                     (timezone,)).fetchone()
                if not known:
                    raise ValueError(f"Unknown time zone '{timezone}'.")
                conn.execute("UPDATE coaches SET timezone = %s WHERE id = %s", (timezone, coach_id))
            conn.execute(
                "INSERT INTO schedules (coach_id, kind, weekday, hour, args, enabled) "
                "VALUES (%s, 'brief', %s, %s, %s, %s) ON CONFLICT (coach_id, kind) DO UPDATE SET "
                "weekday = EXCLUDED.weekday, hour = EXCLUDED.hour, args = EXCLUDED.args, "
                "enabled = EXCLUDED.enabled",
                (coach_id, weekday, hour, json.dumps({"days": days}), bool(enabled)))
        return self.schedule(coach_id)

    def enqueue_due_briefs(self, now=None):
        """Queue this week's brief for every coach whose day and hour have come.

        Runs from the worker every minute. last_run_on makes it once a week even with
        many workers (SKIP LOCKED) or restarts. Coaches without a profile or a usable
        key are skipped for that week; so is anyone with 3 requests already waiting.
        """
        with self.pool.connection() as conn, conn.transaction():
            rows = conn.execute(
                """
                WITH due AS (
                    SELECT s.coach_id, (%(now)s AT TIME ZONE c.timezone)::date AS local_day
                    FROM schedules s JOIN coaches c ON c.id = s.coach_id
                    WHERE s.kind = 'brief' AND s.enabled AND c.deleted_at IS NULL
                      AND extract(isodow FROM %(now)s AT TIME ZONE c.timezone)::int - 1 = s.weekday
                      AND extract(hour FROM %(now)s AT TIME ZONE c.timezone)::int >= s.hour
                      AND (s.last_run_on IS NULL
                           OR s.last_run_on < (%(now)s AT TIME ZONE c.timezone)::date)
                    FOR UPDATE OF s SKIP LOCKED
                ), marked AS (
                    UPDATE schedules s SET last_run_on = due.local_day FROM due
                    WHERE s.coach_id = due.coach_id AND s.kind = 'brief'
                    RETURNING s.coach_id, s.args
                )
                INSERT INTO jobs (coach_id, kind, args, source)
                SELECT m.coach_id, 'brief', m.args, 'schedule' FROM marked m
                WHERE EXISTS (SELECT 1 FROM coach_profiles p WHERE p.coach_id = m.coach_id)
                  AND EXISTS (SELECT 1 FROM api_keys k WHERE k.coach_id = m.coach_id
                              AND k.status <> 'rejected')
                  AND (SELECT count(*) FROM jobs j WHERE j.coach_id = m.coach_id
                       AND j.status IN ('queued', 'running')) < 3
                RETURNING id, coach_id
                """, {"now": now or dt.datetime.now(dt.timezone.utc)}).fetchall()
        return rows

    # ---------- dashboard helpers ----------

    def open_jobs(self, coach_id):
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT id, kind, status, created_at FROM jobs WHERE coach_id = %s "
                "AND status IN ('queued', 'running') ORDER BY id", (coach_id,)).fetchall()

    def set_feedback(self, coach_id, finding_id, feedback):
        if feedback not in ("useful", "wrong", None):
            raise ValueError("feedback must be 'useful' or 'wrong'.")
        with self.pool.connection() as conn:
            cur = conn.execute("UPDATE findings SET feedback = %s, feedback_at = now() "
                               "WHERE id = %s AND coach_id = %s", (feedback, finding_id, coach_id))
            return cur.rowcount == 1
