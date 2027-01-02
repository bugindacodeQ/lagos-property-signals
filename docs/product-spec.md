# Product specification — Release 1

**Status:** first product scope agreed; customer validation pending

**Market:** Lagos, Nigeria
**Product type:** B2B property intelligence feed for analytics and model training

## Customer decision

The first customer should be able to answer: **Which Lagos residential sale listings appeared or changed recently, how are similar properties priced, and what evidence can I use in a client conversation?**

The first customer is an **agent or brokerage**. The useful workflow is a daily inventory and pricing brief: identify new listings, price reductions, stale listings, and comparable asking prices in the areas they serve. Other customers may follow later, but Release 1 should serve agents well.

## First-release scope

| Decision | Working choice | Why |
| --- | --- | --- |
| Geography | Lagos State, with source coverage reported by area | Avoid claiming complete Lagos coverage before measuring a source |
| Property segment | Residential sale listings | Provides a coherent comparable-property group for agent pricing work |
| Refresh | Daily source collection target | A practical starting point for listing changes; adjust after source limits and customer interviews |
| History | Append-only observations and derived current state | Customers can reconstruct what was known at a given time |
| Delivery | Versioned Parquet export on S3, then a query API and change alerts | Supports brokerage analytics and daily inventory workflows; streaming can follow demonstrated demand |
| Map | Internal/customer dashboard after the first clean release | Makes coverage and changes inspectable |
| Contacts | Separate, optional agent/agency dataset only where rights and privacy basis support it | Property facts and personal data have different handling requirements |

## Datasets

1. **Listing observations:** source ID and URL, capture time, listing status, asking price and currency, property attributes, location text, coordinates if available, and quality flags.
2. **Current listings:** latest valid observation per listing, first/last seen, and source freshness.
3. **Listing changes:** price, status, and attribute changes with before/after values and observation times.
4. **Area summaries:** counts and asking-price statistics by area, property type, and period, with sample sizes.
5. **Training export:** versioned point-in-time features with an `as_of` timestamp and source lineage. Sale-price labels are included only if verified transaction data is obtained.
6. **Agent brief or change feed:** new listings, price reductions, status changes, and stale records filtered by area and property type.

The explainable opportunity score is an asking-price screen. It is emitted only for active listings observed within seven days and with at least five fresh active peers in the same locality, property type, and bedroom group. It combines asking-price gap, observed price changes, and observed duration; it is not a sale-price valuation. An absent row in a partner snapshot is not automatically treated as sold or withdrawn; older records are flagged `is_stale` instead.

## Explicit exclusions from Release 1

- Claiming a verified sold price from an asking price or a listing disappearance.
- Advertising a sale-price valuation model without reliable transaction outcomes.
- Treating an area centroid as a rooftop geocode.
- Publishing owner or agent personal contact fields inside general property exports.
- Promising full Lagos coverage before measuring source coverage.

## Acceptance checks

- A brokerage can retrieve a daily change feed and a versioned dataset with schema, `as_of` time, source attribution, and data-quality report.
- Every listing observation can be traced to a raw capture and source URL or feed record.
- A repeat collection run is restartable and preserves changed observations without duplicating unchanged raw objects.
- The release report shows record count, source/area coverage, freshness, missingness for core fields, parse failures, and duplicate estimates.
- Asking-price fields and any verified transaction-price fields have distinct names and definitions.
- The map and exports identify low-confidence location and comparison signals.

## Questions to validate with a prospective customer

1. How do agents currently discover new listings and price cuts, and how much time does that take?
2. Which Lagos areas and residential property types must be covered for their daily work?
3. Do they need current records, change events, historical snapshots, bulk exports, an API, or true real-time streaming?
4. Which fields are must-have, and which can be missing or estimated?
5. How will they measure value: saved research time, lead discovery, model performance, or another outcome?

## Gate to start source engineering

The first customer group and segment are selected. Next, choose a source whose access and reuse terms support the intended B2B output. Refine coverage and refresh targets after measuring a real source and interviewing a few agents.
