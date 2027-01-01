Recorded vendor replies for tests/test_connectors.py (plan 13 part C). No test reaches the internet: respx answers
every call with these files.

They were written from the vendors' public API references, not captured from live accounts, so check their shapes
against the current documentation before relying on them (plan 13 section 9):

- google_token.json            Google OAuth 2.0 token endpoint (JWT bearer grant and refresh)
- sheets_spreadsheet.json      Sheets API v4 spreadsheets.get with fields=sheets.properties(title,sheetType)
- sheets_values.json           Sheets API v4 spreadsheets.values.batchGet, UNFORMATTED_VALUE, dates as strings
- forms_form.json              Forms API v1 forms.get
- forms_responses_1.json       Forms API v1 forms.responses.list, first page (nextPageToken)
- forms_responses_2.json       Forms API v1 forms.responses.list, last page
- microsoft_token.json         Microsoft Entra token endpoint, client credentials grant
- graph_drive_item.json        Microsoft Graph GET /shares/{share id}/driveItem
- tally_so_form.json           tally.so GET /forms/{id}
- tally_so_submissions_1.json  tally.so GET /forms/{id}/submissions?page=1 (hasMore)
- tally_so_submissions_2.json  tally.so GET /forms/{id}/submissions?page=2
- tallyprime_*.xml             TallyPrime XML "Export Collection" replies (companies, ledgers, groups, stock items,
                               vouchers with ledger and inventory entries)
