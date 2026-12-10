"""Everything one job needs, passed in explicitly.

Nothing here reads .env, config.toml or global state, so two coaches' jobs can
run in the same process without ever sharing a key, a client or a spend meter.
"""

import datetime as dt
from dataclasses import dataclass, field

PROVIDERS = ("anthropic", "openai", "groq", "gemini")


@dataclass(frozen=True)
class Keys:
    """A coach's API keys. repr() never shows them."""
    anthropic: str = ""
    openai: str = ""
    groq: str = ""
    gemini: str = ""

    def get(self, provider):
        return getattr(self, provider, "") or ""

    def available(self):
        return [p for p in PROVIDERS if self.get(p)]

    def __repr__(self):
        return "Keys(" + ", ".join(f"{p}={hint(self.get(p))}" for p in self.available()) + ")"

    __str__ = __repr__


def hint(key):
    """What the UI may show: 'sk-a…a9F2'. Never the whole key."""
    key = key or ""
    return f"{key[:4]}…{key[-4:]}" if len(key) > 12 else "…"


@dataclass(frozen=True)
class Settings:
    """How the engine runs. Defaults are the values tested in the personal agent."""
    model: str = "claude-sonnet-5-5"
    effort: str = "low"
    search_model: str = ""          # empty = same as model
    search_effort: str = "medium"
    max_searches: int = 6
    max_fetches: int = 6
    providers: tuple = PROVIDERS    # tried in this order, if the coach has the key
    provider_models: dict = field(default_factory=dict)  # e.g. {"openai": "gpt-6-luna"}
    blocked_domains: tuple = ()


class BudgetExceeded(RuntimeError):
    """The job would go past the coach's spend limit."""


class Usage:
    """Estimated USD spent by one job, with a hard stop at `limit_usd`."""

    def __init__(self, limit_usd=None):
        self.limit_usd = limit_usd
        self.usd = 0.0

    def add(self, usd):
        self.usd += usd

    def check(self):
        if self.limit_usd is not None and self.usd >= self.limit_usd:
            raise BudgetExceeded(
                f"Spend limit reached (${self.usd:.2f} of ${self.limit_usd:.2f}).")


@dataclass
class Context:
    keys: Keys
    settings: Settings = field(default_factory=Settings)
    usage: Usage = field(default_factory=Usage)
    today: dt.date = field(default_factory=dt.date.today)
