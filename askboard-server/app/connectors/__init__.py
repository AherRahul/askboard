"""App connectors (plan 13 part C): Google Sheets, Google Forms, Excel in OneDrive or SharePoint, TallyPrime and
tally.so forms. Each one copies its source into Parquet files under the connection, queried with DuckDB like an
uploaded file, and keeps the copy up to date with syncs (sync.py). Vendor calls go through httpx only."""
