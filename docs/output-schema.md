# Output schema

The run's default dataset contains one row per emitted product with nested variants. The output link `results` resolves to the default dataset's `/items` endpoint. The Console's **Commercial Product Overview** shows `title`, `price`, `price_delta`, `restock_alert`, `available` and `change_type`. Choose **All fields** or retrieve the dataset via API for the complete row. [Dataset schema](../.actor/dataset_schema.json) · [Actor output schema](../.actor/output_schema.json)

| Field | Type | Meaning |
| --- | --- | --- |
| `source_id` | String | Configured source identifier. |
| `handle` | String | Shopify product handle. |
| `title` | String | Product title with surrounding whitespace removed. |
| `price` | Number | Lowest price across validated, price-filtered variants. Ties use the first such variant in feed order. |
| `currency` | String | Three-letter code from the source configuration. |
| `available` | Boolean | At least one included variant is marked available. |
| `variants` | Array | Validated variants remaining after price filters. |
| `change_type` | String | Label assigned by the emission path, as described below. |
| `discount_amount` | Number or null | Compare-at price minus price for the variant supplying the product's price, rounded to two decimals. Null without a valid discount. |
| `discount_pct` | Number or null | Discount as a percentage of that variant's compare-at price, rounded to one decimal. Null without a valid discount. |
| `days_since_published` | Integer or null | UTC calendar date difference from publication, falling back to creation. Null if neither can be parsed. Future dates produce negative values. |
| `in_stock_variants_count` | Integer | Included variants marked available. |
| `total_variants_count` | Integer | Total included variants. |
| `price_delta` | Number or null | Selected price minus the last usable snapshot price, rounded to two decimals. Negative is a drop, positive is an increase, zero is a rounded zero change, and null means no usable prior price. |
| `restock_alert` | Boolean | The snapshot had `available: false` and the current product has `available: true`. |

| Variant field | Type | Meaning |
| --- | --- | --- |
| `id` | Any JSON value | Shopify variant ID as received, or null when absent. |
| `price` | Number | Parsed variant price in the configured currency. |
| `available` | Boolean | Source boolean when supplied. Otherwise, true when the accepted inventory value is positive. |
| `inventory_quantity` | Integer | Truncated numeric, nonnegative inventory. Missing, invalid or negative values become zero. |
| `discount_amount` | Number or null | Variant compare-at price minus price, rounded to two decimals when the compare-at price is valid and higher. |
| `discount_pct` | Number or null | Variant discount percentage relative to compare-at price, rounded to one decimal. |

## Change labels

Default history mode assigns `new` for missing history, then `price_changed` when the selected price changes, then `stock_changed` when availability, variant prices or other hashed row content changes. An identical tracked row is `unchanged`.

Named fingerprint mode keeps the snapshot labels. The order is `new_arrival` when there is no prior snapshot row, `restock` on an unavailable-to-available transition, `out_of_stock` on the reverse transition, `price_drop` or `price_increase` for a known prior price, then `unchanged`. A new label means new to the available monitoring history. Use `days_since_published` separately when identifying recent listings.
