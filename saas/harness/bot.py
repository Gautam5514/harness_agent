"""What happens when a coach messages their bot, and how results are sent back.

The webhook must answer Telegram quickly, so a message only queues a job and sends
a short acknowledgement. The worker runs the job and calls `notify`.
"""

import datetime as dt
import html
import logging
import re
import secrets

from .telegram import Bot, TelegramError

log = logging.getLogger("harness")

MAX_WAITING = 3          # queued + running jobs per coach
PAIR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I

HELP = (
    "<b>I'm your research assistant.</b> Just ask me anything about your field, e.g.\n"
    "• <i>Is the 75 Hard trend dying?</i>\n"
    "• <i>What are coaches in my niche charging?</i>\n\n"
    "Commands:\n"
    "/brief — what changed in your niche this week (/brief 30 for a month)\n"
    "/competitor <i>name or website</i> — research one competitor\n"
    "/status — what's running and today's spend\n"
    "/help — this message\n\n"
    "Research uses your own AI key and usually takes 1–3 minutes."
)
PRIVATE = "This is a private assistant. If it's yours, open your dashboard and tap Connect Telegram."


def new_pairing_code():
    return "".join(secrets.choice(PAIR_ALPHABET) for _ in range(8))


def deep_link(username, code):
    """One tap in the dashboard opens the bot and sends /start <code>."""
    return f"https://t.me/{username}?start={code}"


def parse(text):
    """-> (kind, args) for a job, or (command, None) for instant replies."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return "question", {"text": text}
    command, _, rest = text.partition(" ")
    command = command.split("@")[0].lower()   # /brief@MyBot in groups
    rest = rest.strip()
    if command == "/brief":
        days = int(rest) if rest.isdigit() else 7
        return "brief", {"days": max(1, min(days, 90))}
    if command == "/competitor":
        return "competitor", {"target": rest}
    if command in ("/status", "/help", "/start"):
        return command[1:], None
    return "help", None


def handle_update(storage, bot_row, update, bot):
    """Process one Telegram update for one bot. Never raises to the webhook."""
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    text = message.get("text")
    if chat.get("type") != "private" or not isinstance(text, str):
        return "ignored"
    chat_id, coach_id = chat["id"], bot_row["coach_id"]

    if bot_row["owner_chat_id"] is None:  # not paired yet
        code = text.removeprefix("/start").strip().upper()
        if code and storage.pair_bot(coach_id, chat_id, code):
            bot.send(chat_id, "✅ Connected! This bot now answers only you.\n\n" + HELP)
            return "paired"
        bot.send(chat_id, PRIVATE, html=False)
        return "not-paired"
    if chat_id != bot_row["owner_chat_id"]:
        bot.send(chat_id, PRIVATE, html=False)
        return "stranger"

    kind, args = parse(text)
    if args is None:
        if kind == "status":
            bot.send(chat_id, status_text(storage, coach_id))
        else:
            bot.send(chat_id, HELP)
        return kind
    if kind == "question" and len(args["text"]) < 5:
        bot.send(chat_id, HELP)
        return "help"
    if kind == "competitor" and not args["target"]:
        bot.send(chat_id, "Tell me who: /competitor <i>name or website</i>")
        return "help"

    problem = setup_problem(storage, coach_id)
    if problem:
        bot.send(chat_id, problem, html=False)
        return "setup"
    waiting = storage.open_jobs(coach_id)
    if len(waiting) >= MAX_WAITING:
        bot.send(chat_id, f"You already have {len(waiting)} requests in progress. "
                          "I'll take new ones when those finish.", html=False)
        return "full"
    storage.enqueue(coach_id, kind, args, source="telegram", reply_chat_id=chat_id)
    bot.typing(chat_id)
    if waiting:
        bot.send(chat_id, "⏳ Queued. I'll start right after your current request.", html=False)
    else:
        bot.send(chat_id, "🔎 On it. Researching now; usually 1–3 minutes.", html=False)
    return "queued"


def setup_problem(storage, coach_id):
    if storage.profile(coach_id) is None:
        return "First fill in your business profile in the dashboard, so I know your niche."
    if not storage.key_hints(coach_id):
        return "Add your AI API key in the dashboard (Settings → API keys) first."
    limit = storage.daily_limit(coach_id)
    spent = storage.spend_on(coach_id, dt.datetime.now(dt.timezone.utc).date())
    if spent >= limit:
        return (f"You've reached today's spend limit (${spent:.2f} of ${limit:.2f}). "
                "Raise it in Settings or try again tomorrow.")
    return ""


def status_text(storage, coach_id):
    today = dt.datetime.now(dt.timezone.utc).date()
    jobs = storage.open_jobs(coach_id)
    lines = ["<b>Status</b>"]
    if jobs:
        lines += [f"• {j['kind']}: {j['status']}" for j in jobs]
    else:
        lines.append("• Nothing running.")
    lines.append(f"Spend today: ${storage.spend_on(coach_id, today):.2f} of "
                 f"${storage.daily_limit(coach_id):.2f}")
    last = storage.reports(coach_id, limit=1)
    if last:
        lines.append(f"Last report: {html.escape(last[0]['title'])}")
    return "\n".join(lines)


def result_text(report, cost_usd):
    """The Telegram message for a finished report: short, with the top sources."""
    e = html.escape
    lines = [f"<b>{e(report.title)}</b>", ""]
    if report.summary:
        lines += [e(report.summary), ""]
    if report.actions:
        lines.append("<b>What to do</b>")
        lines += [f"{i}. {e(a)}" for i, a in enumerate(report.actions, 1)]
        lines.append("")
    if report.findings:
        lines.append("<b>Top findings</b>")
        for f in report.findings[:6]:
            flag = " (unconfirmed)" if f["confidence"] == "low" else ""
            url = f["source_url"]
            safe_url = e(url, quote=True) if re.match(r"^https?://", url) else ""
            link = f' — <a href="{safe_url}">source</a>' if safe_url else ""
            lines.append(f"• {e(f['title'])}{flag}{link}")
        lines.append("")
        lines.append("Full report with every source is attached.")
    else:
        lines.append("I found nothing new with a reliable source this time.")
    lines.append(f"<i>Cost on your key: ${cost_usd:.2f}</i>")
    return "\n".join(lines)


def make_notifier(storage, bot_factory=Bot):
    """notify(job, result) for the worker: sends the result to the coach's chat."""
    def notify(job, result):
        coach_id = str(job["coach_id"])
        chat_id = job.get("reply_chat_id")
        if chat_id is None:
            row = storage.bot(coach_id)
            if not row or not row["paired"]:
                return
            chat_id = storage.bot_by_telegram_id(row["telegram_bot_id"])["owner_chat_id"]
        token = storage.bot_token(coach_id)
        if not token:
            return
        bot = bot_factory(token)
        try:
            if not result.ok:
                bot.send(chat_id, f"⚠️ {result.message}", html=False)
                return
            bot.send(chat_id, result_text(result.report, result.cost_usd))
            if result.report.findings:
                name = f"report-{result.report_id}.md"
                bot.send_document(chat_id, name, result.report.to_markdown().encode())
        except TelegramError as error:
            log.warning("telegram send failed for coach %s: %s", coach_id, error)
    return notify
