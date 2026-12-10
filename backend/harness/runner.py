"""Run one task for one coach: limits, one-job-at-a-time, storage and clear errors.

This is what the Telegram webhook and the dashboard will call (through the
queue worker in Phase 1).
"""

import datetime as dt
import logging
from dataclasses import dataclass

import anthropic

from .engine import BudgetExceeded, Context, Keys, ProviderError, Settings, Usage
from .profile import CoachProfile
from .storage import Busy
from .tasks import TASKS

log = logging.getLogger("harness")


@dataclass
class Limits:
    daily_usd: float = 2.0     # the coach sets this; enforced before and during a job


@dataclass
class Result:
    ok: bool
    report: object = None
    report_id: int = 0
    message: str = ""          # what to show the coach when ok is False
    cost_usd: float = 0.0


def friendly(error):
    """Turn an exception into a sentence a coach can act on. Never includes a key."""
    if isinstance(error, BudgetExceeded):
        return f"{error} Raise your daily limit in Settings, or try again tomorrow."
    if isinstance(error, anthropic.AuthenticationError):
        return "Your Anthropic API key was rejected. Check it in Settings → API keys."
    if isinstance(error, anthropic.PermissionDeniedError):
        return "Your Anthropic key can't use this model. Check your Anthropic Console."
    if isinstance(error, anthropic.RateLimitError):
        return "Your AI provider is rate-limiting your key. Try again in a few minutes."
    if isinstance(error, anthropic.BadRequestError) and "credit" in str(error).lower():
        return "Your Anthropic account is out of credit. Add credit in the Anthropic Console."
    if isinstance(error, ProviderError):
        causes = [c for c in getattr(error, "causes", []) if not isinstance(c, ProviderError)]
        if causes:  # explain the real reason, e.g. a rejected key
            return " ".join(dict.fromkeys(friendly(c) for c in causes))
        return f"No AI provider could answer: {str(error)[:300]}"
    if isinstance(error, ValueError):
        return str(error)
    return "Something went wrong on our side. We've logged it; please try again."


def run_job(storage, coach_id, kind, profile, keys, *, settings=None, limits=None,
            today=None, job_id=None, **args):
    """Run a task now. Pass job_id when a worker already claimed a queued job;
    then the job is always closed, even when the checks below refuse it."""
    def refuse(message):
        if job_id is not None:
            storage.end_job(coach_id, job_id, "failed", 0.0, "refused", message=message)
        return Result(False, message=message)

    if kind not in TASKS:
        return refuse(f"Unknown task '{kind}'. Try: {', '.join(TASKS)}.")
    if profile is None:
        return refuse("Fill in your business profile before running research.")
    if not isinstance(profile, CoachProfile):
        profile = CoachProfile.from_dict(profile)
    if not isinstance(keys, Keys):
        keys = Keys(**keys)
    if not keys.available():
        return refuse("Add an API key in Settings before running research.")
    limits = limits or Limits()
    today = today or dt.datetime.now(dt.timezone.utc).date()  # same day as the DB (UTC)

    left = limits.daily_usd - storage.spend_on(coach_id, today)
    if left <= 0:
        return refuse(friendly(BudgetExceeded(
            f"Daily spend limit of ${limits.daily_usd:.2f} reached.")))

    if job_id is None:
        try:
            job_id = storage.begin_job(coach_id, kind)
        except Busy as busy:
            return Result(False, message=str(busy))

    ctx = Context(keys=keys, settings=settings or Settings(), usage=Usage(limit_usd=left),
                  today=today)
    try:
        report = TASKS[kind](ctx, profile, seen=storage.seen_keys(coach_id), **args)
        report_id = storage.save_report(coach_id, job_id, report)
    except Exception as error:  # every failure is reported, none crashes the worker
        log.error("job %s for coach %s failed: %s", job_id, coach_id,
                  type(error).__name__, exc_info=not isinstance(
                      error, (BudgetExceeded, ValueError, anthropic.APIError, ProviderError)))
        message = friendly(error)
        storage.end_job(coach_id, job_id, "failed", ctx.usage.usd, type(error).__name__,
                        message=message)
        return Result(False, message=message, cost_usd=ctx.usage.usd)
    storage.end_job(coach_id, job_id, "done", ctx.usage.usd)
    return Result(True, report=report, report_id=report_id, cost_usd=ctx.usage.usd)
