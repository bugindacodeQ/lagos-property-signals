# Listing feed partnership request

Use this with an agency, developer, MLS, or data owner that controls Lagos residential sale listings. Adjust the business terms before sending. No message has been sent from this project.

## Draft

Subject: Lagos residential sale listing data partnership

Hello,

We are building a data feed for Lagos brokerages that helps agents track current residential sale inventory, asking-price changes, and comparable listings. We would like to discuss receiving your listing updates through a CSV feed or API.

We would need written permission to store historical records, normalize and deduplicate listing facts, publish agreed fields and derived signals to our B2B customers, and retain source attribution. We would discuss model-training use separately. We can exclude photos, descriptions, and personal contact information unless those fields are explicitly part of the agreement.

Could we review a sample feed, update schedule, stable listing IDs, coverage areas, correction and withdrawal process, and commercial terms? We can provide source-level provenance and a usage report.

Regards,

## Agreement points to settle

- Which fields and media may be stored, transformed, and redistributed?
- May historical observations and derived change events be retained after a listing is removed?
- Is model training allowed? If so, for whose models and for how long?
- Are downstream customers allowed to download records, or only view them through an API?
- What attribution, deletion, correction, security, audit, and expiry terms apply?
- How often will the partner send updates, and what is the stable record ID?

Record the final reviewed agreement through `property-signals record-rights`. The code checks for an evidence file and tracks its hash; it cannot interpret the legal scope of the signed document.
