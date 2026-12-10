"""Error reports to Sentry. Off unless SENTRY_DSN is set.

Sentry gets the error type, the stack trace and log lines, never secrets:
no request bodies, headers, cookies, stack variables or AI prompts, and anything
that looks like an API key, bot token or JWT is masked before it leaves.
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


def setup(component):
    """Call once at startup of the API or the worker. Returns True when enabled."""
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    sentry_sdk.init(
        dsn=dsn,
        environment=os.environ.get("HARNESS_ENV", "development"),
        server_name=component,
        # only what we list: no auto AI/HTTP integrations that could record prompts
        auto_enabling_integrations=False,
        integrations=[StarletteIntegration(), FastApiIntegration()],
        max_request_body_size="never",
        data_collection={"user_info": False, "http_bodies": [], "database_query_data": False,
                         "stack_frame_variables": False},
        traces_sample_rate=None,
        before_send=scrub,
        before_breadcrumb=scrub_breadcrumb,
    )
    log.info("Sentry error reports on (%s)", component)
    return True
