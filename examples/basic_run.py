"""Run the Actor once and print the run and dataset IDs."""

import json
import os

from apify_client import ApifyClient


ACTOR_ID = "lingfong/shopify-catalog-monitor"
RUN_INPUT = {"source_id": "demo_store_01"}


def main() -> None:
    client = ApifyClient(os.environ["APIFY_TOKEN"])
    run = client.actor(ACTOR_ID).call(run_input=RUN_INPUT)
    if run is None:
        raise SystemExit("Apify returned no run.")
    if run["status"] != "SUCCEEDED":
        raise SystemExit(f"Run {run['id']} ended with status {run['status']}.")
    print(json.dumps({"runId": run["id"], "datasetId": run["defaultDatasetId"]}))


if __name__ == "__main__":
    main()
