"""One source should not take the whole list when others answered too.

Measured 2026-12-15: a question routed to reddit, hn and web came back with five web results in the top
five, and the report said only one source type had answered.
"""
import time

from sourcerouter import engine
from sourcerouter.models import Item


def _it(source, title, trust, n=0):
    return Item(source, title, f"https://example.com/{source}/{n}", text="x", trust=trust,
                created_ts=time.time() - 86400)


def test_a_crowding_source_gives_way_to_the_others():
    items = [_it("web", f"web {i}", 0.5 - i * 0.01, i) for i in range(6)]
    items += [_it("reddit", "reddit thread", 0.44), _it("hn", "hn thread", 0.42)]
    items.sort(key=lambda i: -i.trust)
    shown = engine._mix_sources(items, 8)
    sources = [i.source for i in shown]
    assert sources.count("web") <= engine.PER_SOURCE_CAP
    assert "reddit" in sources and "hn" in sources
    # a source past the cap is left out rather than pushed below the others and back to the top
    assert len(shown) == 5


def test_one_source_alone_still_fills_the_list():
    items = [_it("web", f"web {i}", 0.5 - i * 0.01, i) for i in range(6)]
    shown = engine._mix_sources(items, 5)
    assert len(shown) == 5 and all(i.source == "web" for i in shown)


def test_order_is_still_by_trust():
    items = [_it("web", f"web {i}", 0.5 - i * 0.01, i) for i in range(6)]
    items += [_it("reddit", "reddit thread", 0.49)]
    items.sort(key=lambda i: -i.trust)
    shown = engine._mix_sources(items, 5)
    assert [i.trust for i in shown] == sorted((i.trust for i in shown), reverse=True)


def test_a_short_list_is_not_padded():
    items = [_it("web", "a", 0.5), _it("reddit", "b", 0.4)]
    assert len(engine._mix_sources(items, 8)) == 2
