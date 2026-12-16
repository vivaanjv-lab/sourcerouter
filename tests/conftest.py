"""Shared test setup.

The Reddit reader remembers what each route did for the life of the process, so a second question in the
same run does not pay the same refusal twice. That memory has to be cleared between tests, or one test's
"Reddit answered 403" becomes the next test's starting state and a reader that works looks broken.
"""
import pytest


@pytest.fixture(autouse=True)
def _fresh_reddit_session():
    from sourcerouter.readers import reddit
    reddit.reset_session()
    yield
    reddit.reset_session()
