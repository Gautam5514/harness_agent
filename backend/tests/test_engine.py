"""Offline tests for the SaaS engine. No network, no real keys, no cost.

Run from the backend/ folder:  .venv/bin/python -m unittest discover -s tests -v
"""

import datetime as dt
import os
import json
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

import anthropic

# Tests never report to Sentry, even when secrets.env has a DSN. Every test module
# imports this file; env.load() only fills unset variables, so the empty value wins.
os.environ["SENTRY_DSN"] = ""
import httpx2 as httpx

from harness import CoachProfile, Limits, ProfileError, run_job
from harness.engine import Context, Keys, Settings, Usage, clean_items, hint, obj, STR, INT, enum
from harness.engine import llm, providers, search as research_mod
from harness.storage import MemoryStorage
from harness.tasks.findings import FINDING, Report, keep

TODAY = dt.date(2026, 12, 10)
KEY_A = "sk-ant-api03-AAAAAAAAAAAAAAAAAAAA-coachA"
KEY_B = "sk-ant-api03-BBBBBBBBBBBBBBBBBBBB-coachB"


def finding(title="Reels under 15s are growing", url="https://example.com/a", **more):
    return {"kind": "trend", "title": title, "detail": "Short reels get more reach.",
            "why_it_matters": "Your reels are 60s long.", "source_url": url,
            "source_date": "2026-12-01", "confidence": "high", **more}


def profile():
    return CoachProfile(niche="Online fat-loss coaching for working women",
                        competitors="Fittr, Cult.fit", language="English")


def usage(inp=1000, out=500):
    return SimpleNamespace(input_tokens=inp, output_tokens=out,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0,
                           server_tool_use=SimpleNamespace(web_search_requests=2))


def research_reply(items):
    block = SimpleNamespace(type="tool_use", name="save_results", input={"items": items})
    return SimpleNamespace(content=[block], stop_reason="tool_use", usage=usage(),
                           container=None)


def text_reply(text):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                           stop_reason="end_turn", usage=usage(200, 100), container=None)


SUMMARY = json.dumps({"summary": "Short reels are winning.", "actions": ["Cut reels to 15s"]})


class FakeAnthropic:
    """Stands in for anthropic.Anthropic. Records which key each client was made with."""
    made = []
    replies = []
    requests = []

    def __init__(self, api_key=None, **_):
        FakeAnthropic.made.append(api_key)
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        FakeAnthropic.requests.append(kwargs)
        reply = FakeAnthropic.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return mock.MagicMock(__enter__=lambda s: SimpleNamespace(
            get_final_message=lambda: reply), __exit__=lambda *a: False)


class Offline(unittest.TestCase):
    def setUp(self):
        FakeAnthropic.made, FakeAnthropic.replies, FakeAnthropic.requests = [], [], []
        patcher = mock.patch.object(llm.anthropic, "Anthropic", FakeAnthropic)
        patcher.start()
        self.addCleanup(patcher.stop)
        net = mock.patch("urllib.request.urlopen", side_effect=AssertionError("network"))
        net.start()
        self.addCleanup(net.stop)

    def run_brief(self, store, coach, key, **kw):
        return run_job(store, coach, "brief", profile(), Keys(anthropic=key),
                       today=TODAY, **kw)


# ---------- pieces ----------

class CleanItems(unittest.TestCase):
    schema = obj(title=STR, score=INT, kind=enum("a", "b"))

    def test_json_string_and_wrapper(self):
        self.assertEqual(clean_items('[{"title":"x","score":"7","kind":"b"}]', self.schema),
                         [{"title": "x", "score": 7, "kind": "b"}])
        self.assertEqual(len(clean_items({"items": [{"title": "y"}]}, self.schema)), 1)

    def test_junk_and_defaults(self):
        out = clean_items(['{"title":"ok"}', "not json", 5, None, {"score": "bad"}], self.schema)
        self.assertEqual(out, [{"title": "ok", "score": 0, "kind": "a"},
                               {"title": "", "score": 0, "kind": "a"}])
        self.assertEqual(clean_items("garbage", self.schema), [])
        self.assertEqual(clean_items(42, self.schema), [])

    def test_unknown_enum_falls_back(self):
        self.assertEqual(clean_items([{"kind": "zzz"}], self.schema)[0]["kind"], "a")


class KeysAndProfile(unittest.TestCase):
    def test_keys_never_printed(self):
        keys = Keys(anthropic=KEY_A, groq="gsk_1234567890abcdef")
        for text in (repr(keys), str(keys), f"{keys}"):
            self.assertNotIn(KEY_A, text)
            self.assertNotIn("1234567890", text)
        self.assertEqual(hint(KEY_A), "sk-a…achA")
        self.assertEqual(hint("short"), "…")
        self.assertEqual(keys.available(), ["anthropic", "groq"])

    def test_profile_cleaning_and_prompt(self):
        p = CoachProfile.from_dict({"niche": "  Yoga for seniors ", "offers": "A, B,, ",
                                    "unknown_field": 1, "audience": None})
        self.assertEqual(p.niche, "Yoga for seniors")
        self.assertEqual(p.offers, ["A", "B"])
        self.assertEqual(p.audience, "")
        prompt = p.to_prompt()
        self.assertIn("Niche: Yoga for seniors", prompt)
        self.assertNotIn("Clients:", prompt)
        self.assertEqual(len(CoachProfile(niche="x" * 999).niche), 300)
        self.assertEqual(len(CoachProfile(niche="abc", offers=["o"] * 50).offers), 20)

    def test_profile_needs_niche(self):
        with self.assertRaises(ProfileError):
            CoachProfile(niche=" ")


class Providers(unittest.TestCase):
    def test_order_uses_only_keys_the_coach_has(self):
        ctx = Context(keys=Keys(groq="g" * 20))
        self.assertEqual(providers.order(ctx), ["groq"])
        with self.assertRaises(providers.ProviderError):
            providers.order(Context(keys=Keys()))

    def test_key_goes_in_header_of_that_request_only(self):
        ctx = Context(keys=Keys(openai="sk-openai-coach-a"))
        self.assertEqual(providers.bearer(ctx, "openai"),
                         {"Authorization": "Bearer sk-openai-coach-a"})

    def test_chat_reports_tool_errors_to_the_model(self):
        replies = iter([
            {"tool_calls": [{"id": "1", "function": {"name": "t", "arguments": "{bad"}}]},
            {"content": "done"},
        ])
        seen = []
        with mock.patch.object(providers, "complete",
                               side_effect=lambda c, n, m, **k: seen.append(list(m)) or next(replies)):
            out = providers.chat(Context(keys=Keys(groq="g" * 20)), "groq", "sys", [],
                                 [("t", "d", {})], lambda *a: "ok")
        self.assertEqual(out, "done")
        self.assertIn("Error", seen[-1][-1]["content"])


class Findings(unittest.TestCase):
    def test_keep_drops_unsourced_duplicates_and_seen(self):
        a = finding()
        same = finding(title="Reels under 15s are GROWING!", url="https://example.com/a/")
        no_url = finding(title="No source", url="")
        fake_url = finding(title="Bad", url="javascript:alert(1)")
        out = keep([a, same, no_url, fake_url])
        self.assertEqual(len(out), 1)
        self.assertEqual(keep([a], seen={out[0]["key"]}), [])

    def test_markdown_has_sources_and_flags(self):
        low = keep([finding(title="Maybe", confidence="low", url="https://x.org/1")])
        text = Report("brief", "Weekly", "Sum.", ["Do X"], low).to_markdown()
        self.assertIn("https://x.org/1, 2026-12-01", text)
        self.assertIn("*(unconfirmed)*", text)
        self.assertIn("1. Do X", text)
        self.assertIn("Nothing new", Report("brief", "Empty").to_markdown())


class Research(Offline):
    def test_profile_in_prompt_and_no_empty_blocklist(self):
        FakeAnthropic.replies = [research_reply(json.dumps([finding()]))]
        ctx = Context(keys=Keys(anthropic=KEY_A), today=TODAY)
        items = research_mod.research(ctx, "task", FINDING, about="- Niche: yoga")
        self.assertEqual(items[0]["title"], finding()["title"])
        sent = FakeAnthropic.requests[0]
        self.assertIn("- Niche: yoga", sent["system"])
        self.assertIn("2026-12-10", sent["system"])
        self.assertNotIn("blocked_domains", sent["tools"][0])

    def test_blocked_domains_passed_when_set(self):
        FakeAnthropic.replies = [research_reply([])]
        ctx = Context(keys=Keys(anthropic=KEY_A),
                      settings=Settings(blocked_domains=("spam.com",)))
        research_mod.research(ctx, "task", FINDING)
        self.assertEqual(FakeAnthropic.requests[0]["tools"][0]["blocked_domains"], ["spam.com"])

    def test_usage_limit_stops_before_calling(self):
        ctx = Context(keys=Keys(anthropic=KEY_A), usage=Usage(limit_usd=0))
        with self.assertRaises(Exception) as caught:
            research_mod.research(ctx, "task", FINDING)
        self.assertIn("Spend limit", str(caught.exception))
        self.assertEqual(FakeAnthropic.requests, [])


# ---------- the runner ----------

class Runner(Offline):
    def test_brief_saves_report_and_second_brief_shows_only_new(self):
        store = MemoryStorage()
        FakeAnthropic.replies = [research_reply([finding()]), text_reply(SUMMARY)]
        first = self.run_brief(store, "coach-a", KEY_A)
        self.assertTrue(first.ok, first.message)
        self.assertEqual(len(first.report.findings), 1)
        self.assertEqual(first.report.actions, ["Cut reels to 15s"])
        self.assertGreater(first.cost_usd, 0)

        FakeAnthropic.replies = [research_reply([finding(), finding(title="New one",
                                                                    url="https://b.com")]),
                                 text_reply(SUMMARY)]
        second = self.run_brief(store, "coach-a", KEY_A)
        self.assertEqual([f["title"] for f in second.report.findings], ["New one"])
        self.assertEqual(len(store.reports("coach-a")), 2)

    def test_no_findings_skips_summary_call(self):
        FakeAnthropic.replies = [research_reply([])]
        result = self.run_brief(MemoryStorage(), "c", KEY_A)
        self.assertTrue(result.ok)
        self.assertEqual(len(FakeAnthropic.requests), 1)

    def test_daily_limit(self):
        store = MemoryStorage()
        FakeAnthropic.replies = [research_reply([finding()]), text_reply(SUMMARY)]
        first = self.run_brief(store, "c", KEY_A, limits=Limits(daily_usd=0.04))
        self.assertTrue(first.ok)
        self.assertAlmostEqual(store.spend_on("c", dt.date.today()), first.cost_usd)
        again = self.run_brief(store, "c", KEY_A, limits=Limits(daily_usd=0.04))
        self.assertFalse(again.ok)
        self.assertIn("limit", again.message)
        self.assertEqual(FakeAnthropic.replies, [])  # nothing more was called

    def test_one_job_at_a_time_per_coach_but_not_across_coaches(self):
        store = MemoryStorage()
        store.begin_job("coach-a", "brief")
        busy = self.run_brief(store, "coach-a", KEY_A)
        self.assertFalse(busy.ok)
        self.assertIn("already running", busy.message)
        FakeAnthropic.replies = [research_reply([])]
        self.assertTrue(self.run_brief(store, "coach-b", KEY_B).ok)

    def test_bad_key_gives_clear_message_without_the_key(self):
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        error = anthropic.AuthenticationError(
            "invalid x-api-key", response=httpx.Response(401, request=request), body=None)
        FakeAnthropic.replies = [error]
        store = MemoryStorage()
        result = self.run_brief(store, "c", KEY_A)
        self.assertFalse(result.ok)
        self.assertIn("API key was rejected", result.message)
        self.assertNotIn(KEY_A, result.message)
        self.assertEqual(store.jobs[1]["status"], "failed")
        FakeAnthropic.replies = [research_reply([])]
        self.assertTrue(self.run_brief(store, "c", KEY_A).ok)  # lock was released

    def test_unexpected_crash_is_contained(self):
        FakeAnthropic.replies = [RuntimeError("boom " + KEY_A)]
        with self.assertLogs("harness", "ERROR"):
            result = self.run_brief(MemoryStorage(), "c", KEY_A)
        self.assertFalse(result.ok)
        self.assertNotIn(KEY_A, result.message)

    def test_input_checks(self):
        store = MemoryStorage()
        self.assertIn("Unknown task", run_job(store, "c", "hack", profile(), Keys(anthropic=KEY_A)).message)
        self.assertIn("Add an API key", run_job(store, "c", "brief", profile(), Keys()).message)
        empty = run_job(store, "c", "question", profile(), {"anthropic": KEY_A}, text="  ")
        self.assertFalse(empty.ok)
        self.assertIn("Ask a question", empty.message)
        self.assertEqual(FakeAnthropic.requests, [])

    def test_fallback_to_other_provider_when_claude_fails(self):
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        FakeAnthropic.replies = [anthropic.AuthenticationError(
            "bad", response=httpx.Response(401, request=request), body=None)] * 2
        keys = Keys(anthropic=KEY_A, groq="gsk_" + "x" * 20)
        with mock.patch.object(providers, "web_search", return_value="notes"), \
             mock.patch.object(providers, "generate", side_effect=[
                 json.dumps({"items": [finding()]}), SUMMARY]):
            result = run_job(MemoryStorage(), "c", "question", profile(), keys,
                             today=TODAY, text="Are reels still working?")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(len(result.report.findings), 1)


class Isolation(Offline):
    def test_each_coach_uses_only_their_own_key(self):
        store = MemoryStorage()
        FakeAnthropic.replies = [research_reply([finding()]), text_reply(SUMMARY),
                                 research_reply([finding()]), text_reply(SUMMARY)]
        self.run_brief(store, "coach-a", KEY_A)
        self.run_brief(store, "coach-b", KEY_B)
        self.assertEqual(FakeAnthropic.made, [KEY_A, KEY_A, KEY_B, KEY_B])

    def test_reports_and_memory_are_per_coach(self):
        store = MemoryStorage()
        FakeAnthropic.replies = [research_reply([finding()]), text_reply(SUMMARY),
                                 research_reply([finding()]), text_reply(SUMMARY)]
        self.run_brief(store, "coach-a", KEY_A)
        b = self.run_brief(store, "coach-b", KEY_B)
        self.assertEqual(len(b.report.findings), 1)   # A's memory doesn't hide it from B
        self.assertEqual(len(store.reports("coach-a")), 1)
        self.assertEqual(len(store.reports("coach-b")), 1)
        self.assertEqual(store.reports("coach-z"), [])

    def test_cannot_write_into_another_coachs_job(self):
        store = MemoryStorage()
        job = store.begin_job("coach-a", "brief")
        with self.assertRaises(PermissionError):
            store.save_report("coach-b", job, Report("brief", "x"))
        with self.assertRaises(PermissionError):
            store.end_job("coach-b", job, "done", 0)

    def test_parallel_coaches_do_not_mix(self):
        store = MemoryStorage()
        seen = {}

        def fake_research(ctx, task, schema, about=""):
            seen.setdefault(ctx.keys.anthropic, []).append(about)
            return [finding(title=ctx.keys.anthropic[-6:], url="https://x.com/" + ctx.keys.anthropic[-6:])]

        def run(coach, key, niche):
            p = CoachProfile(niche=niche)
            run_job(store, coach, "brief", p, Keys(anthropic=key), today=TODAY)

        with mock.patch("harness.tasks.research", side_effect=fake_research), \
             mock.patch("harness.tasks.ask_json", return_value={"summary": "", "actions": []}):
            threads = [threading.Thread(target=run, args=(f"c{i}", f"key-{i:02d}-" + "z" * 10 + f"{i:06d}",
                                                         f"niche {i}")) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        for i in range(8):
            key = f"key-{i:02d}-" + "z" * 10 + f"{i:06d}"
            self.assertEqual(seen[key], [f"- Niche: niche {i}\n- Answer in: English"])
            [report] = store.reports(f"c{i}")
            self.assertEqual(report.findings[0]["title"], f"{i:06d}")


if __name__ == "__main__":
    unittest.main()
