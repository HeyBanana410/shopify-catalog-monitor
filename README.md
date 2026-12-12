# Shopify Catalog Monitor

Use a **Shopify competitor price tracker**, **restock alert monitor**, and **Shopify store catalog scraper** to power **e-commerce price intelligence** for approved public catalogs. The Actor validates product and variant data, detects price and stock changes, and publishes structured Dataset items for competitor monitoring workflows.

Use it to monitor competitor product launches, price drops, availability, discounts, and assortment changes through Apify. Requests are restricted to the approved Shopify store IDs in `sources_config.json`.

## Features

- Tracks price, availability, variant assortment, product listing age, discounts, `price_delta`, and `restock_alert`.
- Supports optional named-store fingerprinting to emit only new products or price/stock changes across scheduled runs.
- Filters by variant price range, discount status, product age, product handle, and product tags.
- Emits and charges only new or changed products by default. Set `only_emit_changes` to `false` for a complete scan.
- Supports Apify Dataset output for automation and analytics.

## Quick start

Run the Actor with an approved source ID. An empty `product_handles` list monitors the available catalog.

```json
{
  "source_id": "demo_store_01",
  "product_handles": [],
  "min_price": 50,
  "max_price": 250,
  "only_discounted": true,
  "max_days_since_published": 30,
  "include_tags": ["new", "sale"],
  "only_emit_changes": true,
  "dedupStoreName": "my-store-watch"
}
```

## Input parameters

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source_id` | string | `demo_store_01` | Required approved store ID. See the store list below. |
| `product_handles` | string array | `[]` | Optional exact product handles. Empty monitors all available products. |
| `min_price` | number or null | `null` | Keep variants priced at or above this value. |
| `max_price` | number or null | `null` | Keep variants priced at or below this value. |
| `only_discounted` | boolean | `false` | Keep products whose lowest priced matching variant has a valid compare at discount. |
| `max_days_since_published` | integer or null | `null` | Keep products published within this many days. Missing listing dates do not match. |
| `include_tags` | string array | `[]` | Keep products matching any listed tag, case insensitively. Empty disables tag filtering. |
| `only_emit_changes` | boolean | `true` | Emit and charge new or changed products only. `false` emits every matching product. |
| `deduplicate_across_runs` | boolean | Alias | Legacy alias for `only_emit_changes`, used when `only_emit_changes` is omitted. |
| `dedupStoreName` | string | `""` | Optional custom Key-Value Store, e.g. `my-store-watch`. Leave blank for the normal sample-producing mode. When set, only new products or price/stock changes are emitted. Limited permissions fall back to all results. |
| `use_proxy` | boolean | `false` | Enable Apify Proxy for catalog requests. |

## Output fields

Each Dataset record describes one product. `variants` contains validated variant records with `id`, `price`, `available`, `inventory_quantity`, `discount_amount`, and `discount_pct`.

| Field | Description |
| --- | --- |
| `source_id` | Approved Shopify store ID. |
| `handle` | Shopify product handle. |
| `title` | Product title with surrounding whitespace removed. |
| `price` | Lowest price among variants that pass validation and active price filters. |
| `currency` | Configured three letter store currency. |
| `available` | Whether at least one included variant is available. |
| `variants` | Validated variants with IDs, prices, availability, inventory, and discount metrics. |
| `change_type` | Existing product delta label or cross run state such as `new`, `price_changed`, `stock_changed`, or `unchanged`. Unchanged records are omitted by default. |
| `price_delta` | Price difference from the last usable snapshot in store currency; increases are positive and decreases negative. Null without a previous price. |
| `restock_alert` | True when the product moves from unavailable to available. |
| `discount_amount` | Discount amount for the variant setting the product price, rounded to two decimals. Null without an active discount. |
| `discount_pct` | Discount percentage for the selected price variant, rounded to one decimal. Null without an active discount. |
| `days_since_published` | UTC calendar days since publication, falling back to creation date. Null if no usable timestamp exists. |
| `in_stock_variants_count` | Count of included variants marked available. |
| `total_variants_count` | Count of included validated variants. |

## Supported Shopify stores

| Brand | Category | `source_id` |
| --- | --- | --- |
| Allbirds | Apparel and footwear | `demo_store_01` |
| Alo Yoga | Apparel and activewear | `alo_yoga_store` |
| Fenty Beauty | Beauty and personal care | `fenty_beauty` |
| Frank Body | Beauty and personal care | `frank_body` |
| Parachute Home | Home and bedding | `parachute_home` |
| Wildflower Cases | Phone accessories | `wildflower_cases` |
| Concepts | Sneakers and streetwear | `concepts` |

## Automation & Competitor Alert Integration

In n8n or Make, schedule an Apify Actor run daily with the approved `source_id` and `only_emit_changes: true`. Read the run's default Dataset items, branch on `change_type` such as `new` or `price_changed`, then send a Slack message or append rows to Google Sheets. Include the product title, price, store, and product URL assembled from its approved store domain and handle. Schedule separate runs for each approved store you monitor.

Use the Apify Python client to launch a scheduled run and forward new or discounted records to your alert integrations:

```python
import os
from apify_client import ApifyClient

client = ApifyClient(os.environ["APIFY_TOKEN"])
run = client.actor(os.environ["APIFY_ACTOR_ID"]).call(run_input={
    "source_id": "demo_store_01",
    "only_emit_changes": True,
})
items = client.dataset(run["defaultDatasetId"]).list_items().items

for item in items:
    if item["change_type"] in {"new", "price_changed", "stock_changed"}:
        print(item["title"], item["price"], item["change_type"])
        # Send item to your Slack webhook or append a row with your Sheets integration.
```

Store `APIFY_TOKEN` and `APIFY_ACTOR_ID` in your automation platform's secret settings. A daily schedule can be configured in Apify, n8n, or Make.

## Billing

Normal runs charge one `item-checked` event for each Dataset product actually emitted. With the default change filter, an unchanged product is skipped and not charged. Canary runs set `is_canary` internally and do not incur item events. Check the Apify Store listing for current event pricing and platform fees.

## Safe use

The Actor accepts only configured store IDs, uses the corresponding HTTPS product endpoint, rejects non public DNS results, and blocks redirects. It does not bypass CAPTCHAs, login walls, or access controls. Follow each store's terms and applicable law.

## Sample Output

Redacted illustrative Shopify record. `price_delta` is negative because the selected price fell; `restock_alert` marks the transition back into stock.

```json
{
  "source_id": "demo_store_01",
  "handle": "trail-shell-jacket",
  "title": "Trail Shell Jacket",
  "price": 120.0,
  "currency": "USD",
  "available": true,
  "variants": [
    {"id": 1001, "price": 120.0, "available": true, "inventory_quantity": 12, "discount_amount": null, "discount_pct": null}
  ],
  "change_type": "restock",
  "discount_amount": null,
  "discount_pct": null,
  "days_since_published": 18,
  "in_stock_variants_count": 1,
  "total_variants_count": 1,
  "price_delta": -5.0,
  "restock_alert": true
}
```

## No-code scheduled monitoring

1. Create a daily run in **Apify Schedule** for each approved Shopify store you track.
2. Set a custom `dedupStoreName`, such as `my-store-watch`, in each schedule's input. Subsequent runs emit new products and price or inventory changes only.
3. Add an Apify `ACTOR.RUN.SUCCEEDED` webhook and point it to Slack, Feishu, Make, or n8n. Fetch the completed run's Dataset items by run ID and send the new price/restock records into your alert workflow.

## MCP & AI Agent Integration

Install this Actor as a remote MCP server in Claude Code:

```bash
claude mcp add --transport http approved-shopify-catalog-monitor "https://mcp.apify.com?tools=lingfong/approved-shopify-catalog-monitor"
```

For other MCP clients, add this remote server configuration:

```json
{
  "mcpServers": {
    "approved-shopify-catalog-monitor": {
      "type": "http",
      "url": "https://mcp.apify.com?tools=lingfong/approved-shopify-catalog-monitor"
    }
  }
}
```

This Actor runs in `Limited permissions` mode. External AI agents can call it directly without an Apify account using prepaid credentials through Apify AGI (x402 USDC, MPP, or Skyfire); usage is billed automatically per event.
