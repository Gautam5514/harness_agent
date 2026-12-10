"""Calling Claude (or a fallback provider) with one coach's key."""

import json

import anthropic

from . import providers

# USD per million tokens (input, output, cache read). Estimate only; the Console is exact.
PRICES = {"claude-haiku-5-5": (0.1, 0.5, 0.01), "claude-opus-5-5": (4, 20, 0.2),
          "claude-sonnet-5-5": (2, 10, 0.1)}
SEARCH_USD = 0.01  # per web search


def cost_of(model, usage):
    price_in, price_out, price_read = PRICES.get(model, PRICES["claude-opus-5-5"])
    tools = getattr(usage, "server_tool_use", None)
    searches = getattr(tools, "web_search_requests", 0) or 0
    return ((usage.input_tokens * price_in
             + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * price_in * 1.25
             + (getattr(usage, "cache_read_input_tokens", 0) or 0) * price_read
             + usage.output_tokens * price_out) / 1e6 + searches * SEARCH_USD)


def client_for(ctx):
    """A fresh client per call, so one coach's key can never serve another's job."""
    return anthropic.Anthropic(api_key=ctx.keys.anthropic, max_retries=2)


def first_provider(ctx, claude, other):
    """Run claude() or other(name) on the first provider that can answer."""
    problems, causes = [], []
    for name in providers.order(ctx):
        try:
            return claude() if name == "anthropic" else other(name)
        except (anthropic.APIError, providers.ProviderError) as error:
            problems.append(f"{name}: {type(error).__name__}: {str(error)[:200]}")
            causes.append(error)
    raise providers.ProviderError(" | ".join(problems), causes)


def ask_claude(ctx, *, system, content, tools=(), output_schema=None, model="", effort=""):
    """One request, resumed while the server-side tools are still working."""
    ctx.usage.check()
    client = client_for(ctx)
    model = model or ctx.settings.model
    # Haiku has no server-side refusal fallback
    fallback = {} if "haiku" in model else {
        "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    messages = [{"role": "user", "content": content}]
    output_config = {"effort": effort or ctx.settings.effort}
    if output_schema:
        output_config["format"] = {"type": "json_schema", "schema": output_schema}
    extra = {}
    for _ in range(8):
        with client.beta.messages.stream(
            model=model,
            max_tokens=32000,
            system=system,
            messages=messages,
            tools=list(tools),
            output_config=output_config,
            **fallback,
            **extra,
        ) as stream:
            response = stream.get_final_message()
        ctx.usage.add(cost_of(model, response.usage))
        if response.stop_reason != "pause_turn":
            break
        ctx.usage.check()
        messages.append({"role": "assistant", "content": response.content})
        if response.container:
            extra["container"] = response.container.id
    if response.stop_reason not in ("end_turn", "tool_use"):
        raise RuntimeError(f"Claude stopped early: {response.stop_reason}")
    return response


def text_of(response):
    return "".join(b.text for b in response.content if b.type == "text")


def ask(ctx, *, system, content, output_schema=None):
    """Writing and checking, on whichever provider is available. Returns text."""
    def other(name):
        return providers.generate(ctx, name, system, content, output_schema)

    def claude():
        return text_of(ask_claude(ctx, system=system, content=content,
                                  output_schema=output_schema))

    return first_provider(ctx, claude, other)


def ask_json(ctx, *, system, content, output_schema):
    text = ask(ctx, system=system, content=content, output_schema=output_schema)
    try:
        return json.loads(text)
    except ValueError:
        raise providers.ProviderError("Reply was not valid JSON") from None

