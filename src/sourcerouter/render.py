"""The human-facing view of a research result.

`render_markdown` in engine.py is the model-facing view: a flat list with the citation rules
spelled out at the top, which is what a calling model wants. A person reading a terminal wants
something else - the verdict first, the evidence grouped by the place it came from, and the reason
behind each number instead of the number alone.

Nothing is dropped here. Every field the markdown carried is printed somewhere: the routing, each
item's id, title, url, matched terms, trust and its reasons, the flags, the cross-check, the sources
that could not be read, the ones that were skipped, the notes on how a source was read, and the
citation instructions (at the end, under "For the calling model", where they belong).

Layout rules: 100 columns unless the terminal says otherwise, no colour when the output is a pipe
or NO_COLOR is set, and ASCII glyphs when the output encoding cannot carry the box drawing.
"""
from __future__ import annotations

import os
import re
import sys
import textwrap

from . import evidence as _evidence

# Phrases the trust scorer writes into a note, mapped to the short form a person can scan.
# Anything not listed here is printed as written, so a new signal is never silently dropped.
SHORT = [
    (r"community score (\d+)", r"community score \1"),
    (r"discussion \((\d+) comments\)", r"\1 comments"),
    (r"recent \(<6 months\)", "recent"),
    (r"old \(>3 years\), may be stale", "old, may be stale"),
    (r"well-starred repo", "well-starred repo"),
    (r"repo not updated in over a year", "repo idle over a year"),
    (r"archived repo", "archived repo"),
    (r"closed issue \(likely resolved\)", "closed issue"),
    (r"has accepted answer", "accepted answer"),
    (r"first-hand experience language", "first-hand experience"),
    (r"cites evidence \(link/code/version\)", "cites evidence"),
    (r"promotional or hype language", "promotional language"),
    (r"social posts are unverified by default", "social post, unverified"),
    (r"only covers one side of the comparison", "one side of the comparison only"),
    (r"mentions both sides of the comparison", "mentions both sides"),
    (r"Show HN is a self-promotion post, not independent evidence", "self-promotion post"),
]

NOTE = re.compile(r"^([+-])(\d+\.\d+) (.+)$")
RELEVANCE = re.compile(r"^([+-])(\d+\.\d+) relevance \((\d+)% of the question's terms"
                       r"(?:, (\d+) in the title)?(?:[^)]*)?\)$")
CAPPED = re.compile(r"^capped at (\d+\.\d+): it covers (\d+)% of the question's terms")
VERDICT_TAG = {True: "ANSWERABLE", False: "NOT ANSWERABLE"}


def _width() -> int:
    try:
        cols = os.environ.get("COLUMNS") or ""
        w = int(cols) if cols.isdigit() else 0
    except ValueError:
        w = 0
    if not w:
        try:
            w = os.get_terminal_size(sys.stdout.fileno()).columns
        except Exception:
            w = 100
    return max(64, min(w, 120))


class Ink:
    """ANSI only when a person is looking at it: a pipe, a file or NO_COLOR gets plain text."""

    def __init__(self, stream=None):
        stream = stream or sys.stdout
        want = os.environ.get("SOURCEROUTER_COLOR", "auto").lower()
        tty = False
        try:
            tty = stream.isatty()
        except Exception:
            pass
        on = want == "always" or (want != "never" and tty and not os.environ.get("NO_COLOR"))
        self.on = on
        self.unicode = (getattr(stream, "encoding", "") or "").lower().replace("-", "") in (
            "utf8", "utf_8", "")

    def _w(self, code, s):
        return f"\033[{code}m{s}\033[0m" if self.on else s

    def dim(self, s):
        return self._w("2", s)

    def bold(self, s):
        return self._w("1", s)

    def accent(self, s):
        return self._w("36", s)

    def good(self, s):
        return self._w("32", s)

    def bad(self, s):
        return self._w("33", s)

    def warn(self, s):
        return self._w("33", s)

    def rule(self, n, ch="─"):
        if not self.unicode:
            ch = "-"
        return self.dim(ch * n)


def _bar(trust: float, cells: int = 8) -> str:
    filled = int(round(max(0.0, min(1.0, trust)) * cells))
    return "#" * filled + "." * (cells - filled)


def _short_reason(note: str) -> str:
    """One note from the scorer, in the fewest words that keep its meaning."""
    for pattern, repl in SHORT:
        m = re.match(r"^[+-]\d+\.\d+ " + pattern + r"$", note)
        if m:
            return m.expand(repl)
    m = NOTE.match(note)
    return m.group(3) if m else note


def _reasons(notes: list) -> list:
    """The reasons worth printing, relevance first: it is the one that decides whether the item
    answers the question at all. A cap is kept next to it, because a cap explains the number more
    than any positive signal does."""
    out, cap = [], ""
    for n in notes:
        m = RELEVANCE.match(n)
        if m:
            bits = f"relevance {m.group(3)}% of the question's terms"
            if m.group(4):
                bits += f", {m.group(4)} in the title"
            out.insert(0, bits)
            continue
        m = CAPPED.match(n)
        if m:
            cap = f"capped at {m.group(1)}: covers {m.group(2)}% of the terms"
            continue
        if "relevance" in n or "capped" in n:
            out.append(n.lstrip("+-").split(" ", 1)[-1])
            continue
        out.append(_short_reason(n))
    if cap:
        out.append(cap)
    return out


def _wrap(text: str, width: int, indent: str = "", first: str | None = None) -> list:
    return textwrap.wrap(text, width=width, initial_indent=first if first is not None else indent,
                         subsequent_indent=indent, break_long_words=False,
                         break_on_hyphens=False) or [first or indent]


def _pack(parts: list, width: int) -> list:
    """Greedy line packing for a list of phrases joined by " · ", so a wrapped line never ends on
    the separator."""
    lines, cur = [], ""
    for p in parts:
        cand = f"{cur} · {p}" if cur else p
        if len(cand) <= width:
            cur = cand
        else:
            lines.append(cur)
            cur = p
    if cur:
        lines.append(cur)
    return lines or [""]


def _tag(ink: Ink, flags: list) -> str:
    return ("  " + ink.bad("[" + " ".join(flags) + "]")) if flags else ""


def human(res: dict, version: str = "") -> str:
    W = _width()
    ink = Ink()
    body = W - 2
    L: list[str] = []

    # ---- header -------------------------------------------------------------------------
    head = "sourcerouter" + (f" {version}" if version else "")
    L.append(ink.bold(head) + ink.dim("   MIT · github.com/vivaanjv-lab/sourcerouter"))
    L.append("")

    q = res.get("question", "")
    L.append(ink.dim("Question  ") + q if len(q) + 10 <= W
             else ink.dim("Question") + "\n" + "\n".join(_wrap(q, body - 2, "          ")))
    routed = ", ".join(r["source"] for r in res.get("routing", [])) or "nothing"
    line = f"Type      {res.get('question_type', '')}  ·  routed to {routed}"
    if res.get("fallback_sources_added"):
        line += f"  ·  fallback added: {', '.join(res['fallback_sources_added'])}"
    L += _wrap(line, W)
    if res.get("plan_wrong"):
        L += ["  " + ink.warn("plan was wrong  ") + ln for ln in _wrap(res["plan_wrong"], body - 4, "  ")]
    L.append("")

    # ---- the answer the caller wrote, when the tool produced one -------------------------
    for key in ("summary", "answer", "headline"):
        if res.get(key):
            L.append(ink.dim("Summary   ") + str(res[key]).replace("\n", " "))
            L.append("")

    # ---- verdict ------------------------------------------------------------------------
    v = res.get("verdict") or {}
    answerable = bool(v.get("answerable"))
    tag = VERDICT_TAG[answerable]
    tag = ink.good(tag) if answerable else ink.bad(tag)
    conf = v.get("confidence", "none")
    best = v.get("best_id")
    L.append(f"  {tag}  {ink.dim('·')}  {conf} confidence"
             + (f"  {ink.dim('·')}  best {ink.accent(best)}" if best else ""))
    if v.get("reason"):
        L += ["  " + ln for ln in _wrap(v["reason"], body - 2, "  ")]
    # Name a source once. The reason already carries each source's fate in most cases, so only the ones
    # the sentence did not mention get their own line.
    if v.get("unread"):
        already = str(v.get("reason", "")).lower()
        missing = [u for u in v["unread"] if str(u).lower() not in already]
        if missing:
            L.append("  " + ink.dim("not checked: " + ", ".join(missing)))
    L.append("")

    # ---- evidence, grouped by source ----------------------------------------------------
    items = res.get("evidence") or []
    routed_sources = [r["source"] for r in res.get("routing", [])]
    by_source: dict = {}
    for e in items:
        by_source.setdefault(e["source"], []).append(e)
    order = [s for s in routed_sources if s in by_source]
    order += [s for s in by_source if s not in order]
    # strongest source first: a reader wants the best evidence at the top, and the ids keep the
    # ranking visible either way
    order.sort(key=lambda s: -max(e["trust"] for e in by_source[s]))

    if items:
        lo = min(e["trust"] for e in items)
        hi = max(e["trust"] for e in items)
        L.append(ink.bold("Evidence by source") + ink.dim(
            f"   {len(items)} result{'s' if len(items) != 1 else ''} · trust {lo:.2f}–{hi:.2f}"))
    else:
        L.append(ink.bold("Evidence by source") + ink.dim("   nothing came back"))
    L.append("")

    for n, src in enumerate(order):
        group = by_source[src]
        if n:
            L.append("")
        L.append(f"  {ink.accent(src)}  "
                 f"{ink.dim(f'{len(group)} result' + ('s' if len(group) != 1 else ''))}")
        L.append("  " + ink.rule(body))
        for e in group:
            title_lines = _wrap(e["title"], W - 1, " " * 24)
            L.append(f"  {ink.accent(e['id'])}  {e['trust']:.2f}  {ink.dim(_bar(e['trust']))}  "
                     + title_lines[0][24:] + _tag(ink, e.get("flags") or []))
            L += title_lines[1:]
            meta = [src]
            if e.get("published"):
                meta.append(e["published"])
            if e.get("matched_terms"):
                meta.append("matched " + ", ".join(e["matched_terms"][:5]))
            L.append(" " * 24 + ink.dim(" · ".join(meta)))
            why = _reasons(e.get("trust_notes") or e.get("trust_reason") or [])
            if why:
                why_lines = _pack(why, body - 24 - len("why: "))
                L.append(" " * 24 + ink.dim("why: " + why_lines[0]))
                L += [" " * 24 + ink.dim(ln) for ln in why_lines[1:]]
            L.append(" " * 24 + e["url"])
            L.append("")

    # sources the router asked for that returned nothing
    silent = [s for s in routed_sources if s not in by_source]
    if silent:
        L.append(ink.bold("No results from") + ink.dim("   routed, but came back empty"))
        for s in silent:
            why = (res.get("could_not_read", {}).get(s) or res.get("skipped", {}).get(s)
                   or res.get("notes", {}).get(s) or "returned nothing")
            L.append(f"  {ink.accent(s)}  " + _wrap(why, body - 4, " " * (len(s) + 4))[0].lstrip())
        L.append("")

    # ---- where the sources contradict each other ----------------------------------------
    disagreements = res.get("disagreements") or []
    if disagreements:
        method = res.get("disagreement_method") or "heuristic"
        n = len(disagreements)
        L.append(ink.bold("Sources disagree") + ink.dim(
            f"   {n} topic{'s' if n != 1 else ''} · {method}"))
        L.append("  " + ink.rule(body))
        for d in disagreements:
            L.append("  " + ink.accent(d.get("topic", "")))
            why = d.get("why") or d.get("note") or ""
            if why:
                L += ["    " + ink.dim(ln) for ln in _wrap(why, W - 5, "    ")]
            for side in d.get("sides") or []:
                claim = side.get("claim", "")
                label = {"negative": "against", "positive": "for"}.get(claim, claim)
                sig = f"  ({', '.join(side['signals'])})" if side.get("signals") else ""
                paint = ink.bad if claim == "negative" else ink.good
                L.append(f"    {paint(label)}{ink.dim(sig)}")
                for x in side.get("items") or []:
                    L.append(f"      {ink.accent(x['id'])}  {x['trust']:.2f}  "
                             + _wrap(x["title"], W - 1, " " * 13)[0][13:])
                    L.append(" " * 13 + x["url"])
        L.append("")

    # ---- cross-check --------------------------------------------------------------------
    cc = res.get("cross_check") or {}
    if cc:
        L.append(ink.bold("Cross-check"))
        L.append("  " + ink.dim("sources: " + (", ".join(cc.get("sources_used") or []) or "none")))
        for n in cc.get("notes", []):
            L += ["  " + ln for ln in _wrap(n, body - 2, "  ")]
        for side in ("for", "against"):
            for x in cc.get(side, []):
                L.append(f"  {ink.dim(side + ':')} {x['title']}  {ink.dim('(' + x['source'] + ')')}")
                L.append("        " + x["url"])
        L.append("")

    # ---- what was not read, and why -----------------------------------------------------
    for title, key, hint in (
        ("Read with limits", "notes", "what the reader did instead of the full job"),
        ("Could not read", "could_not_read", "the source refused or failed"),
        ("Skipped", "skipped", "not run at all"),
    ):
        block = res.get(key) or {}
        if not block:
            continue
        L.append(ink.bold(title) + ink.dim(f"   {hint}"))
        for k, val in block.items():
            lines = _wrap(str(val), body - 2, " " * (len(k) + 6))
            L.append(f"  {ink.accent(k)}  " + lines[0].lstrip())
            L += ["  " + " " * (len(k) + 2) + ln.lstrip() for ln in lines[1:]]
        L.append("")

    # ---- footer -------------------------------------------------------------------------
    L.append(ink.dim(f"Re-rank  {res.get('rerank', 'off')}"))
    if res.get("note"):
        L += [ink.dim(ln) for ln in _wrap(res["note"], W)]
    L.append("")
    L.append(ink.dim("For the calling model") + ink.dim("   (the same rules in every run)"))
    instr = res.get("citation_instructions") or _evidence.HOW_TO_ANSWER
    L += ["  " + ln for ln in _wrap(instr, body - 2, "  ")]
    return "\n".join(L).rstrip() + "\n"
