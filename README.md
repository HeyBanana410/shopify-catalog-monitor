# Shopify Catalog Price & Restock Monitor

Monitor approved public Shopify catalogs through each store’s public `/products.json` endpoint. This purpose-built catalog monitor does not use a headless browser or require residential proxies, so requests are lightweight and avoid browser-rendering variability. It supports native `dedupStoreName` cross-run product fingerprinting and derives `price_delta` (price movement) and `restock_alert` (out-of-stock to in-stock transition).

Designed for competitor catalog checks and product-level price and availability tracking. Coverage is limited to the approved store IDs below, and only fields exposed by each public Shopify product endpoint can be reported.

## Quick start

Copy this input into an Actor run. It uses the public Allbirds source. To include the full catalog, leave `product_handles` empty; to scan without the prefilled tag filter, set `include_tags` to `[]`.

```json
{
  "source_id": "demo_store_01",
  "product_handles": ["trail-shell-jacket"],
  "min_price": null,
  "max_price": null,
  "only_discounted": false,
  "max_days_since_published": null,
  "include_tags": [],
  "only_emit_changes": true,
  "use_proxy": false,
  "dedupStoreName": "my-allbirds-watch"
}
```

## Input parameters

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `source_id` | string | `demo_store_01` | Approved store ID. `demo_store_01` maps to the public Allbirds `/products.json` endpoint. |
| `product_handles` | string array | `[]` | Exact handles to include; empty includes all available catalog products. The UI prefill contains `trail-shell-jacket` for a focused first run. |
| `min_price` | number or null | `null` | Keep variants priced at or above this amount, in the store currency. |
| `max_price` | number or null | `null` | Keep variants priced at or below this amount. |
| `only_discounted` | boolean | `false` | Keep products whose lowest priced included variant has a valid compare-at price above its current price. |
| `max_days_since_published` | integer or null | `null` | Keep products published within this age; uses `created_at` if `published_at` is unavailable. Products with no usable date are excluded when this filter is set. |
| `include_tags` | string array | `[]` | Keep products matching any listed public product tag, case-insensitively. The UI prefill uses `clearance`; clear it to scan all tags. |
| `only_emit_changes` | boolean | `true` | Emit only new or changed product state by default; `false` emits each matching product on each run. |
| `use_proxy` | boolean | `false` | Request Apify Proxy. Direct public endpoint access is the default. |
| `dedupStoreName` | string | `""` | Optional named Key-Value Store for cross-run price/availability fingerprints. Reuse the same name for scheduled runs. If store access or writes fail, output falls back to products without persistent fingerprint suppression. |

Inputs are combined as filters: a variant must pass the price limits, and a product must pass any handle, tag, discount, and age filters that are set. At most 100 products per source are processed in one run, as configured for the approved source.

## Output and boundaries

Each dataset item represents one product. Product fields are `source_id`, `handle`, `title`, `price`, `currency`, `available`, `variants`, `change_type`, `discount_amount`, `discount_pct`, `days_since_published`, `in_stock_variants_count`, `total_variants_count`, `price_delta`, and `restock_alert`.

The product `price` is the lowest price among validated variants that pass the active price filters. `available` is true if any included variant is available. `variants` contains only validated variants, with `id`, `price`, `available`, `inventory_quantity`, `discount_amount`, and `discount_pct`. The endpoint may omit optional source values; the Actor does not infer product descriptions, images, ratings, competitor URLs, or stock levels that the public endpoint does not provide.

`price_delta` is current selected price minus the last usable snapshot: negative means a price decrease and positive means an increase. It is `null` without a prior usable price. `restock_alert` is true only when a previous snapshot says unavailable and the current product is available. `change_type` can be `new_arrival`, `restock`, `out_of_stock`, `price_drop`, `price_increase`, or `unchanged`; with default stateful cross-run filtering it can also be `new`, `price_changed`, or `stock_changed`. Unchanged products are skipped by default.

## Pay-per-event billing

The Actor attempts one `item-checked` event charge for each product it emits. Products suppressed by the default change filter or by an existing `dedupStoreName` fingerprint are not emitted and do not incur an event charge. If named-store permissions are limited or history writes fail, the Actor degrades to emitting products, which can be charged again on later runs. For daily incremental competitor monitoring with a populated named store, a typical run often emits only 2–10 new products or price/availability changes; the $5 monthly Apify free usage credit is generally enough for routine checks. Actual charges depend on the configured event price and the number of emitted products.

## Supported public Shopify stores

| Brand | `source_id` | Public endpoint |
| --- | --- | --- |
| Allbirds | `demo_store_01` | `www.allbirds.com/products.json` |
| Alo Yoga | `alo_yoga_store` | `www.aloyoga.com/products.json` |
| Fenty Beauty | `fenty_beauty` | `fentybeauty.com/products.json` |
| Frank Body | `frank_body` | `frankbody.com/products.json` |
| Parachute Home | `parachute_home` | `parachutehome.com/products.json` |
| Wildflower Cases | `wildflower_cases` | `wildflowercases.com/products.json` |
| Concepts | `concepts` | `cncpts.com/products.json` |

The Actor calls only the configured public endpoint for the selected ID, rejects non-public DNS addresses, and blocks redirects. It does not bypass login walls, CAPTCHA, or access controls. Availability of a store’s public endpoint can change independently of the Actor.

## Sample output

Representative redacted item using the repository’s parser fixture and previous snapshot values (the live catalog can change). The values demonstrate the exact output keys and calculated signals: price fell from $140 to $120, while availability stayed true, so no restock alert is raised.

```json
{
  "source_id": "demo_store_01",
  "handle": "trail-shell-jacket",
  "title": "Trail Shell Jacket",
  "price": 120.0,
  "currency": "USD",
  "available": true,
  "variants": [
    {"id": 1001, "price": 120.0, "available": true, "inventory_quantity": 12, "discount_amount": null, "discount_pct": null},
    {"id": 1002, "price": 125.0, "available": true, "inventory_quantity": 4, "discount_amount": null, "discount_pct": null}
  ],
  "change_type": "price_drop",
  "discount_amount": null,
  "discount_pct": null,
  "days_since_published": null,
  "in_stock_variants_count": 2,
  "total_variants_count": 2,
  "price_delta": -20.0,
  "restock_alert": false
}
```

## Integrations

Schedule an Apify run for each approved store, reuse its `dedupStoreName`, and route emitted Dataset items by `change_type`. Use `price_delta` for price movement alerts and `restock_alert` for restock notifications. A completed run with no items means no matching new or changed product passed the configured filters.

The Actor charges the `item-checked` pay-per-event event for emitted products. Configure its price in Apify Console and check the current Store listing for the applicable rate. To run locally, install the requirements and use `python -m pytest -q` followed by `python -m main` in an Apify-compatible environment.
