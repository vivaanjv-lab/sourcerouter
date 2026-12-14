from sourcerouter.readers.github import _q, MAXQ, MAXWORDS

LONG = ("Playwright fail Chromium inside Docker sandbox error e.g. Running as root without --no-sandbox not chrome "
        "sandbox setuid sandbox errors people actually fix Include official Playwright Docker guidance common flags "
        "like --no-sandbox seccomp AppArmor issues real-world fixes GitHub issues Stack Overflow docs.")

RUN04 = ("fix No usable sandbox error running Playwright Chromium Docker as root Playwright browser fails Docker "
         "container running as root error Chromium sandbox --no-sandbox seccomp workarounds")


def test_long_query_fits():
    for suffix in (" in:name,description,readme", " is:issue"):
        out = _q(LONG, suffix)
        assert len(out) <= MAXQ
        assert out.endswith(suffix)
        assert out.startswith("Playwright")      # the product name is the topic, and it comes first


def test_short_query_unchanged():
    assert _q("ruff flake8", " is:issue") == "ruff flake8 is:issue"


def test_term_cap():
    out = _q(" ".join(["w%d" % i for i in range(60)]), " is:issue")
    assert len(out.replace(" is:issue", "").split()) <= MAXWORDS


def test_late_flag_survives_the_cut():
    """The 422 fix cut from the tail, which is where the term that names the fix lives."""
    out = _q(RUN04, " in:name,description,readme")
    assert "Playwright" in out and "Docker" in out
    assert "--no-sandbox" in out
    assert out.count("sandbox") >= 1


def test_instruction_padding_is_dropped():
    out = _q(LONG, " in:name,description,readme")
    for padding in ("Include", "official", "guidance", "people", "actually", "real-world", "docs", "e.g."):
        assert padding not in out, padding


def test_years_do_not_take_a_slot():
    out = _q("uv faster pip python packages 2026 benchmark 2025-2026", " is:issue")
    assert "2026" not in out and "2025-2026" not in out
    assert "uv" in out and "pip" in out


def test_repeated_terms_kept_once():
    assert _q("sandbox sandbox sandbox Playwright", " is:issue").count("sandbox") == 1


def test_a_query_of_pure_noise_still_searches_something():
    assert _q("Include official guidance docs", " is:issue") == "Include official guidance docs is:issue"
