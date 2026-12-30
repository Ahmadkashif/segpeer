# Data source and terms

## CFTC financial data for futures commission merchants

- **Source:** https://www.cftc.gov/MarketReports/financialfcmdata/index.htm and its page of older reports.
- **Fetched:** 2026-12-31, one Excel file at a time with a pause, using `scripts/fetch_reports.py`.
- **Terms:** "Government information at the CFTC website is in the public domain. Public domain information may be freely distributed and copied, but it is requested that in any subsequent use the CFTC be given appropriate acknowledgement." (https://www.cftc.gov/WebPolicy/index.htm, read 2026-12-31.)
- **Automated access:** the site's robots.txt allows general clients. It bars a list of AI crawlers and asks that content is not used to train AI. This project trains no AI model on it.
- **Acknowledgement:** the figures come from the US Commodity Futures Trading Commission.
- **In the repo:** no spreadsheet. `examples/histories.json` holds five years of cushion ratios for four brokers, and one month of ratios without names. `study/results.json` holds summary results.

The MIT licence covers our code only.
