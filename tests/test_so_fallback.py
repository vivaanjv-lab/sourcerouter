"""Stack Overflow's API quota is 300 requests a day, and its HTML search answers 403 to this machine.
A web search restricted to the site still returns the questions, so a spent quota is a thin read, not a
blank."""
from sourcerouter.models import Item, ReaderResult
from sourcerouter.readers import stackoverflow as so, web


def _stub(monkeypatch, items):
    monkeypatch.setattr(web, "read", lambda q, n=8: ReaderResult("web", list(items)))


def test_only_question_links_are_kept_and_labelled(monkeypatch):
    _stub(monkeypatch, [Item("web", "pandas copy warning", "https://stackoverflow.com/questions/20625582/how-to-deal-with-settingwithcopywarning", text="s"),
                        Item("web", "a blog", "https://example.com/x")])
    res = so.via_web("SettingWithCopyWarning", 5, why="quota")
    assert len(res.items) == 1 and "quota" in res.items[0].extra["via"]
    assert "web search" in res.note


def test_a_429_uses_the_fallback(monkeypatch):
    class Boom:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None):
            raise RuntimeError("Client error '429 Too Many Requests' for url 'https://api.stackexchange.com/2.3/search/advanced'")

    monkeypatch.setattr(so, "client", lambda *a, **k: Boom())
    _stub(monkeypatch, [Item("web", "pandas copy warning", "https://stackoverflow.com/questions/1/x", text="s")])
    res = so.read("SettingWithCopyWarning", 5)
    assert res.items and "quota exhausted" in res.note


def test_another_failure_is_still_reported_as_an_error(monkeypatch):
    class Boom:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None):
            raise RuntimeError("connection reset")

    monkeypatch.setattr(so, "client", lambda *a, **k: Boom())
    res = so.read("anything", 3)
    assert not res.items and res.error and "connection reset" in res.error


def test_nothing_from_web_search_says_so(monkeypatch):
    _stub(monkeypatch, [])
    res = so.via_web("q", 3, why="quota")
    assert not res.items and "quota" in res.skipped and "web search" in res.skipped
