import logging
logging.getLogger('httpx').setLevel(logging.WARNING)
import httpx
from .netguard import hooks

UA = "sourcerouter/0.1 (+research tool; contact: set SOURCEROUTER_CONTACT)"


def client(headers=None, timeout=15.0, allow_hosts=()):
    """The one HTTP client for the package.

    Redirects stay on, but httpx fires the guard's request hook once per hop, so a redirect to a
    private, loopback or cloud metadata address is refused before a connection is opened.
    allow_hosts is the test seam (see netguard.hooks); nothing in the package passes it.
    """
    h = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        h.update(headers)
    return httpx.Client(headers=h, timeout=timeout, follow_redirects=True,
                        event_hooks=hooks(allow_hosts))
