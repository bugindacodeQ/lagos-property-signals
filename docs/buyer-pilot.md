# Brokerage pilot: a product buyers can evaluate

## Offer to test

**Lagos Residential Sale Inventory Changes** — a daily, source-linked feed of partner-reported active listings, newly observed properties, asking-price changes, and last-observed times for a small group of Lagos areas.

The promise is operational: help agents find usable inventory and prepare evidence for client conversations faster. A valuation model or broad “all Lagos” coverage claim is not needed for the first sale.

## First target customer

Independent agencies and brokerages that repeatedly work residential sales in the same Lagos areas. Start with a narrow area and property type selected from conversations with prospective buyers and available partner inventory.

## Pilot package

- `current.csv`: latest record per source listing, first/last observed time, seven-day `is_stale` flag measured at publication, price, attributes, location, source record ID, and raw capture hash.
- `changes.csv`: observed asking-price and status changes, with previous and new values.
- `signals.csv`: observed listing age, price-change count, and comparable asking-price median when at least five peers are available.
- `manifest.json`: schema version, as-of time, file hashes, rights evidence reference, and quality counts.
- A weekly review with the brokerage of false duplicates, unavailable properties, missing fields, and useful opportunities.

The local `publish-listings` command now creates this package from an approved partner feed. No listing package can be produced until a source grant and real feed are present. A separate market benchmark package is available now with 41 overall localities, three current-method monthly figures, and 407 locality-by-segment rows from thirteen relevant captured pages. It is suitable for workflow feedback, not for claims about individual listing coverage.

## Buyer interview questions

1. Which Lagos areas and residential property types do your agents work every week?
2. How do you find new inventory and price reductions today? How long does it take?
3. How often do you discover that a listing is duplicate, stale, or unavailable?
4. Which fields must be present before an agent will contact a client about a property?
5. Would a daily change feed fit into your workflow? How would you want it delivered?
6. What measurable result would justify paying for it after a pilot?

## Pilot success measures

Record a baseline before delivery. During the pilot, measure: feed opens or imports, agent-verified usable listings, false or stale alerts, research time saved, and buyer decisions influenced. Ask for a paid continuation only if the brokerage sees a repeatable result. Do not infer willingness to pay from compliments alone.

## Go-to-market gates

1. A signed source agreement covers the supplied fields, storage, derived signals, customer redistribution, corrections, and expiry. Model-training rights are separate.
2. The partner feed contains stable IDs and enough property details to detect useful changes.
3. A repeatable collection and release schedule meets the agreed freshness target.
4. A brokerage validates the feed against its own inventory and records error rates.
5. Delivery terms, support, and pricing are agreed from observed value and operating cost.

The published [Nigeria Property Centre market statistics](https://nigeriapropertycentre.com/terms-of-use) can enrich area context under their stated licence. They do not provide listing-level rights or a unique paid product by themselves. Buyer discovery inquiries were sent to Vala Homes and TPI Homes on 31 December 2026; no buyer commitment has been received.
