"""Local trial run: python -m harness brief --profile examples/fitness_coach.toml

Keys come from the environment (ANTHROPIC_API_KEY, OPENAI_API_KEY, GROQ_API_KEY,
GEMINI_API_KEY) or from --env FILE. Nothing is sent anywhere except the AI provider.
"""

import argparse
import os
import sys
import tomllib
from pathlib import Path

from .engine import Keys, Settings
from .profile import CoachProfile, ProfileError
from .runner import Limits, run_job
from .storage import MemoryStorage


def read_env(path):
    values = {}
    for line in Path(path).read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            values[key.strip()] = value.strip().strip("\"'")
    return values


def main(argv=None):
    p = argparse.ArgumentParser(prog="harness")
    p.add_argument("kind", choices=["question", "brief", "competitor"])
    p.add_argument("text", nargs="?", default="", help="question or competitor")
    p.add_argument("--profile", required=True, help="TOML file with the coach profile")
    p.add_argument("--env", help="file with API keys (KEY=value lines)")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--searches", type=int, default=6)
    p.add_argument("--limit", type=float, default=1.0, help="max USD for this run")
    p.add_argument("--out", help="write the report markdown here")
    a = p.parse_args(argv)

    env = {**os.environ, **(read_env(a.env) if a.env else {})}
    keys = Keys(**{n: env.get(f"{n.upper()}_API_KEY", "")
                   for n in ("anthropic", "openai", "groq", "gemini")})
    try:
        profile = CoachProfile.from_dict(tomllib.loads(Path(a.profile).read_text()))
    except ProfileError as error:
        sys.exit(str(error))
    args = {"question": {"text": a.text}, "competitor": {"target": a.text},
            "brief": {"days": a.days}}[a.kind]
    print(f"Running {a.kind} with {keys} …", flush=True)
    result = run_job(MemoryStorage(), "local", a.kind, profile, keys,
                     settings=Settings(max_searches=a.searches, max_fetches=a.searches),
                     limits=Limits(daily_usd=a.limit), **args)
    if not result.ok:
        sys.exit(f"Failed: {result.message} (spent ~${result.cost_usd:.3f})")
    text = result.report.to_markdown()
    if a.out:
        Path(a.out).write_text(text)
    print(text)
    print(f"--\n{len(result.report.findings)} findings, ~${result.cost_usd:.3f}")


if __name__ == "__main__":
    main()
