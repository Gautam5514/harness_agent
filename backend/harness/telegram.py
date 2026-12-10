"""A small Telegram Bot API client. One instance per bot token; never logs the token."""

import json
import re
import secrets
import urllib.error
import urllib.request
import uuid

API = "https://api.telegram.org"
MAX_TEXT = 4096
TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,64}$")


class TelegramError(RuntimeError):
    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


def valid_token(token):
    return bool(TOKEN_RE.match(token or ""))


def new_webhook_secret():
    return secrets.token_urlsafe(32)  # allowed chars: A-Z a-z 0-9 _ -


class Bot:
    def __init__(self, token, timeout=20):
        if not valid_token(token):
            raise TelegramError("That doesn't look like a bot token from @BotFather.")
        self._token = token
        self.timeout = timeout

    def __repr__(self):
        return f"Bot(id={self._token.split(':')[0]})"

    def _open(self, request):
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as error:
            try:
                reply = json.load(error)
            except ValueError:
                raise TelegramError(f"Telegram HTTP {error.code}", error.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as error:
            raise TelegramError(f"Telegram unreachable: {type(error).__name__}") from None
        if not reply.get("ok"):
            # the description never contains the token
            raise TelegramError(str(reply.get("description", "Telegram error"))[:200],
                                reply.get("error_code", 0))
        return reply["result"]

    def call(self, method, **params):
        body = {k: v for k, v in params.items() if v is not None}
        request = urllib.request.Request(
            f"{API}/bot{self._token}/{method}", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        return self._open(request)

    # ---------- helpers ----------

    def me(self):
        return self.call("getMe")

    def set_webhook(self, url, secret, updates=("message",)):
        return self.call("setWebhook", url=url, secret_token=secret,
                         allowed_updates=list(updates), drop_pending_updates=True,
                         max_connections=10)

    def delete_webhook(self):
        return self.call("deleteWebhook", drop_pending_updates=True)

    def typing(self, chat_id):
        try:
            self.call("sendChatAction", chat_id=chat_id, action="typing")
        except TelegramError:
            pass

    def send(self, chat_id, text, html=True, reply_markup=None):
        """Send text, split into Telegram-sized parts at line breaks. Buttons
        (reply_markup) go on the last part."""
        parts = split(text)
        sent = []
        for i, part in enumerate(parts):
            sent.append(self.call("sendMessage", chat_id=chat_id, text=part,
                                  parse_mode="HTML" if html else None,
                                  link_preview_options={"is_disabled": True},
                                  reply_markup=reply_markup if i == len(parts) - 1 else None))
        return sent

    def send_document(self, chat_id, filename, data, caption=""):
        boundary = uuid.uuid4().hex
        fields = [("chat_id", str(chat_id))] + ([("caption", caption[:1000])] if caption else [])
        body = b"".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            for k, v in fields)
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[:80] or "report.md"
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
                 f'filename="{safe}"\r\nContent-Type: text/markdown\r\n\r\n').encode()
        body += data + f"\r\n--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            f"{API}/bot{self._token}/sendDocument", data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        return self._open(request)


def split(text, limit=MAX_TEXT - 96):
    parts, current = [], ""
    for line in text.split("\n"):
        while len(line) > limit:  # one very long line
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) + 1 > limit:
            parts.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current.strip():
        parts.append(current)
    return parts or [""]
