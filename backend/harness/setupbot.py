"""One-tap Telegram setup with our setup bot (Telegram "Managed Bots", Bot API 9.6+).

1. Dashboard: "Create my assistant" -> t.me/<setup bot>?start=<code>
2. The coach taps Start. The code tells us which coach this Telegram account is.
3. The setup bot shows a "Create my assistant" button (request_managed_bot) with a
   suggested name and username. Telegram asks the coach to confirm.
4. Telegram sends us a `managed_bot` update. We fetch the new bot's token with
   getManagedBotToken, store it encrypted, set its webhook, pair it with the coach
   (the creator) and set its commands and description.
5. The setup bot replies with a button that opens the coach's new assistant.

The coach never copies a token. Pasting a BotFather token still works as a fallback
(attach_bot is shared by both).

Run once per deploy to point the setup bot at this server:
    python -m harness.setupbot
"""

import hashlib
import html
import logging
import os
import re
import secrets

from . import bot as botlogic
from .telegram import Bot, TelegramError, new_webhook_secret

log = logging.getLogger("harness")

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SETUP_UPDATES = ("message", "managed_bot")

NOT_LINKED = ("To create your assistant, open your Harness dashboard → Settings → Telegram "
              "and tap “Create my assistant”. It brings you back here.")

COMMANDS = [
    {"command": "brief", "description": "What changed in your niche this week"},
    {"command": "competitor", "description": "Research one competitor"},
    {"command": "status", "description": "What's running and today's spend"},
    {"command": "help", "description": "How to use your assistant"},
]


def token():
    return os.environ.get("HARNESS_SETUP_BOT_TOKEN", "").strip()


def webhook_secret(setup_token):
    """Fixed per token, so no extra setting is needed. Hex is allowed by Telegram."""
    return hashlib.sha256(b"harness-setup-webhook:" + setup_token.encode()).hexdigest()


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def new_code():
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(10))


def suggest(coach_name):
    """-> (name, username) the coach sees on Telegram's confirm screen; both editable."""
    first = (coach_name or "").strip().split(" ")[0][:20]
    slug = re.sub(r"[^a-z]", "", first.lower())[:12] or "coach"
    name = f"{first}'s Assistant" if first else "My Research Assistant"
    username = f"{slug}{secrets.randbelow(900) + 100}_assistant_bot"  # 5-32 chars, ends in bot
    return name[:64], username


def describe(profile):
    niche = f" for {profile.niche}" if profile and profile.niche else ""
    long = (f"Your private research assistant{niche}. Ask anything about your field: I search "
            "the web, read the sources and tell you what's new, what's working and what to do. "
            "Only you can use me.")
    return long[:512], "Private research assistant. Ask about your niche, get sourced answers."


def configure(bot, profile):
    """Commands and description on the coach's bot. Best effort: never fails a connect."""
    description, short = describe(profile)
    for method, params in (("setMyCommands", {"commands": COMMANDS}),
                           ("setMyDescription", {"description": description}),
                           ("setMyShortDescription", {"short_description": short})):
        try:
            bot.call(method, **params)
        except TelegramError as error:
            log.warning("%s failed for %r: %s", method, bot, error)


def attach_bot(storage, coach_id, bot_token, info, bot_factory, public_url, *, managed=False,
               owner_chat_id=None):
    """Store a bot for a coach, point its webhook here and configure it.
    -> pairing code, or None when already paired (one-tap setup)."""
    bot = bot_factory(bot_token)
    secret = new_webhook_secret()
    code = None if owner_chat_id else botlogic.new_pairing_code()
    storage.connect_bot(coach_id, info["id"], info.get("username", ""), bot_token, sha256(secret),
                        code, managed=managed, owner_chat_id=owner_chat_id)
    try:
        bot.set_webhook(f"{public_url}/tg/{info['id']}", secret)
    except TelegramError:
        storage.disconnect_bot(coach_id)
        raise
    configure(bot, storage.profile(coach_id))
    return code


# ---------- the setup bot's own chat ----------

def offer_create(storage, coach_id, chat_id, manager):
    """Show the button that asks Telegram to create the coach's bot."""
    current = storage.bot(coach_id)
    if current and current["paired"]:
        manager.send(chat_id, f"You already have an assistant: @{html.escape(current['username'])}.",
                     reply_markup=open_button(current["username"]))
        return "already"
    coach = storage.coach(coach_id)
    name, username = suggest(coach["name"] if coach else "")
    keyboard = {"keyboard": [[{"text": "✨ Create my assistant", "request_managed_bot": {
        "request_id": 1, "suggested_name": name, "suggested_username": username}}]],
        "resize_keyboard": True, "one_time_keyboard": True}
    manager.send(chat_id,
                 "👋 <b>Let's create your research assistant.</b>\n\n"
                 "Tap <b>✨ Create my assistant</b> below. Telegram shows the name and username; "
                 "change them if you like, then tap <b>Create</b>.\n\n"
                 "It's your own private bot. Only you can use it.", reply_markup=keyboard)
    return "offered"


def open_button(username):
    return {"inline_keyboard": [[{"text": f"Open @{username}", "url": f"https://t.me/{username}"}]]}


def on_managed_bot(storage, event, manager, bot_factory, public_url):
    """A bot was created through our setup bot, or its token or owner changed."""
    creator, new = event.get("user") or {}, event.get("bot") or {}
    if not creator.get("id") or not new.get("id"):
        return "ignored"
    coach_id = storage.coach_by_telegram_user(creator["id"])
    if not coach_id:
        try:
            manager.send(creator["id"], NOT_LINKED, html=False)
        except TelegramError:
            pass
        return "unknown-creator"
    known = storage.bot_by_telegram_id(new["id"])
    if known and known["coach_id"] != coach_id:
        log.warning("managed bot %s belongs to another coach; ignored", new["id"])
        return "other-coach"
    try:
        bot_token = manager.call("getManagedBotToken", user_id=new["id"])
        attach_bot(storage, coach_id, bot_token, new, bot_factory, public_url(), managed=True,
                   owner_chat_id=creator["id"])
    except Exception as error:
        log.error("managed bot %s setup failed: %s", new["id"], type(error).__name__)
        try:
            manager.send(creator["id"], "⚠️ Your bot was created, but I couldn't finish setting it "
                         "up. Please tap “Create my assistant” in the dashboard again.", html=False)
        except TelegramError:
            pass
        return "failed"
    username = new.get("username", "")
    text = (f"🔄 @{html.escape(username)} is updated and still connected." if known else
            f"✅ <b>@{html.escape(username)} is ready!</b>\n\n"
            "Open it, tap <b>Start</b>, then ask anything about your field, e.g.\n"
            "<i>What's working for coaches in my niche right now?</i>")
    manager.send(creator["id"], text, reply_markup=open_button(username))
    return "updated" if known else "connected"


def handle_setup_update(storage, update, manager, bot_factory, public_url):
    """Process one update for the setup bot. public_url is a function (it may raise)."""
    if update.get("managed_bot"):
        return on_managed_bot(storage, update["managed_bot"], manager, bot_factory, public_url)
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if chat.get("type") != "private" or not sender.get("id") or message.get("managed_bot_created"):
        return "ignored"  # creation is handled by the managed_bot update
    text = message.get("text") if isinstance(message.get("text"), str) else ""
    coach_id = None
    if text.startswith("/start"):
        code = text.removeprefix("/start").strip().upper()
        if code:
            coach_id = storage.link_telegram_user(code, sender["id"])
    coach_id = coach_id or storage.coach_by_telegram_user(sender["id"])
    if not coach_id:
        manager.send(chat["id"], NOT_LINKED, html=False)
        return "not-linked"
    return offer_create(storage, coach_id, chat["id"], manager)


# ---------- deploy step ----------

def main():
    from . import env
    env.load()
    setup_token = token()
    url = os.environ.get("HARNESS_PUBLIC_URL", "").rstrip("/")
    if not setup_token:
        raise SystemExit("Set HARNESS_SETUP_BOT_TOKEN (the setup bot's token from @BotFather).")
    if not url.startswith("https://"):
        raise SystemExit("Set HARNESS_PUBLIC_URL to this server's public https:// address.")
    manager = Bot(setup_token)
    me = manager.me()
    print(f"Setup bot: @{me.get('username')}")
    if me.get("can_manage_bots") is False:
        raise SystemExit("Bot Management Mode is off. In @BotFather open the Mini App "
                         "(https://t.me/BotFather?startapp), pick this bot and turn it on.")
    manager.set_webhook(f"{url}/tg/setup", webhook_secret(setup_token), SETUP_UPDATES)
    manager.call("setMyDescription", description=(
        "I create your personal Harness research assistant. Open your Harness dashboard → "
        "Settings → Telegram and tap “Create my assistant”."))
    manager.call("setMyShortDescription", short_description="Creates your Harness research assistant.")
    print(f"Webhook set: {url}/tg/setup (message, managed_bot)")


if __name__ == "__main__":
    main()
