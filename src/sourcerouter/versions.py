"""Version and date awareness: an answer about the wrong version is worse than no answer.

Fast-moving tools make old answers actively misleading: a 2019 fix for a flag that was removed, a
tutorial for an API that changed shape, a benchmark for a version three majors back. The trust score
already penalised age, but age is a crude proxy: a 2024 post about Python 3.6 is stale for a Python
3.13 question, and a 2020 post about a stable C library is not.

So this reads versions and dates out of the question, the title, the body and the url, and reports
what it found:

  - the question names a version (Python 3.13, React 19, v2.1): a result about the same product at a
    different version is marked and down-ranked, one at the same version gets a small credit;
  - the result's own date or a year in its title is older than the question's frame (a "latest" or
    "current" question, or any version-named question): it is marked stale.

Everything here is a heuristic on the text. It cannot tell "Python 3.13" the language from "13" in a
page number, it only sees the text a reader returned, and it never claims a version is compatible:
it flags and it explains, and the item keeps its flags so the caller can decide.
"""
from __future__ import annotations

import datetime as _dt
import re

# "Python 3.13", "React 19", "Node 22.5", "Playwright 1.49.1", "v2.1"
NAMED = re.compile(r"\b([A-Z][A-Za-z0-9.+#-]{1,24})\s+v?(\d+(?:\.\d+){0,3})\b")
# a bare version with at least one dot: 3.13, 1.49.1 (a bare integer is a count, not a version)
BARE = re.compile(r"\b(?:v|version\s+)?(\d+\.\d+(?:\.\d+){0,2})\b")
V_PREFIXED = re.compile(r"\bv(\d+(?:\.\d+){1,3})\b")     # v2.1, v3.13: a version even with no product
YEAR = re.compile(r"\b(19\d\d|20\d\d)\b")
CURRENT_WORDS = re.compile(r"\b(latest|current|newest|today|now|this year|2026|upgrade|migrat\w+|"
                           r"deprecat\w+|still|modern)\b", re.I)

STALE_DAYS = 365 * 2        # an undated-by-version item older than this is marked stale
VERSION_MISMATCH = -0.12
VERSION_MATCH = 0.04
VERSION_NEWER = 0.02
STALE_PENALTY = -0.08


def _nums(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def _cmp(a: str, b: str) -> int:
    """-1 if a is older than b, 0 equal, 1 newer. Missing components count as zero."""
    na, nb = _nums(a), _nums(b)
    n = max(len(na), len(nb))
    na = na + (0,) * (n - len(na))
    nb = nb + (0,) * (n - len(nb))
    return (na > nb) - (na < nb)


def _plausible(version: str, text: str, start: int) -> bool:
    """Whether a number that looks like a version really is one, in the text around it.

    The shapes dev content actually uses are semver (1.2.3), major.minor (3.13), a v prefix (v2.1) and
    "release N". The things that look identical and are not versions: prices ($3.13), years (2026),
    line and page numbers ("line 42", "page 3.13"), issue numbers (#1234), dates (2026-12-15) and
    addresses (192.168.1.1)."""
    before = text[max(0, start - 16):start].lower()
    if "$" in before[-2:] or "#" in before[-2:]:
        return False
    if re.search(r"\b(page|pages|line|lines|step|steps|chapter|section|fig|figure|table|row|col|column|item|no)\.?\s*$", before):
        return False                                   # a page, line or table number
    parts = version.split(".")
    if len(parts) >= 4:
        return False                                   # an address, not a version
    if len(parts) == 1 and len(parts[0]) == 4 and parts[0].startswith(("19", "20")):
        return False                                   # a bare year
    after = text[start + len(version):start + len(version) + 1]
    if after in ("-", "/") and len(parts[0]) == 4:
        return False                                   # the start of a date
    return True


def product_versions(text: str, product: str) -> list:
    """Versions of one named product, anchored to the product's name.

    "Python 3.13", "Python is at 3.13", "Python (3.13)", "Python release 3.13" all count. A version
    with no product next to it does not: a page number, a benchmark figure and a date all look like
    versions to a bare regex, and attributing them to the product the question names is how a tool
    starts calling a manual page stale."""
    text = text or ""
    # "Python 3.13", "Python is at 3.13", "Python (3.13)", "Python release 3.13", "Playwright v1.49.1"
    pat = re.compile(rf"\b{re.escape(product)}\b[^\d\n]{{0,40}}?\b(?:release\s+|v)?(\d+(?:\.\d+){{0,3}})\b", re.I)
    out = []
    for m in pat.finditer(text):
        v = m.group(1)
        if _plausible(v, text, m.start(1)) and v not in out:
            out.append(v)
    return out


def mentions(text: str, with_bare: bool = True) -> list:
    """[{product, version}] found in a piece of text: a capitalised product followed by a version.
    A bare number is reported only with a "v" in front of it ("v2.1"), never as a version on its own."""
    out, seen = [], set()
    for m in NAMED.finditer(text or ""):
        product, version = m.group(1), m.group(2)
        if product.lower() in ("version", "v"):
            continue
        key = (product.lower(), version)
        if key in seen:
            continue
        seen.add(key)
        out.append({"product": product, "version": version})
    if with_bare:
        for m in V_PREFIXED.finditer(text or ""):
            v = m.group(1)
            if any(x["version"] == v for x in out):
                continue
            out.append({"product": "", "version": v})
    return out


def from_question(question: str) -> list:
    """The versions a question asks about. Only named ones ("Python 3.13"): a bare number in a
    question is usually a count ("3 reasons"), and guessing it is a version marks innocent results."""
    return mentions(question, with_bare=False)


def _years(text: str) -> list:
    now_year = _dt.date.today().year
    return sorted({int(y) for y in YEAR.findall(text or "") if 1990 <= int(y) <= now_year + 1})


def assess(it, question: str, now: float | None = None) -> tuple:
    """(delta, notes, flags, detail) for one item against the question's versions and dates."""
    now = now or _dt.datetime.now().timestamp()
    asked = from_question(question)
    item_text = f"{it.title} {it.text} {it.url}"
    found = mentions(item_text)
    delta, notes, flags = 0.0, [], []
    version_ok = False

    for q in asked:
        # anchored to the product's own name: a bare number elsewhere in the page is not its version
        versions_of_q = product_versions(item_text, q["product"])
        if not versions_of_q:
            continue
        best = {"product": q["product"], "version": versions_of_q[0]}
        rel = _cmp(best["version"], q["version"])
        if rel == 0:
            version_ok = True
            delta += VERSION_MATCH
            notes.append(f"{VERSION_MATCH:+.2f} names the version asked about ({q['product']} {q['version']})")
        elif rel < 0:
            delta += VERSION_MISMATCH
            flags.append("version_mismatch")
            notes.append(f"{VERSION_MISMATCH:+.2f} about {q['product']} {best['version']}, and the question "
                         f"asks about {q['version']}")
        else:
            delta += VERSION_NEWER
            notes.append(f"{VERSION_NEWER:+.2f} about a newer {q['product']} ({best['version']}) than the "
                         f"question's {q['version']}")

    # Dates: an old result is worse when the question is about what is current, and a year in the
    # title is the item dating itself even when the platform gave us no timestamp.
    # An item that names the version the question asks about is anchored to it: it is not stale for
    # being old, because the version is the thing that dates it. Otherwise age counts.
    wants_current = (bool(asked) or bool(CURRENT_WORDS.search(question or ""))) and not version_ok
    years = _years(it.title) + _years(it.url)
    if years and wants_current:
        newest = max(years)
        if newest < _dt.date.today().year - 1:
            delta += STALE_PENALTY
            flags.append("stale")
            notes.append(f"{STALE_PENALTY:+.2f} dated {newest} in its title or url, and the question asks "
                         "about what is current")
    if wants_current and it.created_ts:
        age_days = max(0.0, (now - it.created_ts) / 86400)
        if age_days > STALE_DAYS and "stale" not in flags:
            delta += STALE_PENALTY
            flags.append("stale")
            notes.append(f"{STALE_PENALTY:+.2f} published over {STALE_DAYS // 365} years ago, and the "
                         "question asks about what is current")

    detail = {"asked": [f"{q['product']} {q['version']}" for q in asked],
              "item": [f"{f['product']} {f['version']}".strip() for f in found][:5],
              "flags": flags}
    return delta, notes, flags, detail
