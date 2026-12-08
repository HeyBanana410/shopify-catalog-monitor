from types import SimpleNamespace

import requests

import canary_monitor


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_sync_beta_preserves_other_tags_and_prefers_latest(monkeypatch):
    actor = {
        "data": {
            "taggedBuilds": {
                "latest": {"buildId": "build-new"},
                "beta": {"buildId": "build-old"},
                "stable": {"buildId": "build-stable"},
            }
        }
    }
    builds = {"data": {"items": [
        {"id": "build-new", "buildNumber": "42", "status": "SUCCEEDED"},
        {"id": "build-old", "buildNumber": "41", "status": "SUCCEEDED"},
    ]}}
    get_responses = iter([FakeResponse(actor), FakeResponse(builds)])
    captured = {}
    monkeypatch.setattr(canary_monitor.requests, "get", lambda *args, **kwargs: next(get_responses))

    def fake_put(url, **kwargs):
        captured.update(kwargs["json"]["taggedBuilds"])
        return FakeResponse({"data": {}})

    monkeypatch.setattr(canary_monitor.requests, "put", fake_put)

    assert canary_monitor.sync_beta_tag_to_latest("token", "actor") is True
    assert captured == {
        "latest": {"buildId": "build-new"},
        "beta": {"buildId": "build-new"},
        "stable": {"buildId": "build-stable"},
    }


def test_sync_beta_falls_back_to_first_successful_build(monkeypatch):
    actor = {"data": {"taggedBuilds": {"latest": {"buildId": "failed"}}}}
    builds = {"data": {"items": [
        {"id": "building", "status": "BUILDING"},
        {"id": "success", "buildNumber": "7", "status": "SUCCEEDED"},
    ]}}
    get_responses = iter([FakeResponse(actor), FakeResponse(builds)])
    captured = {}
    monkeypatch.setattr(canary_monitor.requests, "get", lambda *args, **kwargs: next(get_responses))

    def fake_put(url, **kwargs):
        captured.update(kwargs["json"]["taggedBuilds"])
        return FakeResponse({"data": {}})

    monkeypatch.setattr(canary_monitor.requests, "put", fake_put)

    assert canary_monitor.sync_beta_tag_to_latest("token", "actor") is True
    assert captured["beta"] == {"buildId": "success"}
    assert captured["latest"] == {"buildId": "failed"}


def test_sync_beta_api_failure_is_warning_only(monkeypatch):
    def fail_request(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(canary_monitor.requests, "get", fail_request)

    assert canary_monitor.sync_beta_tag_to_latest("token", "actor") is False
