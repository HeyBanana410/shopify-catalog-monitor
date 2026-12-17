# Shopify Catalog Monitor

[Apify Store](https://apify.com/lingfong/shopify-catalog-monitor) · [GitHub repository](https://github.com/HeyBanana410/shopify-catalog-monitor)

## What this Actor does

Shopify Catalog Monitor helps ecommerce and merchandising teams check prices and availability on approved public Shopify stores. It reads the selected storefront's public catalog and writes one product record with its matching variants, discount information, price movement and restock signal to an Apify dataset.

## Why use it

- Read public catalog JSON directly from a configured storefront. Direct HTTPS is the default.
- Narrow a check by product handle, tag, price range, discount or listing age.
- Compare the selected price and product availability with a stored snapshot when it is available.
- Reduce repeated output with default change detection or a named fingerprint store.
- Export results as JSON or CSV for reporting, scheduled checks and downstream alerts.

## Example output

These selected fields come from the first row of a successful Allbirds run on December 18, 2026. That run returned 30 products.

```json
{
  "source_id": "demo_store_01",
  "handle": "mens-wool-cruiser-waterproof-dark-grey",
  "title": "Men's Wool Cruiser Waterproof - Dark Grey (Light Grey Sole)",
  "price": 112,
  "currency": "USD",
  "available": false,
  "price_delta": null,
  "restock_alert": false,
  "change_type": "new"
}
```

The price is the lowest among included variants. Availability is true when any included variant is available. Here, `price_delta: null` means the Actor had no usable prior price and `change_type: "new"` means the row was new to the available history. The complete dataset row also contains `variants`, discounts, listing age and variant counts. [Output schema](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/docs/output-schema.md)

![Apify Console dataset table showing Succeeded and the Allbirds product results](https://api.apify.com/v2/key-value-stores/SOd2nifO5RaIwaHIx/records/output-example.png?signature=1mKX11jmr077kxliwhQJO)

## How to run

1. Open the [Actor input in Apify Store](https://apify.com/lingfong/shopify-catalog-monitor/input) and select **Try for free**.
2. Keep the default Allbirds source and leave the optional filters blank for a first check. The smallest valid JSON input is:

   ```json
   {"source_id":"demo_store_01"}
   ```

3. Select **Start**, then open **Output**. Use **Commercial Product Overview** for the main fields or **All fields** for nested variants. Use the run's **Export** button for JSON or CSV.

![Apify Console default Input form with Allbirds selected and optional filters empty](https://api.apify.com/v2/key-value-stores/SOd2nifO5RaIwaHIx/records/input-example.png?signature=AsQ93b2jvsPeyJzr1eDG)

See the [input schema](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/docs/input-schema.md) for all fields and effective defaults.

## Use cases

- Compare the lowest listed prices for selected product handles on a scheduled basis.
- Route rows with `restock_alert: true` to a merchandising workflow when a usable prior snapshot exists.
- Export discounted products and their available variant counts to a recurring catalog report.

## Coverage and limitations

The configured storefronts are Allbirds, Alo Yoga, Fenty Beauty, Frank Body, Parachute Home, Wildflower Cases and Concepts. Each source is configured in USD. Regional coverage and refresh timing depend on the configured storefront and the public feed it returns.

The Actor checks one response from one store each run, with no pagination and a cap of 100 qualifying products. An endpoint may omit inventory details, block requests or change its response. Changes between runs and products removed from the response can go unreported. Price and restock signals require comparable snapshots. History can be unavailable under limited storage permissions, and ordinary date rollover can produce a changed row in default history mode. [Sources and IDs](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/docs/data-sources.md) · [Limitations and change detection](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/docs/limitations.md)

## Pricing

The Store lists **$2.00 per 1,000 `item-checked` events** before tier discounts. The Actor attempts one event per emitted product row after writing it to the dataset. A zero-row run attempts zero product events. The current public configuration has no separate start event and does not pass Apify platform usage costs to the user. Check your run's charged events and current tier for the amount billed. [Store pricing](https://apify.com/lingfong/shopify-catalog-monitor/pricing) · [Billing details](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/docs/pricing.md)

## Integrations

**Python.** Use Python 3.11 or later, install `apify-client>=2.5,<3`, and set `APIFY_TOKEN` in your environment. The hosted Actor uses Python 3.11. From the repository root, run the first example and pass its printed `datasetId` to the second.

```bash
python -m pip install "apify-client>=2.5,<3"
python examples/basic_run.py
python examples/fetch_dataset.py DATASET_ID
```

**REST API.** With the same environment variable set, start the Actor through the API. The response includes the run ID and default dataset ID. Wait for status `SUCCEEDED` before retrieving the dataset.

```bash
curl --fail-with-body --request POST \
  'https://api.apify.com/v2/acts/lingfong~shopify-catalog-monitor/runs' \
  --header "Authorization: Bearer ${APIFY_TOKEN}" \
  --header 'Content-Type: application/json' \
  --data '{"source_id":"demo_store_01"}'
```

Use the [run status endpoint](https://docs.apify.com/api/v2/actor-run-get) and [dataset items endpoint](https://docs.apify.com/api/v2/dataset-items-get) with the same authorization header.

**Schedules and alerts.** Create an Apify schedule for your chosen store, then use a successful-run webhook to retrieve the dataset and route selected rows. The illustrative Python schedule example creates an enabled daily check at 09:00 UTC when invoked. [Scheduled example](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/examples/scheduled_monitoring.py) · [Apify schedules](https://docs.apify.com/actors/running/schedules) · [Apify webhooks](https://docs.apify.com/platform/integrations/webhooks)

The repository's source code and documentation are available under the [MIT License](https://github.com/HeyBanana410/shopify-catalog-monitor/blob/main/LICENSE). Third-party catalog content remains subject to its owners' rights and applicable terms.
