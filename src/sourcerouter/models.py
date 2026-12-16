from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Item:
    source: str            # reddit | github | hn | stackoverflow | web | social
    title: str
    url: str
    text: str = ""
    author: str = ""
    created_ts: Optional[float] = None   # unix seconds
    score: int = 0         # upvotes / stars / points
    comments: int = 0
    extra: dict = field(default_factory=dict)
    trust: float = 0.0
    trust_notes: list = field(default_factory=list)
    # citation fields, filled by evidence.assign_ids and trust.score_item: the id a calling model
    # cites, the question terms this item actually matched, and any version/date flags on it.
    id: str = ""
    matched: list = field(default_factory=list)
    versions: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)

    def to_dict(self):
        d = asdict(self)
        d["text"] = self.text[:600]
        return d


@dataclass
class ReaderResult:
    source: str
    items: list
    error: str = ""        # non-empty => "couldn't read this source", never guess
    skipped: str = ""      # reason the reader was not run (e.g. missing key, disabled)
    note: str = ""         # what the reader did instead (e.g. "json blocked, used web search")
    gaps: str = ""         # what the route that served cannot give (e.g. "no vote counts")
