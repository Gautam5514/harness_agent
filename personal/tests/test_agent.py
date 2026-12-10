"""Offline tests: no API calls, no emails, no Telegram messages, no real data touched.

Run:  .venv/bin/python -m unittest discover -s tests -v
"""

import datetime as dt
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent  # noqa: E402
import bot  # noqa: E402
import providers  # noqa: E402
import resume  # noqa: E402

TODAY = str(dt.date.today())
JOB_SCHEMA = agent.obj(company=agent.STR, title=agent.STR, apply_url=agent.STR,
                       match_score=agent.INT, min_years_required=agent.INT)


def config(**email):
    return {
        "agent": {"model": "claude-sonnet-5-5", "effort": "low", "max_searches": 6,
                  "providers": ["anthropic"], "tasks": ["jobs"]},
        "profile": {"name": "Test User", "target_role": "Backend", "experience_years": "1",
                    "skills": ["Python"], "location": "Remote", "built": [], "links": []},
        "volume": {"daily_target": 0, "max_batches": 2, "daily_budget_usd": 5},
        "jobs": {"sources": [], "max_results": 3, "min_score_to_email": 85,
                 "min_score_to_list": 75, "max_years_required": 2, "max_tailored_resumes": 0},
        "outreach": {"focus": "x", "max_results": 3},
        "email": {"auto_send": False, "daily_limit": 3, "send_gap_seconds": 0,
                  "send_from": "", "contact_email": "me@example.com",
                  "exclude_companies": ["Triple Hash"], "send_report_to_me": False, **email},
    }


def draft(id, company, to, status="pending", verified=True, hold="", sent=""):
    return {"id": id, "kind": "job", "company": company, "to": to, "source_url": "https://x",
            "verified": verified, "subject": "s", "body": "b", "status": status, "hold": hold,
            "resume": "/nonexistent.pdf", "created": TODAY, "sent": sent}


class Sandbox(unittest.TestCase):
    """Every test gets its own data folder; network, email and Claude are blocked."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "data").mkdir()
        patches = {
            (agent, "STATE_FILE"): self.tmp / "data" / "state.json",
            (agent, "REPORTS"): self.tmp / "reports",
            (agent, "ERROR_LOG"): self.tmp / "data" / "errors.log",
            (agent, "LOCK_FILE"): self.tmp / "data" / "run.lock",
            (agent, "BOT_SPEND_FILE"): self.tmp / "data" / "bot_spend.json",
            (bot, "DATA"): self.tmp / "data",
            (bot, "BOT_FILE"): self.tmp / "data" / "telegram.json",
        }
        for (module, name), value in patches.items():
            p = mock.patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.sent = []
        for target, effect in [
            ("agent.deliver", lambda *a, **k: self.sent.append(a)),
            ("anthropic.Anthropic", AssertionError("no real Claude calls in tests")),
            ("urllib.request.urlopen", AssertionError("no network in tests")),
        ]:
            p = mock.patch(target, side_effect=effect)
            p.start()
            self.addCleanup(p.stop)

    def state(self, **extra):
        s = {"seen_jobs": [], "drafts": [], "next_id": 1, **extra}
        agent.save_state(s)
        return s


class CleanItems(unittest.TestCase):
    def test_json_string_is_parsed(self):
        raw = json.dumps([{"company": "A", "match_score": "90"}])
        items = agent.clean_items(raw, JOB_SCHEMA)
        self.assertEqual(items[0]["company"], "A")
        self.assertEqual(items[0]["match_score"], 90)

    def test_strings_and_junk_are_dropped_or_parsed(self):
        items = agent.clean_items(["oops", 5, None, json.dumps({"company": "B"})], JOB_SCHEMA)
        self.assertEqual([i["company"] for i in items], ["B"])

    def test_missing_and_bad_fields_get_defaults(self):
        item = agent.clean_items([{"company": None, "match_score": "n/a"}], JOB_SCHEMA)[0]
        self.assertEqual(item, {"company": "", "title": "", "apply_url": "",
                                "match_score": 0, "min_years_required": 0})

    def test_wrapper_dict_and_garbage(self):
        self.assertEqual(len(agent.clean_items({"items": [{"company": "C"}]}, JOB_SCHEMA)), 1)
        self.assertEqual(agent.clean_items("not json", JOB_SCHEMA), [])
        self.assertEqual(agent.clean_items(42, JOB_SCHEMA), [])

    def test_research_survives_string_items(self):
        """The old crash: save_results gave items as a JSON string."""
        block = SimpleNamespace(type="tool_use", name="save_results",
                                input={"items": json.dumps([{"company": "D"}])})
        response = SimpleNamespace(content=[block])
        cfg = config()
        with mock.patch.object(agent, "ask_claude", return_value=response), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
            items = agent.research(cfg, "task", JOB_SCHEMA)
        self.assertEqual(items[0]["company"], "D")


class Rules(unittest.TestCase):
    def test_best_fits(self):
        items = [{"match_score": 90, "min_years_required": 1},
                 {"match_score": 95, "min_years_required": 5},
                 {"match_score": 70, "min_years_required": 0},
                 {"match_score": 99, "min_years_required": 0}]
        fits = agent.best_fits(config(), items, 85)
        self.assertEqual([f["match_score"] for f in fits], [99, 90])

    def test_excluded_company_by_name_or_domain(self):
        cfg = config()
        self.assertTrue(agent.is_excluded(cfg, "Triple-Hash Pvt Ltd"))
        self.assertTrue(agent.is_excluded(cfg, "Acme", "hr@triplehash.in"))
        self.assertFalse(agent.is_excluded(cfg, "Acme", "hr@acme.com"))

    def test_already_contacted(self):
        s = {"drafts": [draft(1, "Acme", "hr@acme.com", status="discarded")]}
        self.assertTrue(agent.already_contacted(s, " acme ", "x@y.com"))
        self.assertTrue(agent.already_contacted(s, "Other", "HR@ACME.COM"))
        self.assertFalse(agent.already_contacted(s, "Other", "a@b.com"))

    def test_signature(self):
        self.assertIn("me@example.com", agent.signature(config()))


class Drafts(Sandbox):
    def make(self, targets, cfg=None, sent_today=0):
        cfg = cfg or config()
        state = self.state(drafts=[draft(90 + i, f"Old{i}", f"o{i}@old.com", status="sent",
                                         sent=TODAY) for i in range(sent_today)])
        written = {i: {"index": i, "subject": f"Subj {i}", "body": "Hello"} for i in range(10)}
        with mock.patch.object(agent, "tailor_resume", return_value=("/r.pdf", {}, "")), \
                mock.patch.object(agent, "write_drafts", return_value=written), \
                mock.patch.object(agent, "check_drafts", return_value={}), \
                mock.patch.object(agent, "email_is_published", return_value=True):
            return agent.add_drafts(cfg, state, targets, "purpose", "job"), state

    def target(self, company, email):
        return {"company": company, "email": email, "source_url": "https://x"}

    def test_filters_invalid_excluded_and_duplicate(self):
        added, state = self.make([
            self.target("Good", "jobs@good.com"),
            self.target("good", "other@good.com"),        # same company again
            self.target("Bad", "not-an-email"),
            self.target("Triple Hash", "hr@triplehash.in"),  # never contact
        ])
        self.assertEqual([d["company"] for d in added], ["Good"])
        self.assertEqual(json.loads(agent.STATE_FILE.read_text())["drafts"][-1]["company"], "Good")

    def test_daily_limit(self):
        added, _ = self.make([self.target(f"C{i}", f"a@c{i}.com") for i in range(5)], sent_today=2)
        self.assertEqual(len(added), 1)  # limit 3, 2 already sent today


class Sending(Sandbox):
    def test_send_marks_sent_once(self):
        s = self.state(drafts=[draft(1, "Acme", "hr@acme.com")])
        self.assertTrue(agent.send_draft(config(), s, s["drafts"][0]))
        self.assertFalse(agent.send_draft(config(), s, s["drafts"][0]))  # already sent
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(json.loads(agent.STATE_FILE.read_text())["drafts"][0]["status"], "sent")

    def test_limit_excluded_and_wrong_sender(self):
        s = self.state(drafts=[draft(i, f"S{i}", f"a@s{i}.com", status="sent", sent=TODAY)
                               for i in range(3)] + [draft(9, "Acme", "hr@acme.com")])
        self.assertFalse(agent.send_draft(config(), s, s["drafts"][-1]))
        s2 = self.state(drafts=[draft(1, "Triple Hash", "hr@th.com")])
        self.assertFalse(agent.send_draft(config(), s2, s2["drafts"][0]))
        s3 = self.state(drafts=[draft(1, "Acme", "hr@acme.com")])
        with mock.patch.dict(os.environ, {"GMAIL_ADDRESS": "wrong@gmail.com"}):
            with self.assertRaises(RuntimeError):
                agent.send_draft(config(send_from="right@gmail.com"), s3, s3["drafts"][0])
        self.assertEqual(self.sent, [])

    def test_send_pending_only_verified_and_unheld(self):
        s = self.state(drafts=[draft(1, "A", "a@a.com"), draft(2, "B", "b@b.com", verified=False),
                               draft(3, "C", "c@c.com", hold="claim not in resume")])
        agent.send_pending(config(auto_send=False), s)
        self.assertEqual(self.sent, [])
        agent.send_pending(config(auto_send=True), s)
        self.assertEqual([a[0] for a in self.sent], ["a@a.com"])


class RunLoop(Sandbox):
    def run_with(self, tasks, cfg=None):
        cfg = cfg or config()
        self.state()
        with mock.patch.dict(agent.TASKS, tasks, clear=False):
            try:
                agent.run(cfg, list(tasks))
            except SystemExit as exit_:
                return str(exit_)
        return ""

    def report(self):
        return next(agent.REPORTS.glob("*.md")).read_text()

    def test_crash_is_logged_with_traceback_and_others_continue(self):
        def boom(config, state):
            item = "a string where a dict was expected"
            return item["key"]  # the TypeError seen in production
        exit_ = self.run_with({"clothes": boom,
                               "trends": lambda c, s: ("## Trends ok", [])})
        self.assertIn("Failed tasks: clothes", exit_)
        report = self.report()
        self.assertIn("## clothes: FAILED", report)
        self.assertIn("test_agent.py:", report)
        self.assertIn("## Trends ok", report)
        self.assertIn("Traceback", agent.ERROR_LOG.read_text())

    def test_budget_stops_the_run(self):
        self.state()
        agent.BOT_SPEND_FILE.write_text(json.dumps({TODAY: 9}))
        called = []
        with mock.patch.dict(agent.TASKS, {"trends": lambda c, s: called.append(1) or ("t", [])}):
            agent.run(config(), ["trends"])
        self.assertEqual(called, [])
        self.assertIn("daily budget", self.report())

    def test_second_run_is_refused_while_one_is_running(self):
        with agent.state_lock():
            with self.assertRaises(agent.Busy):
                agent.run(config(), ["trends"])
        with agent.state_lock():  # released afterwards
            pass

    def test_report_email_failure_does_not_crash(self):
        self.sent_error = None
        with mock.patch("agent.deliver", side_effect=OSError("smtp down")), \
                mock.patch.object(agent, "smtp_credentials", return_value=("a", "b")):
            exit_ = self.run_with({"trends": lambda c, s: ("ok", [])},
                                  config(send_report_to_me=True))
        self.assertEqual(exit_, "")


class EmailCheck(unittest.TestCase):
    def test_email_must_be_on_the_page(self):
        page = b"<html>Write to <b>jobs&#64;acme.com</b> to apply</html>"

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(page)

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/careers"
        try:
            self.assertTrue(agent.email_is_published("jobs@acme.com", url))
            self.assertFalse(agent.email_is_published("ceo@acme.com", url))
            self.assertFalse(agent.email_is_published("jobs@acme.com", "ftp://x"))
            self.assertFalse(agent.email_is_published("a@b.com", "https://www.linkedin.com/x"))
        finally:
            server.shutdown()


class ResumeSafety(unittest.TestCase):
    def test_rewrite_cannot_add_numbers_terms_or_links(self):
        vocab = resume.words("Built APIs with Python and FastAPI")
        old = "Built APIs with Python"
        self.assertEqual(resume.safe_rewrite("Built 10x faster APIs", old, vocab), old)
        self.assertEqual(resume.safe_rewrite("Built APIs with Kubernetes", old, vocab), old)
        self.assertEqual(resume.safe_rewrite("See https://x.com", old, vocab), old)
        self.assertEqual(resume.safe_rewrite("Built Python APIs", old, vocab), "Built Python APIs")

    def test_identity_edits_keep_every_variant(self):
        for name, variant in resume.C.VARIANTS.items():
            edits = {"variant": name, "summary": variant["summary"],
                     "skills": [{"category": c, "items": i} for c, i in variant["skills"]],
                     "work": [{"index": i, "text": t} for i, t in enumerate(variant["work"]["bullets"])],
                     "projects": [{"name": p["name"], "bullets": [{"index": i, "text": t}
                                  for i, t in enumerate(p["bullets"])]} for p in variant["projects"]],
                     "cover_note": ""}
            self.assertEqual(resume.apply(edits)["summary"], variant["summary"], name)

    def test_dropped_bullet_keeps_original(self):
        bullets = ["one", "two"]
        self.assertEqual(resume.reorder(bullets, [{"index": 0, "text": "x"}], set()), bullets)


class Providers(unittest.TestCase):
    def test_order(self):
        cfg = config()
        cfg["agent"]["providers"] = ["anthropic", "groq"]
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "", "GROQ_API_KEY": "k"}):
            self.assertEqual(providers.order(cfg), ["groq"])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "", "GROQ_API_KEY": ""}):
            with self.assertRaises(providers.ProviderError):
                providers.order(cfg)

    def test_chat_reports_tool_errors_to_the_model(self):
        replies = iter([
            {"tool_calls": [{"id": "1", "function": {"name": "t", "arguments": "{bad json"}}]},
            {"content": "done"},
        ])
        seen = []
        with mock.patch.object(providers, "complete",
                               side_effect=lambda c, n, m, **k: seen.append(list(m)) or next(replies)):
            out = providers.chat(config(), "groq", "sys", [], [("t", "d", {})], lambda *a: "ok")
        self.assertEqual(out, "done")
        self.assertIn("Error", seen[-1][-1]["content"])


class Bot(Sandbox):
    def setUp(self):
        super().setUp()
        self.calls = []
        p = mock.patch.object(bot, "api", side_effect=lambda m, b=None, *a, **k:
                              self.calls.append((m, b)) or {})
        p.start()
        self.addCleanup(p.stop)

    def texts(self):
        return [b["text"] for m, b in self.calls if m == "sendMessage"]

    def update(self, sender, text=None, data=None):
        msg = {"chat": {"id": sender, "type": "private"}, "from": {"id": sender}, "text": text or ""}
        if data:
            return {"callback_query": {"id": "q", "data": data, "from": {"id": sender},
                                       "message": msg}}
        return {"message": msg}

    def test_pairing_and_strangers(self):
        info = {"code": "PAIR-1"}
        bot.handle(config(), info, [], self.update(5, "hello"))
        self.assertEqual(self.texts(), [])                 # wrong code: silent
        bot.handle(config(), info, [], self.update(5, "PAIR-1"))
        self.assertEqual(info["owner"], 5)
        bot.handle(config(), info, [], self.update(6, "hi"))  # stranger after pairing
        self.assertEqual(len(self.texts()), 1)

    def test_owner_message_gets_answer(self):
        with mock.patch.object(bot, "answer", return_value="jawab"):
            history = []
            bot.handle(config(), {"owner": 5}, history, self.update(5, "status"))
        self.assertIn("jawab", self.texts())
        self.assertEqual(len(history), 2)

    def test_buttons_send_and_discard(self):
        self.state(drafts=[draft(1, "Acme", "hr@acme.com"), draft(2, "B", "b@b.com")])
        bot.handle(config(), {"owner": 5}, [], self.update(5, data="send:1"))
        bot.handle(config(), {"owner": 5}, [], self.update(5, data="discard:2"))
        bot.handle(config(), {"owner": 5}, [], self.update(5, data="send:1"))  # double tap
        statuses = [d["status"] for d in agent.load_state()["drafts"]]
        self.assertEqual(statuses, ["sent", "discarded"])
        self.assertEqual(len(self.sent), 1)

    def test_button_waits_for_a_running_search(self):
        self.state(drafts=[draft(1, "Acme", "hr@acme.com")])
        with agent.state_lock():
            bot.handle(config(), {"owner": 5}, [], self.update(5, data="send:1"))
        self.assertEqual(self.sent, [])
        self.assertIn("run chala raha", self.texts()[-1])

    def test_chat_spend_is_tracked_separately(self):
        self.state(spend={TODAY: 1.5})
        bot.add_spend(0.25)
        bot.add_spend(0.25)
        self.assertAlmostEqual(bot.spent_today(), 2.0)

    def test_status_tool(self):
        self.state(drafts=[draft(1, "Acme", "hr@acme.com")])
        out = json.loads(bot.tool_status(config(), 5, {}))
        self.assertEqual(out["drafts_waiting"], [{"id": 1, "company": "Acme"}])


if __name__ == "__main__":
    unittest.main()
