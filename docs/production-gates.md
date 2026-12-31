# Production gates

This repository can process a permitted source and package market data today. It is not yet a sellable Lagos listing product. The following gates require actual external evidence or infrastructure.

| Gate | Evidence needed | Current state |
| --- | --- | --- |
| Listing supply | At least one recurring residential sale feed with source record IDs and a signed B2B redistribution grant | Recurring HTTPS CSV polling is implemented and rights gated; an authorized feed and grant are missing |
| Training use | Explicit permission for customer model training, recorded separately from redistribution | Missing |
| Buyer value | Brokerage pilot with measured time saved, change accuracy, and willingness to pay | Missing |
| Coverage | Independent inventory and measured coverage by Lagos area and property type | Missing |
| Reliability | Always-on scheduled runs, failure alerting, source drift checks, and a restore drill | Market-data scheduling works locally. A listing run script and freshness/recurrence gate exist, but no listing schedule can run without a licensed feed. Alerting and restore drill still need verification. |
| Delivery | Public market site, plus protected listing delivery with customer auth and usage logs | Public market site is live on GitHub Pages with a verified release. Listing API remains local; protected hosting, usage metering, and S3 path are unverified. |
| Valuation | Verified transaction outcomes with time-based validation | Missing |

Do not label asking-price comparisons as sale valuations. Do not ship listing exports when the grant is absent or expired. Keep contact and people data in a separate permissioned product with its own purpose and retention policy.
