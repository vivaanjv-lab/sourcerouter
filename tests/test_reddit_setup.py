"""The Reddit app credential path has to be fixable in two minutes by a stranger.

Reddit is thin from a datacenter IP, and the documented fix is a free script app. These tests hold the
diagnosis: missing file, malformed file, missing fields, rejected credentials - each with the exact path
and the exact steps, because "configure Reddit credentials" is not actionable.
"""
import json

from sourcerouter.readers import reddit


def test_no_file_says_where_to_put_it_and_what_to_create(monkeypatch, tmp_path):
    monkeypatch.setattr(reddit, "CREDS", tmp_path / "reddit.json")
    d = reddit.diagnose()
    assert d["exists"] is False and d["ok"] is False
    assert str(tmp_path / "reddit.json") in d["hint"]
    assert "prefs/apps" in d["hint"] and "script" in d["hint"] and "localhost:8080" in d["hint"]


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
