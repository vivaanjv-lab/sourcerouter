import logging
logging.getLogger('httpx').setLevel(logging.WARNING)
import httpx
UA = "sourcerouter/0.1 (+research tool; contact: set SOURCEROUTER_CONTACT)"


def client(headers=None, timeout=15.0):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        h.update(headers)
    return httpx.Client(headers=h, timeout=timeout, follow_redirects=True)
