"""Errors, traces, logs and AI call stats to Sentry. Off unless SENTRY_DSN is set.

Sentry gets error types, stack traces, log lines, timings and token counts, never
secrets or coach content: no request bodies, headers, cookies, stack variables,
SQL values or AI prompts and answers. Anything that looks like an API key, bot
token, JWT or database URL is masked in every event, span, log and breadcrumb.
"""

import logging
import os
import re

log = logging.getLogger("harness")

SECRET = re.compile(
    r"sk-[A-Za-z0-9_\-]{8,}"                        # Anthropic / OpenAI style keys
    r"|gsk_[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_\-]{20,}"  # Groq, Google
    r"|\d{5,15}:[A-Za-z0-9_\-]{30,64}"               # Telegram bot tokens (also inside URLs)
    r"|eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"  # JWTs
    r"|postgres(?:ql)?://[^\s'\"]+"                  # database URLs with passwords
)


def mask(value):
    """Mask secrets in any string inside a nested event."""
    if isinstance(value, str):
        return SECRET.sub("[hidden]", value)
    if isinstance(value, dict):
        return {k: mask(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v) for v in value]
    return value


def scrub(event, hint=None):
    event.pop("request", None)   # URL, headers, body: may hold tokens or coach data
    event.pop("user", None)
    for exc in (event.get("exception") or {}).get("values", []):
        for frame in (exc.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)
    return mask(event)


def scrub_breadcrumb(crumb, hint=None):
    return mask(crumb)


def scrub_other(item, hint=None):
    """Logs and spans: same masking (span names hold URLs, e.g. Telegram's)."""
    return mask(item)


def checkin(slug="harness-worker"):
    """Worker heartbeat: Sentry alerts when it stops arriving (worker down).
    Production only, so a laptop worker that is switched off doesn't alert."""
    if not os.environ.get("SENTRY_DSN") or os.environ.get("HARNESS_ENV") != "production":
        return
    from sentry_sdk.crons import capture_checkin
    capture_checkin(monitor_slug=slug, status="ok", monitor_config={
        "schedule": {"type": "interval", "value": 5, "unit": "minute"},
        "checkin_margin": 5, "max_runtime": 5, "timezone": "UTC"})


def setup(component):
    """Call once at startup of the API or the worker. Returns True when enabled."""
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.anthropic import AnthropicIntegration
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    environment = os.environ.get("HARNESS_ENV", "development")
    production = environment == "production"
    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=os.environ.get("HARNESS_RELEASE") or None,
        server_name=component,
        # only what we list, so nothing new starts recording on an SDK upgrade
        auto_enabling_integrations=False,
        # only real crashes (500); 502/503 are messages we send on purpose
        integrations=[StarletteIntegration(failed_request_status_codes={500}),
                      FastApiIntegration(failed_request_status_codes={500}), AnthropicIntegration(),
                      LoggingIntegration(level=logging.INFO, event_level=logging.ERROR)],
        max_request_body_size="never",
        data_collection={"user_info": False, "http_bodies": [], "database_query_data": False,
                         "stack_frame_variables": False, "cookies": {"mode": "off"},
                         "gen_ai": {"inputs": False, "outputs": False}},
        traces_sample_rate=0.1 if production else 1.0,
        before_send=scrub,
        before_breadcrumb=scrub_breadcrumb,
        before_send_log=scrub_other,
        before_send_span=scrub_other,
    )
    log.info("Sentry on (%s, %s, traces %s)", component, environment,
             "10%" if production else "100%")
    return True
