"""Illustrative example that creates an enabled daily Apify schedule at 09:00 UTC."""

import argparse
import json
import os

from apify_client import ApifyClient

from basic_run import ACTOR_ID, RUN_INPUT


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="A unique name for the new schedule")
    args = parser.parse_args()

    client = ApifyClient(os.environ["APIFY_TOKEN"])
    actor = client.actor(ACTOR_ID).get()
    if actor is None:
        raise SystemExit(f"Actor {ACTOR_ID} is unavailable.")

    schedule = client.schedules().create(
        name=args.name,
        cron_expression="0 9 * * *",
        timezone="UTC",
        is_enabled=True,
        is_exclusive=True,
        actions=[
            {
                "type": "RUN_ACTOR",
                "actorId": actor["id"],
                "runInput": {
                    "body": json.dumps({**RUN_INPUT, "only_emit_changes": True}),
                    "contentType": "application/json",
                },
            },
        ],
    )
    print(schedule["id"])


if __name__ == "__main__":
    main()
