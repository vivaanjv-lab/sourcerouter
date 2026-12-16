"""The Reddit app credential path has to be fixable in two minutes by a stranger.

Reddit is thin from a datacenter IP, and the documented fix is a free script app. These tests hold the
diagnosis: missing file, malformed file, missing fields, rejected credentials - each with the exact path
and the exact steps, because "configure Reddit credentials" is not actionable.
"""
import json

from sourcerouter.readers import reddit


def test_no_file_says_where_to_put_it_and_that_reddit_issues_no_new_ones(monkeypatch, tmp_path):
    """The hint used to walk a stranger through creating an app at prefs/apps. Reddit closed that in
    November 2025, so the honest hint names the path, says an existing app still works, and says there is
    no free replacement - rather than sending someone to a page that no longer creates anything."""
    monkeypatch.setattr(reddit, "CREDS", tmp_path / "reddit.json")
    d = reddit.diagnose()
    assert d["exists"] is False and d["ok"] is False
    assert str(tmp_path / "reddit.json") in d["hint"]
    assert "no longer creates a usable app" in d["hint"]
    assert "already have" in d["hint"] and "2027-01-12" in d["hint"]
    assert "no free replacement" in d["hint"]


def test_a_malformed_file_is_named_as_such(monkeypatch, tmp_path):
    p = tmp_path / "reddit.json"
    p.write_text("{not json")
    monkeypatch.setattr(reddit, "CREDS", p)
    d = reddit.diagnose()
    assert d["exists"] and not d["parsed"] and "not valid JSON" in d["token"]


def test_missing_fields_are_named(monkeypatch, tmp_path):
    p = tmp_path / "reddit.json"
    p.write_text(json.dumps({"client_id": "abc"}))
    monkeypatch.setattr(reddit, "CREDS", p)
    d = reddit.diagnose()
    assert "client_secret" in d["token"] and d["ok"] is False


def test_rejected_credentials_tell_the_user_what_to_check(monkeypatch, tmp_path):
    p = tmp_path / "reddit.json"
    p.write_text(json.dumps({"client_id": "abc", "client_secret": "def"}))
    monkeypatch.setattr(reddit, "CREDS", p)
    monkeypatch.setattr(reddit, "_token", lambda: "")
    d = reddit.diagnose()
    assert "refused" in d["token"] and "script" in d["hint"]


def test_a_working_credential_reports_ok(monkeypatch, tmp_path):
    p = tmp_path / "reddit.json"
    p.write_text(json.dumps({"client_id": "abc", "client_secret": "def"}))
    monkeypatch.setattr(reddit, "CREDS", p)
    monkeypatch.setattr(reddit, "_token", lambda: "tok")
    d = reddit.diagnose()
    assert d["ok"] is True and d["fields"] == ["client_id", "client_secret", "user_agent"]
