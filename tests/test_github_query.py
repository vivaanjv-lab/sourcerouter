from sourcerouter.readers.github import _q, MAXQ, MAXWORDS

LONG = ("Playwright fail Chromium inside Docker sandbox error e.g. Running as root without --no-sandbox not chrome "
        "sandbox setuid sandbox errors people actually fix Include official Playwright Docker guidance common flags "
        "like --no-sandbox seccomp AppArmor issues real-world fixes GitHub issues Stack Overflow docs.")


def test_long_query_fits():
    for suffix in (" in:name,description,readme", " is:issue"):
        out = _q(LONG, suffix)
        assert len(out) <= MAXQ
        assert out.endswith(suffix)
        assert out.startswith("Playwright fail Chromium")


def test_short_query_unchanged():
    assert _q("ruff flake8", " is:issue") == "ruff flake8 is:issue"


def test_term_cap():
    out = _q(" ".join(["w%d" % i for i in range(60)]), " is:issue")
    assert len(out.replace(" is:issue", "").split()) <= MAXWORDS
