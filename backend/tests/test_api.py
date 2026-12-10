"""The API and Telegram webhook end to end, on the Neon dev branch.

Real: Neon Auth sign-in and JWTs, Postgres, Object Storage, FastAPI.
Fake: Telegram (FakeBot) and the AI provider (no cost).
    HARNESS_TEST_DB=1 PYTHONPATH=tests .venv/bin/python -m unittest tests.test_api -v
"""

import os
import unittest
import uuid
from unittest import mock

import httpx

from harness import env
from harness.engine import llm

env.load()
LIVE = os.environ.get("HARNESS_TEST_DB") == "1"
if LIVE and os.environ.get("NEON_BRANCH") == "production":
    raise SystemExit("Refusing to run API tests on the production branch.")

from test_engine import KEY_A, SUMMARY, FakeAnthropic, finding, research_reply, text_reply  # noqa: E402

OWNER, STRANGER = 111111, 222222


class FakeBot:
    """Stands in for harness.telegram.Bot. Shared log of everything 'sent'."""
    sent, webhooks, deleted, calls, markups = [], {}, [], [], []

    def __init__(self, token):
        self.id = int(token.split(":")[0])

    def me(self):
        return {"id": self.id, "is_bot": True, "username": f"coach{self.id}_bot"}

    def call(self, method, **params):
        FakeBot.calls.append((self.id, method, params))
        if method == "getManagedBotToken":
            return f"{params['user_id']}:" + "M" * 35
        return True

    def set_webhook(self, url, secret, updates=("message",)):
        FakeBot.webhooks[self.id] = (url, secret)

    def delete_webhook(self):
        FakeBot.deleted.append(self.id)

    def typing(self, chat_id):
        pass

    def send(self, chat_id, text, html=True, reply_markup=None):
        FakeBot.sent.append((self.id, chat_id, text))
        FakeBot.markups.append((self.id, chat_id, reply_markup))

    def send_document(self, chat_id, name, data, caption=""):
        FakeBot.sent.append((self.id, chat_id, f"[file {name} {len(data)}B]"))


def sign_in():
    """A new Neon Auth user on the dev branch -> JWT."""
    base = os.environ["NEON_AUTH_BASE_URL"].rstrip("/")
    with httpx.Client(timeout=30, headers={"Origin": "http://localhost:3000"}) as c:
        r = c.post(f"{base}/sign-up/email", json={
            "email": f"apitest-{uuid.uuid4().hex[:10]}@example.com",
            "password": "Test-pass-" + uuid.uuid4().hex[:12], "name": "API Test"})
        r.raise_for_status()
        return c.get(f"{base}/token").json()["token"]


def key_checker(provider, key):
    return ("rejected", "Anthropic rejected this key.") if "bad" in key else ("ok", "Key works.")


@unittest.skipUnless(LIVE, "set HARNESS_TEST_DB=1 to run against the Neon dev branch")
class Api(unittest.TestCase):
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
        app = create_app(storage=cls.store, bot_factory=FakeBot, key_checker=key_checker,
                         public_url="https://api.example.test")
        cls.client = TestClient(app)
        cls.tokens = [sign_in(), sign_in()]

    @classmethod
    def tearDownClass(cls):
        cls.pool.close()

    def setUp(self):
        FakeBot.sent.clear()
        FakeAnthropic.made, FakeAnthropic.replies, FakeAnthropic.requests = [], [], []
        patcher = mock.patch.object(llm.anthropic, "Anthropic", FakeAnthropic)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, method, path, who=0, **kw):
        headers = {"Authorization": f"Bearer {self.tokens[who]}"} if who is not None else {}
        return self.client.request(method, path, headers=headers, **kw)

    def coach_id(self, who):
        return self.call("GET", "/api/me", who).json()["id"]

    def cleanup_coach(self, who):
        cid = self.coach_id(who)
        self.addCleanup(lambda: self.store.delete_coach(cid))
        return cid

    def tg(self, bot_id, update, secret=None):
        secret = secret if secret is not None else FakeBot.webhooks[bot_id][1]
        return self.client.post(f"/tg/{bot_id}", json=update,
                                headers={"X-Telegram-Bot-Api-Secret-Token": secret})

    def msg(self, update_id, chat, text):
        return {"update_id": update_id, "message": {"message_id": update_id, "text": text,
                "chat": {"id": chat, "type": "private"}}}

    def replies_to(self, chat):
        return [t for _, c, t in FakeBot.sent if c == chat]

    # ---------- tests ----------

    def test_auth_required(self):
        self.assertEqual(self.call("GET", "/api/me", who=None).status_code, 401)
        r = self.client.get("/api/me", headers={"Authorization": "Bearer not.a.jwt"})
        self.assertEqual(r.status_code, 401)
        tampered = self.tokens[0][:-4] + ("AAAA" if not self.tokens[0].endswith("AAAA") else "BBBB")
        r = self.client.get("/api/me", headers={"Authorization": f"Bearer {tampered}"})
        self.assertEqual(r.status_code, 401)

    def test_full_onboarding_telegram_and_report(self):
        cid = self.cleanup_coach(0)
        me = self.call("GET", "/api/me").json()
        self.assertEqual(me["setup"], {"profile": False, "api_key": False, "telegram": False})

        # profile + key (a rejected key is not stored; the real key never comes back)
        r = self.call("PUT", "/api/profile", json={"niche": "Yoga for seniors in Pune",
                                                    "competitors": ["YogaBar"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.call("PUT", "/api/keys/anthropic", json={"key": "sk-bad-" + "x" * 20}).status_code, 422)
        self.assertEqual(self.call("GET", "/api/keys").json(), [])
        r = self.call("PUT", "/api/keys/anthropic", json={"key": KEY_A})
        self.assertEqual(r.json()["status"], "ok")
        self.assertNotIn(KEY_A, r.text + self.call("GET", "/api/keys").text)

        # connect bot -> webhook set with a secret -> pairing link
        bot_id = 7000000000 + int(uuid.uuid4().int % 100000000)
        token = f"{bot_id}:" + "T" * 35
        r = self.call("POST", "/api/bot", json={"token": token})
        self.assertEqual(r.status_code, 200, r.text)
        url, secret = FakeBot.webhooks[bot_id]
        self.assertEqual(url, f"https://api.example.test/tg/{bot_id}")
        code = r.json()["pairing_link"].rsplit("=", 1)[1]
        self.assertNotIn(token, r.text + self.call("GET", "/api/bot").text)

        # webhook security: unknown bot / wrong or missing secret are refused alike
        self.assertEqual(self.tg(bot_id, self.msg(1, OWNER, "hi"), secret="wrong").status_code, 401)
        self.assertEqual(self.tg(bot_id, self.msg(1, OWNER, "hi"), secret="").status_code, 401)
        self.assertEqual(self.tg(bot_id + 1, self.msg(1, OWNER, "hi"), secret=secret).status_code, 401)

        # pairing: wrong code refused, right code pairs, strangers stay out
        self.assertEqual(self.tg(bot_id, self.msg(10, STRANGER, "/start WRONG123")).json()["outcome"], "not-paired")
        self.assertEqual(self.tg(bot_id, self.msg(11, OWNER, f"/start {code}")).json()["outcome"], "paired")
        self.assertEqual(self.tg(bot_id, self.msg(12, STRANGER, f"/start {code}")).json()["outcome"], "stranger")
        self.assertIn("private assistant", self.replies_to(STRANGER)[-1])
        self.assertTrue(self.call("GET", "/api/me").json()["setup"]["telegram"])

        # a question queues a job; a Telegram retry of the same update does not
        r = self.tg(bot_id, self.msg(13, OWNER, "What are yoga coaches in Pune charging?"))
        self.assertEqual(r.json()["outcome"], "queued")
        self.assertTrue(self.tg(bot_id, self.msg(13, OWNER, "again?")).json()["duplicate"])
        self.assertEqual(len(self.store.open_jobs(cid)), 1)
        self.assertIn("On it", self.replies_to(OWNER)[-1])

        # the worker runs it and the result arrives in Telegram with the file
        from harness.bot import make_notifier
        from harness.worker import handle
        job = self.claim(cid)
        self.assertEqual(job["reply_chat_id"], OWNER)
        FakeAnthropic.replies = [research_reply([finding()]), text_reply(SUMMARY)]
        result = handle(self.store, job, make_notifier(self.store, FakeBot))
        self.assertTrue(result.ok, result.message)
        sent = self.replies_to(OWNER)
        self.assertIn("What to do", sent[-2])
        self.assertTrue(sent[-1].startswith("[file report-"))

        # dashboard sees the report, with a download link
        [listed] = self.call("GET", "/api/reports").json()
        full = self.call("GET", f"/api/reports/{listed['id']}").json()
        self.assertTrue(full["download_url"].startswith("http"))
        fid = full["findings"][0]["id"]
        self.assertEqual(self.call("PUT", f"/api/findings/{fid}/feedback", json={"feedback": "useful"}).status_code, 200)

        # coach B can't see or touch any of it
        self.cleanup_coach(1)
        self.assertEqual(self.call("GET", f"/api/reports/{listed['id']}", who=1).status_code, 404)
        self.assertEqual(self.call("GET", f"/api/jobs/{job['id']}", who=1).status_code, 404)
        self.assertEqual(self.call("PUT", f"/api/findings/{fid}/feedback", who=1,
                                   json={"feedback": "wrong"}).status_code, 404)
        self.assertEqual(self.call("GET", "/api/reports", who=1).json(), [])

        # commands
        self.assertEqual(self.tg(bot_id, self.msg(14, OWNER, "/status")).json()["outcome"], "status")
        self.assertIn("Spend today", self.replies_to(OWNER)[-1])
        self.assertEqual(self.tg(bot_id, self.msg(15, OWNER, "/competitor")).json()["outcome"], "help")

        # at most 3 waiting requests
        for i in range(3):
            self.tg(bot_id, self.msg(20 + i, OWNER, f"Question number {i} about yoga?"))
        self.assertEqual(self.tg(bot_id, self.msg(30, OWNER, "One more question?")).json()["outcome"], "full")
        self.assertEqual(self.call("POST", "/api/jobs", json={"kind": "brief"}).status_code, 429)

        # spend limit reached -> told immediately, nothing queued
        self.call("PUT", "/api/limits", json={"daily_limit_usd": 0})
        for j in self.store.open_jobs(cid):
            self.store.end_job(cid, j["id"], "failed", 0, "test")
        self.assertEqual(self.tg(bot_id, self.msg(31, OWNER, "Another question?")).json()["outcome"], "setup")
        self.assertIn("spend limit", self.replies_to(OWNER)[-1])

        # deleting the account removes the webhook and every row
        self.assertEqual(self.call("DELETE", "/api/me").status_code, 200)
        self.assertIn(bot_id, FakeBot.deleted)
        self.assertIsNone(self.store.coach(cid))
        self.assertEqual(self.tg(bot_id, self.msg(40, OWNER, "hello?"), secret=secret).status_code, 401)

    def test_api_job_needs_setup_and_valid_input(self):
        self.cleanup_coach(1)
        r = self.call("POST", "/api/jobs", who=1, json={"kind": "brief"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("profile", r.json()["detail"])
        self.assertEqual(self.call("POST", "/api/jobs", who=1, json={"kind": "hack"}).status_code, 422)
        self.assertEqual(self.call("PUT", "/api/profile", who=1, json={"niche": "x"}).status_code, 422)
        self.assertEqual(self.call("PUT", "/api/keys/evil", who=1, json={"key": "k" * 20}).status_code, 404)
        self.assertEqual(self.call("POST", "/api/bot", who=1, json={"token": "not-a-token-at-all-x"}).status_code, 422)

    def claim(self, cid):
        for _ in range(20):
            job = self.store.claim_next()
            if job is None:
                break
            if str(job["coach_id"]) == cid:
                return job
            self.store.end_job(str(job["coach_id"]), job["id"], "failed", 0, "test-skip")
        self.fail("job not found")


if __name__ == "__main__":
    unittest.main()
