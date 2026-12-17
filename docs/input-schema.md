# Input schema

The [Apify input schema](../.actor/input_schema.json) describes the public form. The table gives effective defaults when a value is omitted. In the Console, the Allbirds ID is prefilled and handle and tag lists start empty.

| Field | Type | Effective default | Behavior |
| --- | --- | --- | --- |
| `source_id` | String | `demo_store_01` | Required by the Apify schema. The Python entry point also falls back to this Allbirds ID. See [approved IDs](data-sources.md). |
| `product_handles` | Array of strings | `[]` | Exact, case-sensitive Shopify handles. An empty list accepts any handle in the feed response. |
| `min_price` | Number or null | `null` | Inclusive lower bound on variant price in the configured currency. Use a finite nonnegative number. |
| `max_price` | Number or null | `null` | Inclusive upper bound on variant price. Use a finite nonnegative number. |
| `only_discounted` | Boolean | `false` | Keep a product if the variant that supplies its displayed price has a positive rounded discount percentage. |
| `max_days_since_published` | Integer or null | `null` | Inclusive upper bound on UTC calendar age. Falls back to creation date. A set limit excludes missing dates. A value of `0` accepts dates today or later. Negative values select only sufficiently future dates. |
| `include_tags` | Array of strings | `[]` | Match any specified product tag, ignoring case and surrounding whitespace. An empty list accepts all tags. |
| `only_emit_changes` | Boolean | `true` | Suppress unchanged rows in default history mode. With `false`, that mode emits every qualifying product. An accessible named fingerprint store takes precedence. |
| `use_proxy` | Boolean | `false` | Request Apify Proxy for the feed call. The run fails if proxy configuration is requested and unavailable. |
| `dedupStoreName` | String | `""` | Optional named Key-Value Store. The Actor trims the name and uses the default history path if it is blank or inaccessible. |

The three numeric inputs can be left blank in the form. Price bounds filter variants first. Handle, tag, discount and age filters all apply to the resulting product. Products with no qualifying variants are skipped. Bounds may be supplied independently.

The entry point accepts the legacy key `deduplicate_across_runs` as a fallback if `only_emit_changes` is absent from the received input. See [change detection and limitations](limitations.md).
