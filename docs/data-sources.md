# Data sources

Each run requests the selected storefront's public Shopify `/products.json` endpoint over HTTPS. One configured storefront is checked per run. Catalog visibility and regional coverage follow the configured host's response. All seven source configurations use USD with no currency conversion, and each caps results at 100 qualifying products per run.

| Brand | `source_id` | Configured host |
| --- | --- | --- |
| Allbirds | `demo_store_01` | `www.allbirds.com` |
| Alo Yoga | `alo_yoga_store` | `www.aloyoga.com` |
| Fenty Beauty | `fenty_beauty` | `fentybeauty.com` |
| Frank Body | `frank_body` | `frankbody.com` |
| Parachute Home | `parachute_home` | `parachutehome.com` |
| Wildflower Cases | `wildflower_cases` | `wildflowercases.com` |
| Concepts | `concepts` | `cncpts.com` |

The request uses the endpoint's default response window. The Actor checks the public feed when a run starts. A merchant controls when it updates the feed and which products appear. Availability can vary by network and over time. Refer to the [source configuration](../sources_config.json) and [coverage notes](limitations.md).
