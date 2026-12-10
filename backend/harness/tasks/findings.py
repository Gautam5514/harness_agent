"""The one shape every research task saves, and the report built from it."""

import hashlib
import re
from dataclasses import dataclass, field

from ..engine import STR, enum, obj

KINDS = ("trend", "opportunity", "threat", "new", "competitor", "idea")

FINDING = obj(
    kind=enum(*KINDS),
    title=STR,
    detail=STR,
    why_it_matters=STR,
    source_url=STR,
    source_date=STR,
    confidence=enum("medium", "high", "low"),
)

SECTIONS = [
    ("opportunity", "What's working"),
    ("trend", "Trends"),
    ("threat", "What's fading or risky"),
    ("new", "New things coming"),
    ("competitor", "Competitor moves"),
    ("idea", "Ideas"),
]


def finding_key(finding):
    """Same source + same title = same finding, so briefs only show what's new."""
    title = re.sub(r"\W+", " ", finding["title"].lower()).strip()
    url = finding["source_url"].lower().split("#")[0].rstrip("/")
    return hashlib.sha256(f"{url}|{title}".encode()).hexdigest()[:24]


def keep(findings, seen=()):
    """Drop findings without a real source, duplicates, and ones seen before."""
    seen, out = set(seen), []
    for f in findings:
        if not f["title"] or not f["source_url"].startswith(("http://", "https://")):
            continue
        key = finding_key(f)
        if key in seen:
            continue
        seen.add(key)
        out.append({**f, "key": key})
    return out


@dataclass
class Report:
    kind: str
    title: str
    summary: str = ""
    actions: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    cost_usd: float = 0.0

    def to_markdown(self):
        parts = [f"# {self.title}", ""]
        if self.summary:
            parts += [self.summary, ""]
        if self.actions:
            parts += ["## What this means for you"]
            parts += [f"{i}. {a}" for i, a in enumerate(self.actions, 1)] + [""]
        for kind, heading in SECTIONS:
            group = [f for f in self.findings if f["kind"] == kind]
            if not group:
                continue
            parts.append(f"## {heading}")
            for f in group:
                flag = " *(unconfirmed)*" if f["confidence"] == "low" else ""
                date = f", {f['source_date']}" if f["source_date"] else ""
                parts.append(f"- **{f['title']}**{flag}: {f['detail']}")
                if f["why_it_matters"]:
                    parts.append(f"  - Why it matters: {f['why_it_matters']}")
                parts.append(f"  - Source: {f['source_url']}{date}")
            parts.append("")
        if not self.findings:
            parts.append("Nothing new with a reliable source this time.")
        return "\n".join(parts).strip() + "\n"
