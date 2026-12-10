"""Groq, OpenAI and Gemini, used when chosen or when Claude is unavailable.

All three speak the OpenAI chat-completions format. Web search differs for each.
Claude itself stays on the official Anthropic SDK in agent.py.
"""

import json
import os
import urllib.error
import urllib.request

INFO = {
    "groq": {"key": "GROQ_API_KEY", "model": "openai/gpt-oss-120b",
             "url": "https://api.groq.com/openai/v1/chat/completions", "extra": {}},
    "openai": {"key": "OPENAI_API_KEY", "model": "gpt-6-luna",
               "url": "https://api.openai.com/v1/chat/completions",
               "extra": {"reasoning_effort": "none"}},  # needed for tool calls on this endpoint
    "gemini": {"key": "GEMINI_API_KEY", "model": "gemini-3.8-flash",
               "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "extra": {}},
}
KEYS = {"anthropic": "ANTHROPIC_API_KEY", **{n: i["key"] for n, i in INFO.items()}}


class ProviderError(RuntimeError):
    """The provider could not answer: bad key, no credit, rate limit, network."""


def order(config):
    """Providers to try, in order: those listed in config that have a key."""
    forced = config["agent"].get("force_provider")
    names = [forced] if forced else config["agent"].get("providers", ["anthropic"])
    ready = [n for n in names if n in KEYS and os.environ.get(KEYS[n])]
    if not ready:
        raise ProviderError(f"No API key in .env for: {', '.join(names)}")
    return ready


def model_of(config, name):
    return config["agent"].get(f"{name}_model") or INFO[name]["model"]


def post(url, body, headers):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "personal-agent/1.0", **headers})
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read(300).decode("utf-8", "ignore")
        raise ProviderError(f"HTTP {error.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as error:
        raise ProviderError(f"{type(error).__name__}: {getattr(error, 'reason', error)}") from None


def bearer(name):
    return {"Authorization": f"Bearer {os.environ[INFO[name]['key']]}"}


def complete(config, name, messages, **more):
    body = {"model": model_of(config, name), "messages": messages,
            **INFO[name]["extra"], **more}
    reply = post(INFO[name]["url"], body, bearer(name))
    try:
        return reply["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise ProviderError("Unexpected reply shape") from None


def generate(config, name, system, content, schema=None):
    """One answer; JSON matching `schema` when given."""
    more = {}
    if schema:
        more["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "result", "strict": True, "schema": schema}}
    text = complete(config, name, [{"role": "system", "content": system},
                                   {"role": "user", "content": content}], **more).get("content")
    if not text:
        raise ProviderError("Empty reply")
    if schema:
        try:
            json.loads(text)
        except ValueError:
            raise ProviderError("Reply was not valid JSON") from None
    return text


def web_search(config, name, query):
    """Search the web with the provider's own tool. Returns text with source links."""
    query += "\n\nGive the full URL of the page for every fact. Say what you could not confirm."
    if name == "groq":
        text = complete(config, name, [{"role": "user", "content": query}],
                        tools=[{"type": "browser_search"}], tool_choice="required",
                        reasoning_effort="low").get("content") or ""
        sources = []
    elif name == "openai":
        reply = post("https://api.openai.com/v1/responses", {
            "model": model_of(config, name), "tools": [{"type": "web_search"}],
            "input": query}, bearer(name))
        parts = [c for item in reply.get("output", []) if item.get("type") == "message"
                 for c in item.get("content", [])]
        text = "\n".join(c.get("text", "") for c in parts)
        sources = [a.get("url") for c in parts for a in c.get("annotations", [])]
    else:  # gemini; search is not included in Google's free tier
        reply = post("https://generativelanguage.googleapis.com/v1beta/interactions", {
            "model": model_of(config, name), "tools": [{"type": "google_search"}],
            "input": query},
            {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Api-Revision": "2026-05-20"})
        parts = [c for step in reply.get("steps", []) if step.get("type") == "model_output"
                 for c in step.get("content", []) if c.get("type") == "text"]
        text = "\n".join(c.get("text", "") for c in parts)
        sources = [a.get("url") for c in parts for a in c.get("annotations", [])]
    if not text.strip():
        raise ProviderError("Search returned nothing")
    links = sorted({s for s in sources if s})
    return text + ("\n\nSources:\n" + "\n".join(links) if links else "")


def chat(config, name, system, messages, tools, run_tool):
    """Tool-calling loop. `tools` is [(name, description, json_schema)]."""
    messages = [{"role": "system", "content": system}, *messages]
    definitions = [{"type": "function", "function": {
        "name": n, "description": d, "parameters": s}} for n, d, s in tools]
    for _ in range(8):
        reply = complete(config, name, messages, tools=definitions)
        calls = reply.get("tool_calls") or []
        if not calls:
            return reply.get("content") or "Ho gaya."
        messages.append(reply)  # echoed as received (Gemini attaches data it needs back)
        for call in calls:
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
                output = run_tool(call["function"]["name"], args)
            except Exception as error:  # tell the model instead of crashing
                output = f"Error: {type(error).__name__}: {error}"
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": output})
    return "Kaam bahut lamba ho gaya, sawaal chhota karke dobara poochhiye."
