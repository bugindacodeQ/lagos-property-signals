# Production gates

This repository can process a permitted source and package market data today. It is not yet a sellable Lagos listing product. The following gates require actual external evidence or infrastructure.

| Gate | Evidence needed | Current state |
| --- | --- | --- |
| Listing supply | At least one recurring residential sale feed with source record IDs and a signed B2B redistribution grant | Missing |
| Training use | Explicit permission for customer model training, recorded separately from redistribution | Missing |
| Buyer value | Brokerage pilot with measured time saved, change accuracy, and willingness to pay | Missing |
| Coverage | Independent inventory and measured coverage by Lagos area and property type | Missing |
| Reliability | Always-on scheduled runs, failure alerting, source drift checks, and a restore drill | Local Windows task registered for 08:00 Africa/Lagos, plus freshness/row-count health check; no remote worker, alert destination, or restore drill |
| Delivery | S3 bucket, serving database, TLS gateway, customer auth and usage logs | Local CSV, Parquet, and entitled API with listing change polling only; S3 upload path exists but is unverified |
| Valuation | Verified transaction outcomes with time-based validation | Missing |

Do not label asking-price comparisons as sale valuations. Do not ship listing exports when the grant is absent or expired. Keep contact and people data in a separate permissioned product with its own purpose and retention policy.
