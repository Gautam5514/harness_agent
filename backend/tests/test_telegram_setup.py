"""One-tap Telegram setup (our setup bot + Telegram Managed Bots), end to end.

Real: Postgres on the Neon dev branch, FastAPI, encryption. Fake: Telegram (FakeBot)
and sign-in (each bearer token is its own user).
    HARNESS_TEST_DB=1 PYTHONPATH=tests .venv/bin/python -m unittest tests.test_telegram_setup -v
"""

import os
import unittest
import uuid
from unittest import mock

from harness import env, setupbot

env.load()
LIVE = os.environ.get("HARNESS_TEST_DB") == "1"
if LIVE and os.environ.get("NEON_BRANCH") == "production":
    raise SystemExit("Refusing to run on the production branch.")

from test_api import FakeBot, key_checker  # noqa: E402
from test_engine import KEY_A  # noqa: E402
from test_isolation import TokenIsUser  # noqa: E402

SETUP_ID = 8000000001
SETUP_TOKEN = f"{SETUP_ID}:" + "S" * 35


class Offline(unittest.TestCase):
    def test_suggested_name_and_username_follow_telegram_rules(self):
        for coach in ("Riya Sharma", "", "  ", "Ünïcødé Ñame", "A" * 80, "राहुल"):
            name, username = setupbot.suggest(coach)
            self.assertTrue(username.endswith("_bot"), username)
            self.assertTrue(5 <= len(username) <= 32, username)
            self.assertRegex(username, r"^[a-z][a-z0-9_]+$")
            self.assertTrue(0 < len(name) <= 64)
        self.assertEqual(setupbot.suggest("Riya Sharma")[0], "Riya's Assistant")
        self.assertTrue(setupbot.suggest("Riya")[1].startswith("riya"))

    def test_description_fits_telegram_limits(self):
        class P:
            niche = "x" * 600
        long, short = setupbot.describe(P())
        self.assertLessEqual(len(long), 512)
        self.assertLessEqual(len(short), 120)

    def test_codes_are_random_and_unambiguous(self):
        codes = {setupbot.new_code() for _ in range(200)}
        self.assertEqual(len(codes), 200)
        self.assertFalse(any(set(c) & set("01OI") for c in codes))


@unittest.skipUnless(LIVE, "set HARNESS_TEST_DB=1 to run against the Neon dev branch")
class OneTap(unittest.TestCase):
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
        FakeBot.sent.clear(), FakeBot.markups.clear(), FakeBot.calls.clear()
        patcher = mock.patch.dict(os.environ, {"HARNESS_SETUP_BOT_TOKEN": SETUP_TOKEN})
        patcher.start()
        self.addCleanup(patcher.stop)

    def coach(self, name="Riya Sharma"):
        token = f"tg-{uuid.uuid4().hex[:12]}"
        r = self.as_(token, "GET", "/api/me")
        self.addCleanup(self.store.delete_coach, r.json()["id"])
        with self.pool.connection() as conn:
            conn.execute("UPDATE coaches SET name = %s WHERE id = %s", (name, r.json()["id"]))
        return token, r.json()["id"]

    def as_(self, token, method, path, **kw):
        return self.client.request(method, path, headers={"Authorization": f"Bearer {token}"}, **kw)

    def setup(self, update, secret=None):
        secret = setupbot.webhook_secret(SETUP_TOKEN) if secret is None else secret
        return self.client.post("/tg/setup", json=update,
                                 headers={"X-Telegram-Bot-Api-Secret-Token": secret})

    def start(self, user, text, n=1):
        return self.setup({"update_id": n, "message": {"message_id": n, "text": text,
                           "from": {"id": user, "is_bot": False, "first_name": "R"},
                           "chat": {"id": user, "type": "private"}}}).json()["outcome"]

    def created(self, user, bot_id, username, n=2):
        return self.setup({"update_id": n, "managed_bot": {
            "user": {"id": user, "is_bot": False, "first_name": "R"},
            "bot": {"id": bot_id, "is_bot": True, "first_name": "Riya's Assistant",
                    "username": username}}}).json()["outcome"]

    def ids(self):
        n = uuid.uuid4().int
        return 5_000_000_000 + n % 1_000_000_000, 7_200_000_000 + n % 10_000_000

    def test_one_tap_creates_pairs_and_configures_the_bot(self):
        coach, cid = self.coach()
        user, bot_id = self.ids()
        self.assertEqual(self.as_(coach, "GET", "/api/bot/setup").json(), {"one_tap": True})

        link = self.as_(coach, "POST", "/api/bot/setup").json()["link"]
        self.assertTrue(link.startswith(f"https://t.me/coach{SETUP_ID}_bot?start="), link)
        code = link.rsplit("=", 1)[1]

        # the setup webhook needs its secret
        self.assertEqual(self.setup({"update_id": 1}, secret="wrong").status_code, 401)
        self.assertEqual(self.setup({"update_id": 1}, secret="").status_code, 401)

        # /start <code> links this Telegram account and offers the create button
        self.assertEqual(self.start(user, f"/start {code}"), "offered")
        markup = [m for b, c, m in FakeBot.markups if c == user][-1]
        button = markup["keyboard"][0][0]["request_managed_bot"]
        self.assertEqual(button["suggested_name"], "Riya's Assistant")
        self.assertTrue(button["suggested_username"].startswith("riya"))

        # Telegram reports the new bot: token fetched, webhook set, paired, configured
        self.assertEqual(self.created(user, bot_id, "riya123_assistant_bot"), "connected")
        self.assertIn((SETUP_ID, "getManagedBotToken", {"user_id": bot_id}), FakeBot.calls)
        url, secret = FakeBot.webhooks[bot_id]
        self.assertEqual(url, f"https://api.example.test/tg/{bot_id}")
        methods = {m for b, m, _ in FakeBot.calls if b == bot_id}
        self.assertTrue({"setMyCommands", "setMyDescription", "setMyShortDescription"} <= methods)
        self.assertEqual(self.as_(coach, "GET", "/api/bot").json(), {
            "username": "riya123_assistant_bot", "status": "active", "paired": True,
            "pairing_link": None, "managed": True})
        self.assertIn("is ready", [t for b, c, t in FakeBot.sent if c == user][-1])
        self.assertEqual(self.store.bot_token(cid), f"{bot_id}:" + "M" * 35)   # stored encrypted
        raw = self.store.pool.connection().__enter__().execute(
            "SELECT token_cipher FROM bots WHERE coach_id = %s", (cid,)).fetchone()
        self.assertNotIn(b"MMMMMMMM", bytes(raw["token_cipher"]))

        # the coach opens the new bot: it already knows them; strangers stay out
        tg = lambda chat, text, n: self.client.post(  # noqa: E731
            f"/tg/{bot_id}", json={"update_id": n, "message": {"message_id": n, "text": text,
                                   "chat": {"id": chat, "type": "private"}}},
            headers={"X-Telegram-Bot-Api-Secret-Token": secret}).json()["outcome"]
        self.assertEqual(tg(user, "/start", 10), "start")
        self.assertEqual(tg(user + 1, "/start", 11), "stranger")

        # a used code doesn't work for someone else; the coach just gets the button again
        self.assertEqual(self.start(user + 2, f"/start {code}", 3), "not-linked")
        self.assertEqual(self.start(user, "hi", 4), "already")

        # Telegram tells us the token changed: refetched, still paired, new webhook secret
        self.assertEqual(self.created(user, bot_id, "riya123_assistant_bot", 5), "updated")
        self.assertNotEqual(FakeBot.webhooks[bot_id][1], secret)
        self.assertTrue(self.as_(coach, "GET", "/api/bot").json()["paired"])

    def test_bots_from_strangers_or_other_coaches_are_ignored(self):
        a, a_id = self.coach("Asha")
        b, b_id = self.coach("Bina")
        user_a, bot_id = self.ids()
        stranger = user_a + 7
        self.assertEqual(self.created(stranger, bot_id, "x_bot"), "unknown-creator")
        self.assertIsNone(self.store.bot_by_telegram_id(bot_id))

        code = self.as_(a, "POST", "/api/bot/setup").json()["link"].rsplit("=", 1)[1]
        self.start(user_a, f"/start {code}")
        self.assertEqual(self.created(user_a, bot_id, "asha_bot"), "connected")

        # B links their own Telegram and claims A's bot id: refused
        user_b = user_a + 9
        code_b = self.as_(b, "POST", "/api/bot/setup").json()["link"].rsplit("=", 1)[1]
        self.start(user_b, f"/start {code_b}", 3)
        self.assertEqual(self.created(user_b, bot_id, "asha_bot", 4), "other-coach")
        self.assertIsNone(self.as_(b, "GET", "/api/bot").json())
        self.assertEqual(self.store.bot_by_telegram_id(bot_id)["coach_id"], a_id)

        # the paste-a-token route refuses the setup bot itself
        r = self.as_(b, "POST", "/api/bot", json={"token": SETUP_TOKEN})
        self.assertEqual(r.status_code, 422)

    def test_without_setup_bot_only_paste_is_offered(self):
        coach, _ = self.coach()
        with mock.patch.dict(os.environ, {"HARNESS_SETUP_BOT_TOKEN": ""}):
            self.assertEqual(self.as_(coach, "GET", "/api/bot/setup").json(), {"one_tap": False})
            self.assertEqual(self.as_(coach, "POST", "/api/bot/setup").status_code, 503)
            self.assertEqual(self.setup({"update_id": 1}).status_code, 401)

    def test_paste_token_still_works_and_is_configured(self):
        coach, _ = self.coach()
        self.as_(coach, "PUT", "/api/profile", json={"niche": "Yoga for seniors"})
        bot_id = self.ids()[1]
        r = self.as_(coach, "POST", "/api/bot", json={"token": f"{bot_id}:" + "P" * 35})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["paired"])
        self.assertIn("start=", r.json()["pairing_link"])
        described = [p for b, m, p in FakeBot.calls if b == bot_id and m == "setMyDescription"]
        self.assertIn("Yoga for seniors", described[0]["description"])


if __name__ == "__main__":
    unittest.main()
