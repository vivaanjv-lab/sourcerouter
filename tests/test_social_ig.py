"""No browser needed: checks the saved-grid reveal logic against a fake page."""
from sourcerouter.readers import social


class FakeLocator:
    def __init__(self, page, sel):
        self.page, self.sel = page, sel
        self.first = self

    def count(self):
        if self.sel == social.IG_POSTS:
            return 1 if self.page.posts else 0
        return 1 if self.page.has_tab else 0

    def click(self, timeout=None):
        if self.sel == social.IG_POSTS or not self.page.has_tab:
            raise RuntimeError("no such element")
        self.page.posts = 21  # the tab click mounts the grid


class FakePage:
    def __init__(self, posts=0, has_tab=True):
        self.posts, self.has_tab = posts, has_tab

    def locator(self, sel):
        return FakeLocator(self, sel)

    def wait_for_selector(self, sel, timeout=None):
        if not self.posts:
            raise RuntimeError("timeout")


def test_clicks_all_posts_tab_when_grid_empty():
    page = FakePage(posts=0, has_tab=True)
    social._reveal_saved_grid(page)
    assert page.posts == 21


def test_no_click_when_grid_already_loaded():
    page = FakePage(posts=5, has_tab=True)
    social._reveal_saved_grid(page)
    assert page.posts == 5


def test_missing_tab_is_not_fatal():
    page = FakePage(posts=0, has_tab=False)
    social._reveal_saved_grid(page)  # must not raise
    assert page.posts == 0


def test_linkedin_items_fall_back_to_search_url():
    from sourcerouter.readers.social import _linkedin_items
    posts = [{"text": "a post with a permalink", "url": "https://www.linkedin.com/pulse/x/", "author": "https://www.linkedin.com/in/a/"},
             {"text": "a post with no permalink", "url": "", "author": ""},
             {"text": "", "url": "", "author": ""}]
    items = _linkedin_items(posts, "https://www.linkedin.com/search/results/content/?keywords=q", 5)
    assert len(items) == 2
    assert items[0].url == "https://www.linkedin.com/pulse/x/"
    assert items[1].url.endswith("#post-2")
