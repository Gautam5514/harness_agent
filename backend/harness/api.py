"""HTTP API for the dashboard, plus the Telegram webhook.

Run locally:  .venv/bin/uvicorn harness.api:app --reload
Dashboard calls send `Authorization: Bearer <Neon Auth JWT>`.
Telegram calls POST /tg/<bot id> with the per-bot secret header.
"""

import datetime as dt
import hashlib
import hmac
import logging
import os
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import bot as botlogic
from . import setupbot
from . import env, monitoring
from .auth import AuthError, Verifier
from .engine.context import PROVIDERS
from .engine.validate import check_key
from .profile import CoachProfile, ProfileError
from .telegram import Bot, TelegramError, valid_token

log = logging.getLogger("harness")
MAX_WEBHOOK_BYTES = 1_000_000


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


# ---------- request bodies ----------

class ProfileIn(BaseModel):
    niche: str = Field(min_length=3, max_length=300)
    audience: str = Field("", max_length=500)
    offers: list[str] = Field(default_factory=list, max_length=20)
    competitors: list[str] = Field(default_factory=list, max_length=20)
    channels: list[str] = Field(default_factory=list, max_length=20)
    region: str = Field("", max_length=120)
    language: str = Field("English", max_length=60)
    topics_include: list[str] = Field(default_factory=list, max_length=20)
    topics_exclude: list[str] = Field(default_factory=list, max_length=20)
    tone: str = Field("", max_length=200)
    website: str = Field("", max_length=300)


class KeyIn(BaseModel):
    key: str = Field(min_length=16, max_length=400)


class LimitIn(BaseModel):
    daily_limit_usd: float = Field(ge=0, le=100)


class JobIn(BaseModel):
    kind: Literal["question", "brief", "competitor"]
    text: str = Field("", max_length=1000)
    days: int = Field(7, ge=1, le=90)
    target: str = Field("", max_length=300)


class BotIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class FeedbackIn(BaseModel):
    feedback: Optional[Literal["useful", "wrong"]]


class ScheduleIn(BaseModel):
    enabled: bool
    weekday: int = Field(0, ge=0, le=6)      # 0 = Monday
    hour: int = Field(9, ge=0, le=23)        # in the coach's time zone
    days: int = Field(7, ge=1, le=31)
    timezone: str = Field("Asia/Kolkata", min_length=1, max_length=64)


# ---------- app ----------

def create_app(storage=None, verifier=None, bot_factory=Bot, key_checker=check_key,
               public_url=None):
    state = {"storage": storage}
    if storage is None:  # the real server; tests pass their own storage and stay offline
        monitoring.setup("api")

    @asynccontextmanager
    async def lifespan(app):
        connections = None
        if state["storage"] is None:
            env.load()
            from .db import pool
            from .files import Files
            from .storage.postgres import PostgresStorage
            connections = pool()
            state["storage"] = PostgresStorage(connections, Files())
        yield
        if connections:
            connections.close()

    production = os.environ.get("HARNESS_ENV") == "production"
    app = FastAPI(title="Harness API", lifespan=lifespan,
                  docs_url=None if production else "/docs", redoc_url=None,
                  openapi_url=None if production else "/openapi.json")
    origins = [o.strip() for o in os.environ.get("HARNESS_WEB_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                           allow_methods=["GET", "POST", "PUT", "DELETE"],
                           allow_headers=["Authorization", "Content-Type"])
    auth = verifier or Verifier()

    def store():
        return state["storage"]

    @app.exception_handler(AuthError)
    async def auth_error(_, error: AuthError):
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    def coach_id(request: Request) -> str:
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer":
            raise AuthError("Sign in first.")
        claims = auth.verify(token.strip())
        try:
            return store().coach_for_auth(claims["sub"], claims["email"], claims.get("name", ""),
                                          email_verified=bool(claims.get("emailVerified")))
        except PermissionError as error:
            raise HTTPException(409, str(error)) from None

    def base_url():
        url = (public_url or os.environ.get("HARNESS_PUBLIC_URL", "")).rstrip("/")
        if not url.startswith("https://"):
            raise HTTPException(503, "The server has no public HTTPS address yet "
                                     "(HARNESS_PUBLIC_URL), so Telegram can't reach it.")
        return url

    # ---------- health ----------

    @app.get("/health")
    def health():
        s = store()
        if hasattr(s, "pool"):
            with s.pool.connection() as conn:
                conn.execute("SELECT 1")
        return {"ok": True}

    # ---------- account ----------

    @app.get("/api/me")
    def me(cid: str = Depends(coach_id)):
        s = store()
        row = s.coach(cid)
        today = dt.datetime.now(dt.timezone.utc).date()
        profile = s.profile(cid)
        return {
            "id": cid, "email": row["email"], "name": row["name"], "plan": row["plan"],
            "daily_limit_usd": float(row["daily_limit_usd"]),
            "spent_today_usd": round(s.spend_on(cid, today), 4),
            "setup": {"profile": profile is not None, "api_key": bool(s.key_hints(cid)),
                      "telegram": bool((s.bot(cid) or {}).get("paired"))},
        }

    @app.delete("/api/me")
    def delete_me(cid: str = Depends(coach_id)):
        s = store()
        token = s.bot_token(cid)
        if token:
            try:
                bot_factory(token).delete_webhook()
            except TelegramError:
                pass
        s.delete_coach(cid)
        return {"deleted": True}

    @app.put("/api/limits")
    def set_limit(body: LimitIn, cid: str = Depends(coach_id)):
        store().set_daily_limit(cid, round(body.daily_limit_usd, 2))
        return {"daily_limit_usd": round(body.daily_limit_usd, 2)}

    # ---------- profile ----------

    @app.get("/api/profile")
    def get_profile(cid: str = Depends(coach_id)):
        profile = store().profile(cid)
        return profile.to_dict() if profile else None

    @app.put("/api/profile")
    def put_profile(body: ProfileIn, cid: str = Depends(coach_id)):
        try:
            return store().save_profile(cid, CoachProfile.from_dict(body.model_dump())).to_dict()
        except ProfileError as error:
            raise HTTPException(422, str(error)) from None

    # ---------- API keys ----------

    @app.get("/api/keys")
    def list_keys(cid: str = Depends(coach_id)):
        return store().key_hints(cid)

    @app.put("/api/keys/{provider}")
    def put_key(provider: str, body: KeyIn, cid: str = Depends(coach_id)):
        if provider not in PROVIDERS:
            raise HTTPException(404, f"Unknown provider. Use one of: {', '.join(PROVIDERS)}.")
        key = body.key.strip()
        status, message = key_checker(provider, key)
        if status == "rejected":
            raise HTTPException(422, message)  # a rejected key is not stored
        try:
            hint = store().set_key(cid, provider, key)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        store().mark_key(cid, provider, status if status == "ok" else "unchecked")
        return {"provider": provider, "hint": hint, "status": status, "message": message}

    @app.delete("/api/keys/{provider}")
    def delete_key(provider: str, cid: str = Depends(coach_id)):
        store().remove_key(cid, provider)
        return {"deleted": True}

    # ---------- research ----------

    @app.post("/api/jobs", status_code=202)
    def create_job(body: JobIn, cid: str = Depends(coach_id)):
        s = store()
        problem = botlogic.setup_problem(s, cid)
        if problem:
            raise HTTPException(409, problem)
        if len(s.open_jobs(cid)) >= botlogic.MAX_WAITING:
            raise HTTPException(429, "You have too many requests in progress. Wait for one to finish.")
        args = {"question": {"text": body.text.strip()}, "brief": {"days": body.days},
                "competitor": {"target": body.target.strip()}}[body.kind]
        if body.kind == "question" and len(args["text"]) < 5:
            raise HTTPException(422, "Ask a question, e.g. 'Is the 75 Hard trend dying?'")
        if body.kind == "competitor" and not args["target"]:
            raise HTTPException(422, "Give a competitor name or website.")
        return {"job_id": s.enqueue(cid, body.kind, args, source="api")}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: int, cid: str = Depends(coach_id)):
        job = store().job(cid, job_id)
        if not job:
            raise HTTPException(404, "Not found.")
        return job

    @app.get("/api/reports")
    def list_reports(cid: str = Depends(coach_id)):
        return store().reports(cid)

    @app.get("/api/reports/{report_id}")
    def get_report(report_id: int, cid: str = Depends(coach_id)):
        s = store()
        report = s.report(cid, report_id)
        if not report:
            raise HTTPException(404, "Not found.")
        report["download_url"] = (s.files.url(report["file_key"], 600)
                                  if report.get("file_key") and s.files else None)
        return report

    @app.put("/api/findings/{finding_id}/feedback")
    def feedback(finding_id: int, body: FeedbackIn, cid: str = Depends(coach_id)):
        if not store().set_feedback(cid, finding_id, body.feedback):
            raise HTTPException(404, "Not found.")
        return {"feedback": body.feedback}

    # ---------- weekly brief ----------

    @app.get("/api/schedule")
    def get_schedule(cid: str = Depends(coach_id)):
        return store().schedule(cid)

    @app.put("/api/schedule")
    def put_schedule(body: ScheduleIn, cid: str = Depends(coach_id)):
        try:
            return store().set_schedule(cid, body.enabled, body.weekday, body.hour,
                                        days=body.days, timezone=body.timezone.strip())
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    # ---------- Telegram setup ----------

    setup_info = {}

    def setup_bot_username():
        """The setup bot's @username, or "" when one-tap setup isn't configured."""
        token = setupbot.token()
        if not token:
            return ""
        if setup_info.get("token") != token:
            try:
                setup_info.update(token=token, username=bot_factory(token).me().get("username", ""))
            except TelegramError as error:
                log.warning("setup bot unreachable: %s", error)
                return ""
        return setup_info["username"]

    @app.get("/api/bot")
    def get_bot(cid: str = Depends(coach_id)):
        row = store().bot(cid)
        if not row:
            return None
        link = (botlogic.deep_link(row["username"], row["pairing_code"])
                if row["pairing_code"] else None)
        return {"username": row["username"], "status": row["status"], "paired": row["paired"],
                "pairing_link": link, "managed": bool(row.get("managed"))}

    @app.get("/api/bot/setup")
    def setup_options(cid: str = Depends(coach_id)):
        return {"one_tap": bool(setup_bot_username())}

    @app.post("/api/bot/setup")
    def start_setup(cid: str = Depends(coach_id)):
        """One-tap setup: a link that opens our setup bot and tells it who this coach is."""
        base_url()  # fail early and clearly when Telegram can't reach this server yet
        username = setup_bot_username()
        if not username:
            raise HTTPException(503, "One-tap setup isn't available right now. "
                                     "Paste a token from @BotFather instead.")
        code = setupbot.new_code()
        store().new_setup_code(cid, code)
        return {"link": f"https://t.me/{username}?start={code}", "setup_bot": username}

    @app.post("/api/bot")
    def connect_bot(body: BotIn, cid: str = Depends(coach_id)):
        token = body.token.strip()
        if not valid_token(token):
            raise HTTPException(422, "That doesn't look like a bot token from @BotFather.")
        url = base_url()
        try:
            info = bot_factory(token).me()
        except TelegramError as error:
            raise HTTPException(422, f"Telegram didn't accept this token: {error}") from None
        if not info.get("is_bot") or str(info.get("id")) != token.split(":")[0]:
            raise HTTPException(422, "This token is not for a bot.")
        if info.get("username") and info["username"] == setup_bot_username():
            raise HTTPException(422, "That's our setup bot. Paste the token of your own bot.")
        try:
            code = setupbot.attach_bot(store(), cid, token, info, bot_factory, url)
        except PermissionError as error:
            raise HTTPException(409, str(error)) from None
        except TelegramError as error:
            raise HTTPException(502, f"Telegram didn't accept the webhook: {error}") from None
        return {"username": info.get("username"), "status": "pending", "paired": False,
                "pairing_link": botlogic.deep_link(info.get("username", ""), code), "managed": False}

    @app.post("/api/bot/pairing")
    def new_pairing(cid: str = Depends(coach_id)):
        s = store()
        row = s.bot(cid)
        if not row:
            raise HTTPException(404, "Connect a bot first.")
        code = botlogic.new_pairing_code()
        s.new_pairing_code(cid, code)
        return {"pairing_link": botlogic.deep_link(row["username"], code)}

    @app.delete("/api/bot")
    def disconnect_bot(cid: str = Depends(coach_id)):
        s = store()
        token = s.bot_token(cid)
        if token:
            try:
                bot_factory(token).delete_webhook()
            except TelegramError:
                pass
        s.disconnect_bot(cid)
        return {"deleted": True}

    # ---------- Telegram webhooks ----------

    @app.post("/tg/setup")  # before /tg/{telegram_bot_id}, which would also match
    def setup_webhook(request: Request, update: dict = Body(...)):
        size = int(request.headers.get("content-length") or 0)
        if size > MAX_WEBHOOK_BYTES:
            raise HTTPException(413, "Too large.")
        token = setupbot.token()
        given = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not token or not given or not hmac.compare_digest(given, setupbot.webhook_secret(token)):
            raise HTTPException(401, "Unauthorized.")
        try:
            outcome = setupbot.handle_setup_update(store(), update, bot_factory(token), bot_factory,
                                                   base_url)
        except Exception as error:  # answer 200 anyway, or Telegram retries forever
            log.error("setup webhook failed: %s", type(error).__name__, exc_info=True)
            outcome = "error"
        return {"ok": True, "outcome": outcome}

    @app.post("/tg/{telegram_bot_id}")
    def webhook(telegram_bot_id: int, request: Request, update: dict = Body(...)):
        # sync on purpose: FastAPI runs it in a thread pool, so DB calls don't block
        size = int(request.headers.get("content-length") or 0)
        if size > MAX_WEBHOOK_BYTES:
            raise HTTPException(413, "Too large.")
        s = store()
        row = s.bot_by_telegram_id(telegram_bot_id)
        given = request.headers.get("x-telegram-bot-api-secret-token", "")
        # same answer for unknown bot and wrong secret: nothing to probe
        if not row or not given or not hmac.compare_digest(sha256(given), row["webhook_secret_hash"]):
            raise HTTPException(401, "Unauthorized.")
        try:
            update_id = int(update["update_id"])
        except (ValueError, KeyError, TypeError):
            return {"ok": True, "ignored": "bad update"}
        if not s.claim_update(telegram_bot_id, update_id):
            return {"ok": True, "duplicate": True}
        try:
            token = s.bot_token(row["coach_id"])
            outcome = botlogic.handle_update(s, row, update, bot_factory(token))
        except Exception as error:  # answer 200 anyway, or Telegram retries forever
            log.error("webhook for bot %s failed: %s", telegram_bot_id, type(error).__name__,
                      exc_info=True)
            outcome = "error"
        return {"ok": True, "outcome": outcome}

    return app


env.load()  # local .env.local / secrets.env; real env vars win
app = create_app()
