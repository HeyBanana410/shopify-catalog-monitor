"""Run a canary Actor build and decide whether a bounded repair is needed."""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

STATE_PATH = Path(__file__).with_name("ops_state.json")
API = "https://api.apify.com/v2"


def read_state():
    default = {"failure_streak": 0, "repair_attempts_24h": 0,
               "last_repair_date": None, "circuit_breaker_open": False}
    if STATE_PATH.exists():
        try:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            default.update(state)
        except (ValueError, OSError):
            pass
    return default


def save_state(state):
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def output_needs_heal(value):
    output = os.getenv("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"needs_heal={str(value).lower()}\n")


def telegram(text):
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if token and chat_id:
        try:
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat_id, "text": text}, timeout=15).raise_for_status()
        except requests.RequestException as exc:
            print(f"Telegram notification failed: {exc}", file=sys.stderr)


def sync_beta_tag_to_latest(token=None, actor_id=None):
    """Move the beta tag to the preferred successful build without dropping other tags."""
    token = token or os.getenv("APIFY_TOKEN")
    actor_id = actor_id or os.getenv("APIFY_ACTOR_ID")
    if not token or not actor_id:
        print("[WARN] Cannot sync beta tag: APIFY_TOKEN or APIFY_ACTOR_ID is missing.", file=sys.stderr)
        return False

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    actor_url = f"{API}/actors/{actor_id}"
    try:
        actor_response = requests.get(actor_url, headers=headers, timeout=30)
        actor_response.raise_for_status()
        actor_data = actor_response.json().get("data") or {}
        tagged_builds = dict(actor_data.get("taggedBuilds") or {})

        builds_response = requests.get(
            f"{API}/actors/{actor_id}/builds",
            headers=headers,
            params={"limit": 10, "desc": "true"},
            timeout=30,
        )
        builds_response.raise_for_status()
        builds_data = builds_response.json().get("data") or {}
        builds = builds_data.get("items") or []
        successful = [build for build in builds if build.get("status") == "SUCCEEDED"]
        latest_build_id = (tagged_builds.get("latest") or {}).get("buildId")
        target = next((build for build in successful if build.get("id") == latest_build_id), None)
        if target is None and successful:
            target = successful[0]
        if target is None or not target.get("id"):
            print("[WARN] Cannot sync beta tag: no successful build was found.", file=sys.stderr)
            return False

        target_build_id = target["id"]
        if (tagged_builds.get("beta") or {}).get("buildId") == target_build_id:
            print(f"[INFO] Beta tag already points to build {target.get('buildNumber', 'unknown')} ({target_build_id}).")
            return True

        tagged_builds["beta"] = {"buildId": target_build_id}
        update_response = requests.put(
            actor_url,
            headers=headers,
            json={"taggedBuilds": tagged_builds},
            timeout=30,
        )
        update_response.raise_for_status()
        print(f"[INFO] Synced beta tag to build {target.get('buildNumber', 'unknown')} ({target_build_id})")
        return True
    except Exception as exc:
        print(f"[WARN] Could not sync beta tag: {exc}", file=sys.stderr)
        return False


def run_canary(token, actor_id):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    response = requests.post(f"{API}/acts/{actor_id}/runs?build=beta",
                             headers=headers, json={"source_id": "demo_store_01", "is_canary": True,
                                                    "only_emit_changes": False}, timeout=30)
    response.raise_for_status()
    run = response.json()["data"]
    run_id = run["id"]
    deadline = time.monotonic() + 20 * 60
    while time.monotonic() < deadline:
        data = requests.get(f"{API}/actor-runs/{run_id}", headers=headers, timeout=30)
        data.raise_for_status()
        run = data.json()["data"]
        if run["status"] in {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}:
            break
        time.sleep(10)
    else:
        raise TimeoutError("Canary run did not finish within 20 minutes")
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Canary run ended with status {run['status']}")
    dataset_id = run.get("defaultDatasetId")
    items = requests.get(f"{API}/datasets/{dataset_id}/items?limit=1", headers=headers, timeout=30)
    items.raise_for_status()
    records = items.json()
    if not records or not records[0].get("title") or float(records[0].get("price", 0)) <= 0:
        raise RuntimeError("Canary dataset did not contain a valid first product")


def main():
    actor_id = os.getenv("APIFY_ACTOR_ID")
    if not actor_id:
        print("APIFY_ACTOR_ID is empty; skipping canary.")
        output_needs_heal(False)
        return 0
    token = os.getenv("APIFY_TOKEN")
    if not token:
        print("APIFY_TOKEN is missing", file=sys.stderr)
        return 1
    sync_beta_tag_to_latest(token, actor_id)
    repository = os.getenv("GITHUB_REPOSITORY", "unknown repository")
    state = read_state()
    now = datetime.now(timezone.utc)
    last = state.get("last_repair_date")
    if last:
        try:
            elapsed = now - datetime.fromisoformat(last.replace("Z", "+00:00"))
            if elapsed >= timedelta(hours=24):
                state["repair_attempts_24h"] = 0
        except ValueError:
            state["repair_attempts_24h"] = 0
    if state.get("circuit_breaker_open"):
        print("Circuit breaker is open; skipping automatic repair.")
        output_needs_heal(False)
        save_state(state)
        return 0
    try:
        run_canary(token, actor_id)
        state["failure_streak"] = 0
        state["circuit_breaker_open"] = False
        output_needs_heal(False)
        telegram(f"Shopify monitor canary passed for {repository}.")
    except Exception as exc:
        print(f"Canary failed: {exc}", file=sys.stderr)
        state["failure_streak"] = int(state.get("failure_streak", 0)) + 1
        if state["failure_streak"] >= 2:
            if int(state.get("repair_attempts_24h", 0)) < 2:
                state["repair_attempts_24h"] = int(state.get("repair_attempts_24h", 0)) + 1
                state["last_repair_date"] = now.isoformat()
                output_needs_heal(True)
            else:
                state["circuit_breaker_open"] = True
                output_needs_heal(False)
                telegram(f"STOP: Shopify monitor circuit breaker opened for {repository}; 24-hour repair limit reached. Please inspect manually.")
        else:
            output_needs_heal(False)
    save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
