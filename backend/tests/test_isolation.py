"""Tenant isolation: coach B must never see or change anything of coach A.

Calls every dashboard endpoint as coach B against coach A's ids, on the Neon dev
branch, then checks that every row of A in every coach-owned table is unchanged.
Sign-in is faked (each token is its own user); everything else is real.
    HARNESS_TEST_DB=1 PYTHONPATH=tests .venv/bin/python -m unittest tests.test_isolation -v
"""

import os
import unittest
import uuid
from unittest import mock

from harness import env
from harness.engine import llm

env.load()
LIVE = os.environ.get("HARNESS_TEST_DB") == "1"
if LIVE and os.environ.get("NEON_BRANCH") == "production":
    raise SystemExit("Refusing to run isolation tests on the production branch.")

from test_api import FakeBot, key_checker  # noqa: E402
from test_engine import KEY_A, KEY_B, SUMMARY, FakeAnthropic, finding, research_reply, text_reply  # noqa: E402

TABLES = ["coaches", "coach_profiles", "api_keys", "bots", "jobs", "reports", "findings", "schedules"]


class TokenIsUser:
    """Fake Neon Auth: the bearer token is the user id."""
    def verify(self, token):
        return {"sub": token, "email": f"{token}@example.com", "name": token}


@unittest.skipUnless(LIVE, "set HARNESS_TEST_DB=1 to run against the Neon dev branch")
class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from harness.api import create_app
        from harness.db import migrate, pool
        from harness.files import Files
        from harness.storage.postgres import PostgresStorage
        migrate()
        cls.pool = pool(max_size=5)
        cls.store = PostgresStorage(cls.pool, Files())
        cls.client = TestClient(create_app(storage=cls.store, verifier=TokenIsUser(),
                                           bot_factory=FakeBot, key_checker=key_checker,
                                           public_url="https://api.example.test"))

    @classmethod
    def tearDownClass(cls):
        cls.pool.close()

    def setUp(self):
        patcher = mock.patch.object(llm.anthropic, "Anthropic", FakeAnthropic)
        patcher.start()
        self.addCleanup(patcher.stop)

    def user(self):
        token = f"iso-{uuid.uuid4().hex[:12]}"
        cid = self.as_(token, "GET", "/api/me").json()["id"]
        self.addCleanup(self.store.delete_coach, cid)
        return token, cid

    def as_(self, token, method, path, **kw):
        return self.client.request(method, path, headers={"Authorization": f"Bearer {token}"}, **kw)

    def rows_of(self, cid):
        """Every row coach A owns, in every coach-owned table."""
        out = {}
        with self.pool.connection() as conn:
            for table in TABLES:
                column = "id" if table == "coaches" else "coach_id"
                out[table] = conn.execute(f"SELECT * FROM {table} WHERE {column} = %s "
                                          "ORDER BY 1, 2", (cid,)).fetchall()
        return out

    def run_one_job(self, cid, url="https://example.com/a"):
        from harness.worker import handle
        job = self.store.claim_next()
        self.assertEqual(str(job["coach_id"]), cid)
        FakeAnthropic.replies = [research_reply([finding(url=url)]), text_reply(SUMMARY)]
        result = handle(self.store, job)
        self.assertTrue(result.ok, result.message)
        return job["id"]

    def test_coach_b_cannot_see_or_change_anything_of_coach_a(self):
        a, a_id = self.user()
        b, b_id = self.user()

        # coach A: profile, key, Telegram bot, weekly brief, one finished report
        self.as_(a, "PUT", "/api/profile", json={"niche": "Strength coaching for women 40+"})
        self.as_(a, "PUT", "/api/keys/anthropic", json={"key": KEY_A})
        bot_id = 7100000000 + int(uuid.uuid4().int % 10000000)
        a_token = f"{bot_id}:" + "A" * 35
        self.assertEqual(self.as_(a, "POST", "/api/bot", json={"token": a_token}).status_code, 200)
        self.as_(a, "PUT", "/api/schedule", json={"enabled": True, "weekday": 2, "hour": 7})
        job = self.as_(a, "POST", "/api/jobs", json={"kind": "question",
                                                      "text": "What do 40+ women want from coaching?"})
        self.assertEqual(job.status_code, 202, job.text)
        job_id = self.run_one_job(a_id)
        [report] = self.as_(a, "GET", "/api/reports").json()
        finding_id = self.as_(a, "GET", f"/api/reports/{report['id']}").json()["findings"][0]["id"]
        before = self.rows_of(a_id)
        self.assertTrue(all(before[t] for t in TABLES), {t: len(r) for t, r in before.items()})

        # coach B reads: sees only their own empty account
        self.assertEqual(self.as_(b, "GET", "/api/me").json()["id"], b_id)
        self.assertIsNone(self.as_(b, "GET", "/api/profile").json())
        self.assertEqual(self.as_(b, "GET", "/api/keys").json(), [])
        self.assertIsNone(self.as_(b, "GET", "/api/bot").json())
        self.assertFalse(self.as_(b, "GET", "/api/schedule").json()["enabled"])
        self.assertEqual(self.as_(b, "GET", "/api/reports").json(), [])
        for path in (f"/api/reports/{report['id']}", f"/api/jobs/{job_id}"):
            self.assertEqual(self.as_(b, "GET", path).status_code, 404, path)

        # coach B writes aimed at A's things: refused or only touch B
        self.assertEqual(self.as_(b, "PUT", f"/api/findings/{finding_id}/feedback",
                                  json={"feedback": "wrong"}).status_code, 404)
        self.assertEqual(self.as_(b, "POST", "/api/bot", json={"token": a_token}).status_code, 409)
        self.assertEqual(self.as_(b, "POST", "/api/bot/pairing").status_code, 404)
        for method, path, body in [("DELETE", "/api/keys/anthropic", None), ("DELETE", "/api/bot", None),
                                   ("PUT", "/api/schedule", {"enabled": False}),
                                   ("PUT", "/api/limits", {"daily_limit_usd": 7}),
                                   ("PUT", "/api/profile", {"niche": "Something else entirely"}),
                                   ("PUT", "/api/keys/anthropic", {"key": KEY_B})]:
            self.assertLess(self.as_(b, method, path, json=body).status_code, 500, path)

        # B's own research does not use or hide A's findings ("only what's new" is per coach)
        r = self.as_(b, "POST", "/api/jobs", json={"kind": "question", "text": "Same question as A?"})
        self.assertEqual(r.status_code, 202, r.text)
        self.run_one_job(b_id)
        [b_report] = self.as_(b, "GET", "/api/reports").json()
        b_full = self.as_(b, "GET", f"/api/reports/{b_report['id']}").json()
        self.assertEqual(len(b_full["findings"]), 1)          # same finding is new for B
        self.assertNotEqual(b_full["findings"][0]["id"], finding_id)

        # B deletes their account: A is untouched, row for row
        self.assertEqual(self.as_(b, "DELETE", "/api/me").status_code, 200)
        self.assertIsNone(self.store.coach(b_id))
        self.assertEqual(self.rows_of(a_id), before)


if __name__ == "__main__":
    unittest.main()
