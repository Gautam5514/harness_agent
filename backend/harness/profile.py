"""A coach's business profile: what the agent knows about them before every task.

This replaces the personal agent's [profile] section in config.toml. In the SaaS it
is one row per coach, edited in the onboarding form.
"""

from dataclasses import asdict, dataclass, field, fields

LIMITS = {"niche": 300, "audience": 500, "region": 120, "language": 60, "tone": 200,
          "website": 300}
LIST_LIMIT = 20          # items per list field
ITEM_LIMIT = 300         # characters per list item


class ProfileError(ValueError):
    """The profile is missing something the agent needs."""


@dataclass
class CoachProfile:
    niche: str                                   # "fat-loss coaching for working women in India"
    audience: str = ""                           # who the clients are, what they pay
    offers: list = field(default_factory=list)   # "12-week program, ₹15,000"
    competitors: list = field(default_factory=list)  # names or URLs
    channels: list = field(default_factory=list)     # where clients come from
    region: str = ""
    language: str = "English"
    topics_include: list = field(default_factory=list)
    topics_exclude: list = field(default_factory=list)
    tone: str = ""                               # how answers should sound
    website: str = ""

    def __post_init__(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if f.type is list or isinstance(value, (list, tuple)):
                if isinstance(value, str):
                    value = [v for v in value.replace("\n", ",").split(",")]
                items = [str(v).strip()[:ITEM_LIMIT] for v in (value or [])]
                setattr(self, f.name, [v for v in items if v][:LIST_LIMIT])
            else:
                text = "" if value is None else str(value).strip()
                setattr(self, f.name, text[:LIMITS.get(f.name, 300)])
        if len(self.niche) < 3:
            raise ProfileError("Tell us your niche, e.g. 'online fitness coaching for busy dads'.")

    @classmethod
    def from_dict(cls, data):
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (data or {}).items() if k in known})

    def to_dict(self):
        return asdict(self)

    def to_prompt(self):
        """Plain text for the system prompt. Empty fields are left out."""
        labels = {"niche": "Niche", "audience": "Clients", "offers": "Offers",
                  "competitors": "Competitors", "channels": "Gets clients from",
                  "region": "Region", "language": "Answer in", "website": "Website",
                  "topics_include": "Cares about", "topics_exclude": "Ignore",
                  "tone": "Tone"}
        lines = []
        for name, label in labels.items():
            value = getattr(self, name)
            if isinstance(value, list):
                value = "; ".join(value)
            if value:
                lines.append(f"- {label}: {value}")
        return "\n".join(lines)
