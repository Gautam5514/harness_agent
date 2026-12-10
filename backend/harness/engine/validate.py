"""Check that a coach's API key works, without spending money (model-list calls)."""

import json
import urllib.error
import urllib.request

import anthropic

CHECKS = {
    "openai": ("https://api.openai.com/v1/models", lambda k: {"Authorization": f"Bearer {k}"}),
    "groq": ("https://api.groq.com/openai/v1/models", lambda k: {"Authorization": f"Bearer {k}"}),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
               lambda k: {"x-goog-api-key": k}),
}


def check_key(provider, key):
    """-> ('ok' | 'rejected' | 'unknown', message for the coach)."""
    if provider == "anthropic":
        try:
            anthropic.Anthropic(api_key=key, max_retries=1, timeout=20).models.list(limit=1)
            return "ok", "Key works."
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            return "rejected", "Anthropic rejected this key."
        except anthropic.APIError as error:
            return "unknown", f"Couldn't check the key right now ({type(error).__name__})."
    url, headers = CHECKS[provider]
    request = urllib.request.Request(url, headers={**headers(key), "User-Agent": "harness/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            json.load(response)
        return "ok", "Key works."
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            return "rejected", f"{provider.title()} rejected this key."
        return "unknown", f"Couldn't check the key right now (HTTP {error.code})."
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        return "unknown", f"Couldn't check the key right now ({type(error).__name__})."
