"""Integration tests against a real Neon branch (Postgres + Object Storage).

Skipped unless HARNESS_TEST_DB=1. Use a dev branch, never production:
    neon checkout dev --create
    HARNESS_TEST_DB=1 .venv/bin/python -m unittest tests.test_postgres -v
AI calls are faked: no API cost. Every test coach is deleted afterwards.
"""

import base64
import datetime as dt
import json
import os
import secrets
import threading
import unittest
import urllib.request
import uuid
from unittest import mock

from harness import CoachProfile, env, vault
from harness.engine import llm
from harness.storage import Busy

env.load()
LIVE = os.environ.get("HARNESS_TEST_DB") == "1"
if LIVE and os.environ.get("NEON_BRANCH") == "production":
    raise SystemExit("Refusing to run DB tests on the production branch.")

from test_engine import (KEY_A, KEY_B, SUMMARY, FakeAnthropic, finding,  # noqa: E402
                         research_reply, text_reply)


@unittest.skipUnless(LIVE, "set HARNESS_TEST_DB=1 to run against the Neon dev branch")
class Neon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness.db import migrate, pool
        from harness.files import Files
        from harness.storage.postgres import PostgresStorage
        migrate()
        cls.pool = pool(max_size=10)
        cls.files = Files()
        cls.store = PostgresStorage(cls.pool, cls.files)

    @classmethod
    def tearDownClass(cls):
        cls.pool.close()

    def setUp(self):
        FakeAnthropic.made, FakeAnthropic.replies, FakeAnthropic.requests = [], [], []
        patcher = mock.patch.object(llm.anthropic, "Anthropic", FakeAnthropic)
        patcher.start()
        self.addCleanup(patcher.stop)

    def coach(self, keys=True):
        cid = self.store.create_coach(f"test-{uuid.uuid4().hex[:10]}@example.com", "Test")
        self.addCleanup(self.store.delete_coach, cid)
        self.store.save_profile(cid, CoachProfile(niche="Online yoga for seniors"))
        if keys:
            self.store.set_key(cid, "anthropic", KEY_A if keys is True else keys)
        return cid

    def sql(self, query, args=()):
        with self.pool.connection() as conn:
            return conn.execute(query, args).fetchall()

    # ---------- secrets ----------

    def test_vault_binds_owner_and_supports_rotation(self):
        blob, v = vault.encrypt("hello", owner="a", purpose="p")
        self.assertEqual(vault.decrypt(blob, v, owner="a", purpose="p"), "hello")
        with self.assertRaises(vault.SecretError):
            vault.decrypt(blob, v, owner="b", purpose="p")
        new = base64.b64encode(secrets.token_bytes(32)).decode()
        with mock.patch.dict(os.environ, {"HARNESS_MASTER_KEYS":
                                          os.environ["HARNESS_MASTER_KEYS"] + f",{v + 1}:{new}"}):
            blob2, v2 = vault.encrypt("hi", owner="a", purpose="p")
            self.assertEqual(v2, v + 1)
            self.assertEqual(vault.decrypt(blob, v, owner="a", purpose="p"), "hello")

    def test_keys_are_encrypted_and_never_shown(self):
        a, b = self.coach(keys=KEY_A), self.coach(keys=KEY_B)
        [row] = self.sql("SELECT ciphertext, hint FROM api_keys WHERE coach_id = %s", (a,))
        self.assertNotIn(KEY_A.encode(), bytes(row["ciphertext"]))
        self.assertNotIn(KEY_A, json.dumps([dict(r) for r in self.store.key_hints(a)],
                                           default=str))
        self.assertEqual(self.store.keys(a).anthropic, KEY_A)
        self.assertEqual(self.store.keys(b).anthropic, KEY_B)
        # copying A's encrypted key into B's row must not give B a working key
        with self.pool.connection() as conn:
            conn.execute("UPDATE api_keys SET ciphertext = %s WHERE coach_id = %s",
                         (row["ciphertext"], b))
        with self.assertRaises(vault.SecretError):
            self.store.keys(b)
        with self.assertRaises(ValueError):
            self.store.set_key(a, "anthropic", "short")
        with self.assertRaises(ValueError):
            self.store.set_key(a, "evil", KEY_A)

    # ---------- jobs, reports, isolation ----------

    def test_database_allows_one_running_job_per_coach(self):
        a, b = self.coach(), self.coach()
        job = self.store.begin_job(a, "brief")
        with self.assertRaises(Busy):
            self.store.begin_job(a, "brief")
        self.store.begin_job(b, "brief")
        with self.assertRaises(PermissionError):
            self.store.end_job(b, job, "done", 0)
        self.store.end_job(a, job, "done", 0.1234)
        self.store.begin_job(a, "brief")  # free again

    def test_full_run_saves_report_findings_file_and_spend(self):
        from harness.worker import handle
        a = self.coach()
        job_id = self.store.enqueue(a, "brief", {"days": 7})
        job = self.claim_for(a, kind=None)
        self.assertEqual(job["id"], job_id)
        FakeAnthropic.replies = [research_reply([finding(), finding(title="Two", url="https://b.io")]),
                                 text_reply(SUMMARY)]
        result = handle(self.store, job)
        self.assertTrue(result.ok, result.message)

        [listed] = self.store.reports(a)
        full = self.store.report(a, listed["id"])
        self.assertEqual(len(full["findings"]), 2)
        self.assertEqual(full["actions"], ["Cut reels to 15s"])
        self.assertEqual(self.store.job(a, job_id)["status"], "done")
        today = dt.datetime.now(dt.timezone.utc).date()
        self.assertAlmostEqual(self.store.spend_on(a, today), result.cost_usd, places=3)

        # the markdown copy is in the bucket and downloads through a presigned link
        self.assertTrue(full["file_key"].startswith(f"coaches/{a}/reports/"))
        with urllib.request.urlopen(self.files.url(full["file_key"], 60), timeout=30) as r:
            self.assertIn("Reels under 15s", r.read().decode())

        # another coach sees none of it
        b = self.coach()
        self.assertEqual(self.store.reports(b), [])
        self.assertIsNone(self.store.report(b, listed["id"]))
        self.assertEqual(self.store.seen_keys(b), set())
        self.assertIsNone(self.store.job(b, job_id))

        # second brief: same findings are not repeated
        self.claim_for(a, kind="brief")
        FakeAnthropic.replies = [research_reply([finding()]), text_reply(SUMMARY)]
        again = handle(self.store, self.last_claimed)
        self.assertEqual(again.report.findings, [])

    def claim_for(self, coach_id, kind="brief"):
        """claim_next() takes the oldest job across all coaches; tests run alone on
        the dev branch, but to be safe, loop until we get this coach's job."""
        if kind and not self.sql("SELECT 1 FROM jobs WHERE coach_id = %s AND status = 'queued'",
                                 (coach_id,)):
            self.store.enqueue(coach_id, kind, {"days": 7})
        for _ in range(20):
            job = self.store.claim_next()
            if job is None:
                break
            if str(job["coach_id"]) == coach_id:
                self.last_claimed = job
                return job
            self.store.end_job(str(job["coach_id"]), job["id"], "failed", 0, "test-skip")
        self.fail("could not claim the coach's job")

    def test_queue_one_job_per_coach_and_parallel_workers(self):
        a, b = self.coach(), self.coach()
        a1 = self.store.enqueue(a, "brief")
        a2 = self.store.enqueue(a, "question", {"text": "hi"})
        b1 = self.store.enqueue(b, "brief")
        mine = {a1, a2, b1}
        claimed, lock = [], threading.Lock()

        def worker():
            job = self.store.claim_next()
            with lock:
                claimed.append(job)

        threads = [threading.Thread(target=worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        got = [j["id"] for j in claimed if j and j["id"] in mine]
        self.assertEqual(sorted(got), sorted([a1, b1]))  # a2 waits: a1 is running
        self.assertEqual(len(got), len(set(got)))         # nobody claimed twice
        self.store.end_job(a, a1, "done", 0)
        job = None
        for _ in range(10):
            job = self.store.claim_next()
            if job is None or job["id"] == a2:
                break
        self.assertEqual(job["id"], a2)

    def test_refused_job_is_closed_with_a_message(self):
        from harness.worker import handle
        a = self.coach(keys=False)
        self.store.enqueue(a, "brief")
        job = self.claim_for(a, kind=None)
        result = handle(self.store, job)
        self.assertFalse(result.ok)
        row = self.store.job(a, job["id"])
        self.assertEqual(row["status"], "failed")
        self.assertIn("API key", row["message"])

    def test_stuck_jobs_are_requeued_then_failed(self):
        a = self.coach()
        job = self.store.begin_job(a, "brief")
        with self.pool.connection() as conn:
            conn.execute("UPDATE jobs SET started_at = now() - interval '1 hour' WHERE id = %s",
                         (job,))
        self.store.requeue_stuck(15)
        self.assertEqual(self.store.job(a, job)["status"], "queued")
        with self.pool.connection() as conn:
            conn.execute("UPDATE jobs SET status = 'running', attempts = 2, "
                         "started_at = now() - interval '1 hour' WHERE id = %s", (job,))
        self.store.requeue_stuck(15)
        self.assertEqual(self.store.job(a, job)["status"], "failed")

    def test_delete_coach_removes_rows_and_files(self):
        a = self.store.create_coach(f"test-{uuid.uuid4().hex[:10]}@example.com")
        self.store.set_key(a, "anthropic", KEY_A)
        key = self.files.put_text(self.files.key(a, "reports", "1.md"), "x")
        self.store.delete_coach(a)
        self.assertIsNone(self.store.coach(a))
        self.assertEqual(self.sql("SELECT 1 FROM api_keys WHERE coach_id = %s", (a,)), [])
        listed = self.files.s3.list_objects_v2(Bucket=self.files.bucket, Prefix=f"coaches/{a}/")
        self.assertEqual(listed.get("KeyCount", 0), 0, key)

    def test_parallel_first_sign_in_creates_one_coach(self):
        # regression: the dashboard's first load calls several endpoints at once
        sub, email = f"race-{uuid.uuid4()}", f"race-{uuid.uuid4().hex[:8]}@example.com"
        ids, errors = [], []

        def first_request():
            try:
                ids.append(self.store.coach_for_auth(sub, email, "Race"))
            except Exception as error:
                errors.append(error)

        threads = [threading.Thread(target=first_request) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.addCleanup(self.store.delete_coach, ids[0])
        self.assertEqual(errors, [])
        self.assertEqual(len(set(ids)), 1)
        with self.assertRaises(PermissionError):  # another login can't take this email
            self.store.coach_for_auth(f"other-{uuid.uuid4()}", email)

    # ---------- weekly brief ----------

    MONDAY_0930_IST = dt.datetime(2026, 12, 14, 4, 0, tzinfo=dt.timezone.utc)

    def due(self, now, coaches):
        return [str(r["coach_id"]) for r in self.store.enqueue_due_briefs(now)
                if str(r["coach_id"]) in coaches]

    def test_weekly_brief_runs_once_on_its_day_and_hour_in_the_coach_time_zone(self):
        a, early, ny, off, nokey = (self.coach(), self.coach(), self.coach(), self.coach(),
                                    self.coach(keys=False))
        mine = {a, early, ny, off, nokey}
        self.store.set_schedule(a, True, 0, 9, days=7, timezone="Asia/Kolkata")
        self.store.set_schedule(early, True, 0, 10, timezone="Asia/Kolkata")
        self.store.set_schedule(ny, True, 0, 9, timezone="America/New_York")  # still Sunday there
        self.store.set_schedule(off, False, 0, 9, timezone="Asia/Kolkata")
        self.store.set_schedule(nokey, True, 0, 9, timezone="Asia/Kolkata")
        now = self.MONDAY_0930_IST

        self.assertEqual(self.due(now - dt.timedelta(days=1), mine), [])   # Sunday
        self.assertEqual(self.due(now, mine), [a])                          # only a, once
        self.assertEqual(self.due(now + dt.timedelta(minutes=20), mine), [])  # 09:50
        [job] = self.store.open_jobs(a)
        row = self.sql("SELECT kind, args, source FROM jobs WHERE id = %s", (job["id"],))[0]
        self.assertEqual((row["kind"], row["args"], row["source"]), ("brief", {"days": 7}, "schedule"))
        self.assertEqual(self.store.open_jobs(nokey), [])   # no key: skipped, not failed
        self.assertEqual(self.due(now + dt.timedelta(hours=1), mine), [early])  # 10:30 IST
        self.assertEqual(self.due(now + dt.timedelta(hours=14), mine), [ny])    # Mon 09:00 NY
        week = now + dt.timedelta(days=7)
        self.assertEqual(self.due(week, mine), [a])                         # next Monday
        self.assertEqual(set(self.due(week + dt.timedelta(hours=14), mine)), {early, ny})

    def test_weekly_brief_with_parallel_workers_queues_one_job(self):
        a = self.coach()
        self.store.set_schedule(a, True, 0, 9, timezone="Asia/Kolkata")
        found = []
        threads = [threading.Thread(target=lambda: found.extend(self.due(self.MONDAY_0930_IST, {a})))
                   for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(found, [a])
        self.assertEqual(len(self.store.open_jobs(a)), 1)

    def test_schedule_settings(self):
        a = self.coach()
        self.assertEqual(self.store.schedule(a)["enabled"], False)
        saved = self.store.set_schedule(a, True, 4, 18, days=14, timezone="Europe/London")
        self.assertEqual({k: saved[k] for k in ("enabled", "weekday", "hour", "days", "timezone")},
                         {"enabled": True, "weekday": 4, "hour": 18, "days": 14,
                          "timezone": "Europe/London"})
        with self.assertRaises(ValueError):
            self.store.set_schedule(a, True, 0, 9, timezone="Mars/Olympus")

    # ---------- backup ----------

    def drop_schema(self, url, schema):
        import psycopg
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(f'DROP SCHEMA "{schema}" CASCADE')

    def test_backup_restores_every_row_into_an_empty_database(self):
        import tempfile

        from harness.db import MIGRATIONS
        from harness.db.backup import IDENTITY, TABLES, backup, restore
        a = self.coach()
        self.store.set_schedule(a, True, 1, 8)
        self.store.enqueue(a, "brief", {"days": 7})
        schema = f"restore_test_{uuid.uuid4().hex[:8]}"
        url = os.environ.get("DATABASE_URL_UNPOOLED")
        with tempfile.TemporaryDirectory() as folder:
            path, manifest = backup(folder)
            self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
            from harness.db.backup import read
            _, files = read(path)
            self.assertNotIn(KEY_A.encode(), b"".join(files.values()))  # keys stay encrypted
            self.assertIn(a.encode(), files["coaches.csv"])
            import psycopg
            with psycopg.connect(url, autocommit=True) as conn:   # an empty copy of the schema
                conn.execute(f'CREATE SCHEMA "{schema}"')
                self.addCleanup(self.drop_schema, url, schema)
                conn.execute(f'SET search_path TO "{schema}", public')
                conn.execute("CREATE TABLE schema_migrations (name text PRIMARY KEY, "
                             "applied_at timestamptz NOT NULL DEFAULT now())")
                for m in sorted(MIGRATIONS.glob("*.sql")):
                    conn.execute(m.read_text())
                    conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (m.name,))
            restore(path, url=url, schema=schema)
            with self.assertRaises(RuntimeError):     # never on top of existing data
                restore(path, url=url, schema=schema)
        for table in TABLES:
            column = "id" if table == "coaches" else "coach_id"
            ours = self.sql(f"SELECT * FROM {table} WHERE {column} = %s ORDER BY 1, 2", (a,))
            copy = self.sql(f'SELECT * FROM "{schema}".{table} WHERE {column} = %s ORDER BY 1, 2', (a,))
            self.assertEqual(ours, copy, table)
            self.assertEqual(len(self.sql(f'SELECT 1 FROM "{schema}".{table}')),
                             manifest["tables"][table], table)
        self.assertEqual(vault.decrypt(*[(r["ciphertext"], r["key_version"]) for r in self.sql(
            f'SELECT ciphertext, key_version FROM "{schema}".api_keys WHERE coach_id = %s', (a,))][0],
            owner=a, purpose="api_key:anthropic"), KEY_A)
        for table in IDENTITY:  # new rows don't collide with restored ids
            seq = self.sql(f"SELECT pg_get_serial_sequence('\"{schema}\".{table}', 'id') AS s")[0]["s"]
            biggest = self.sql(f'SELECT coalesce(max(id), 0) AS m FROM "{schema}".{table}')[0]["m"]
            self.assertGreater(self.sql("SELECT nextval(%s) AS n", (seq,))[0]["n"], biggest)

    def test_file_keys_cannot_escape_the_coach_folder(self):
        self.assertEqual(self.files.key("c1", "reports", "../../x.md"),
                         "coaches/c1/reports/.._.._x.md")
        with self.assertRaises(ValueError):
            self.files.key("c1", "..")


if __name__ == "__main__":
    unittest.main()
