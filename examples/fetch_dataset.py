"""Print one JSON object per line from a completed run's dataset."""

import argparse
import json
import os
import sys

from apify_client import ApifyClient


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_id", help="The datasetId printed by basic_run.py")
    args = parser.parse_args()

    client = ApifyClient(os.environ["APIFY_TOKEN"])
    rows = client.dataset(args.dataset_id).iterate_items()
    first = next(rows, None)
    if first is None:
        print("The dataset is empty.", file=sys.stderr)
        return

    print(json.dumps(first))
    for row in rows:
        print(json.dumps(row))


if __name__ == "__main__":
    main()
