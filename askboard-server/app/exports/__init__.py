"""PDF and CSV exports (plan 06 sections 3.12, 3.13, 4.7, 4.8, 5.3 and 6.5).

- `state`: the dashboard state an export shows (version, tab, filter values, cross-filters, time zone).
- `jobs`: export jobs: start, the 3-at-once limit, signed downloads bound to who asked, the 24-hour clean-up.
- `printing`: the print page's calls, authorised by the job's one-time render token.
- `pdf`: headless Chromium (Playwright) prints the print page; only the export worker's image has it.
- `csv_export`: "Chart data" and "Dataset rows" through the tiles' own query path.
- `words`: the filters as a sentence and the "Made ..." line on each PDF page.
"""
