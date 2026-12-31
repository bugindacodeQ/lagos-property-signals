# Lagos source register

## Nigeria Property Centre market data

- **URL:** https://nigeriapropertycentre.com/market-trends/average-prices
- **Content:** published property-market statistics and reports, including Lagos asking-price trends.
- **Reuse:** the site's terms license its defined *Market Data* under CC BY 4.0. Preserve attribution and the exact report URL in derived outputs.
- **Boundary:** the same terms restrict use of the listing service. The market-data license does not grant a listing-level feed or redistribution rights for listing details.
- **Status:** a real PDF report and Lagos market page have been captured. The market page has been parsed into locality-level statistics. This is not a listing-level feed.

## Lagos State eGIS

- **URL:** https://landonline.lagosstate.gov.ng/
- **Content:** land administration, document, and property-search services.
- **Status:** investigate the available access method and rights before using it as a bulk transaction source. A public bulk API has not been established.

## Listing-level source needed

The local CSV and recurring HTTPS CSV adapters and rights gate are implemented; no actual partner agreement, credentials, or feed is present. A listing source becomes cleared only when its controlling party grants the relevant use and the evidence is reviewed. See [partner feed intake](partner-feed.md).

Current source review (31 December 2026):

| Candidate | Real listing supply | Published rights for our B2B resale and model-training use | Decision |
| --- | --- | --- | --- |
| [Nigeria Property Centre](https://nigeriapropertycentre.com/terms-of-use) | Yes | Its CC BY 4.0 grant applies to defined Market Data; listing-service copying needs consent | Market statistics only |
| [Smart Estate MLS](https://mls.smartestateio.com/terms) | Yes | IDX display licence forbids scraping, caching, and redistribution outside its context | Seek a separate data licence |
| [PropertyPro Nigeria](https://propertypro.ng/) | Yes | No B2B listing redistribution grant established | Seek a direct licence |

Paying for a scraping API or obtaining a dataset from a third party does not itself establish that the platform or listing owners granted downstream resale rights. No candidate above has been loaded as a listing source.

Potential commercial conversations: [Smart Estate MLS](https://mls.smartestateio.com/terms) has structured listings and an IDX product, but its published IDX terms limit caching and redistribution outside the authorized display context; a separate agreement would be needed. [Rayprop](https://rayintegratedtechnologylimited.propertyagentsng.com/?p=about) advertises an API for verified short-lets, which does not match this release's residential sale segment. These are leads to assess, not cleared sources.
