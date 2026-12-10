"""Offline: error reports never carry secrets; the worker sweep survives DB errors."""

import json
import os
import unittest
from unittest import mock

from harness import monitoring, worker

KEY = "sk-ant-api03-" + "Z" * 40
BOT = "7123456789:" + "Q" * 35
JWT = "eyJhbGciOiJFZERTQSJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJlX2hlcmU"


class Scrub(unittest.TestCase):
    def test_event_loses_request_user_vars_and_secrets(self):
        event = {
            "request": {"headers": {"Authorization": f"Bearer {JWT}"}, "data": {"key": KEY}},
            "user": {"email": "coach@example.com"},
            "exception": {"values": [{"value": f"bad key {KEY}", "stacktrace": {"frames": [
                {"function": "put_key", "vars": {"key": KEY}}]}}]},
            "breadcrumbs": {"values": [{"data": {"url": f"https://api.telegram.org/bot{BOT}/sendMessage"}}]},
            "extra": {"db": "postgresql://user:pass@host/db"},
        }
        out = json.dumps(monitoring.scrub(event))
        for secret in (KEY, BOT, JWT, "user:pass", "coach@example.com", "Authorization"):
            self.assertNotIn(secret, out)
        self.assertIn("put_key", out)          # still useful for debugging
        self.assertIn("[hidden]", out)

    def test_breadcrumb_masked(self):
        crumb = monitoring.scrub_breadcrumb({"message": f"POST /bot{BOT}/getMe"})
        self.assertNotIn(BOT, crumb["message"])

    def test_off_without_dsn(self):
        with mock.patch.dict(os.environ, {"SENTRY_DSN": ""}):
            self.assertFalse(monitoring.setup("test"))
            monitoring.checkin()   # no-op, no error


class Sweep(unittest.TestCase):
    def test_one_failing_task_does_not_stop_the_other(self):
        calls = []

        class Store:
            def requeue_stuck(self):
                calls.append("requeue")
                raise ConnectionError("db down")

            def enqueue_due_briefs(self):
                calls.append("briefs")
                return []

        with self.assertLogs("harness", "ERROR"):
            worker.sweep(Store())
        self.assertEqual(calls, ["requeue", "briefs"])


if __name__ == "__main__":
    unittest.main()
