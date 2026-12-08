# Approved Shopify Catalog, Price & Restock Delta Monitor

Monitor an explicitly approved public Shopify catalog and return validated product data with changes from the previous run. The Actor is designed for Apify Store Pay-Per-Event billing and MCP discovery and use.

## Highlights

- Checks only the source IDs and domains declared in `sources_config.json`; callers cannot provide arbitrary URLs.
- Compares each run with a per-source Key-Value Store snapshot and labels products `new_arrival`, `price_drop`, `price_increase`, `restock`, `out_of_stock`, or `unchanged`.
- Validates titles, prices and currency before publishing records or charging events.
- Rejects non-public DNS results and blocks HTTP redirects. Optional Apify Proxy use is explicit.
- Publishes structured JSON records suitable for downstream MCP AI Agent workflows.

## Input

```json
{
  "source_id": "demo_store_01",
  "product_handles": ["trail-shell-jacket"],
  "use_proxy": false
}
```

`source_id` must be present in the repository allowlist. `product_handles` is optional; an empty array checks the approved catalog. `use_proxy` defaults to `false`.

## Supported Shopify Brands & Store IDs

The allowlist contains the default Allbirds demo source and additional popular stores whose public Shopify product endpoints returned valid product data during verification.

| Brand | Category | `source_id` |
| --- | --- | --- |
| Allbirds | Apparel & footwear (default demo) | `demo_store_01` |
| Alo Yoga | Apparel & activewear | `alo_yoga_store` |
| Fenty Beauty | Beauty & personal care | `fenty_beauty` |
| Frank Body | Beauty & personal care | `frank_body` |
| Parachute Home | Home & bedding | `parachute_home` |
| Wildflower Cases | Phone accessories | `wildflower_cases` |
| Concepts | Sneakers & streetwear | `concepts` |

## Output

One dataset item is emitted for each validated product:

```json
{
  "source_id": "demo_store_01",
  "handle": "trail-shell-jacket",
  "title": "Trail Shell Jacket",
  "price": 120.0,
  "currency": "USD",
  "available": true,
  "variants": [
    {"id": 1001, "price": 120.0, "available": true, "inventory_quantity": 12}
  ],
  "change_type": "price_drop"
}
```

## Transparent event pricing

The Actor charges one `item-checked` event for each product record that passes validation and is emitted during a normal run. Invalid records are skipped and are not charged. Internal canary runs do not incur item events. Check the Apify Store listing for the current event price and platform charges before running at scale.

## Apify and MCP

Deploy the Actor from this repository and publish it in Apify Store to make it available to Apify integrations and MCP clients. The input schema exposes only the approved source selector, product handles and proxy toggle. Keep operational credentials in Apify secrets or CI secrets, never in Actor input or source control.

## Compliance and safe use

This Actor supports only allowlisted public catalogs. It does not bypass CAPTCHAs, authentication, login walls or access controls, and it does not collect personal user data. Network requests use the configured HTTPS host, reject non-global DNS addresses and do not follow redirects. Use it only where you are authorized and comply with the target site's terms and applicable law.
