# Detail Data Pagination Design

## Goal

Optimize `/api/detail-data` so detail queries no longer fetch every matching historical snapshot into backend memory or the browser. The endpoint should return one page of rows while still reporting aggregate statistics for the full filtered result set.

## Scope

- Add server-side pagination with a default page size of 100 rows.
- Allow unfiltered searches, returning the first page and full aggregate statistics.
- Move table sorting to the server so sorting applies to the full filtered result set, not only the current page.
- Keep the existing currency toggle and filter fields.
- Keep vanilla JavaScript and existing API response envelope conventions.

## Backend Design

`DetailFilterParams` will include:

- `page`: integer, default `1`, minimum `1`.
- `pageSize`: integer, default `100`, bounded to prevent large responses.
- `sortField`: string, default `日期`.
- `sortDirection`: `asc` or `desc`, default `desc`.

The endpoint will build one shared filtered WHERE clause from existing detail filters and permissions. It will execute:

1. A `COUNT` and aggregate query over all matching rows.
2. For local-currency mode, a grouped aggregate query by `币种` for `currency_stats`.
3. A paginated row query using a whitelist-backed `ORDER BY`, `LIMIT`, and `OFFSET`.

The response will keep `data` and `statistics`, and add pagination metadata such as `page`, `pageSize`, `totalRecords`, and `totalPages`.

## Frontend Design

The detail query page will keep state for current page, page size, total pages, sort field, and sort direction. Searches start from page 1. Header clicks update the sort state, reset to page 1, and call `/api/detail-data` again. Pagination buttons request the previous or next page.

The table will render only the returned page of rows. The count label should distinguish current page rows from total matches, so users understand that not every matching row is currently in the DOM.

## Error Handling

Invalid pagination inputs should be rejected by request validation. Sort fields and directions must pass a strict backend whitelist; unsupported values return a 400 response instead of silently changing the user's requested sort.

## Testing

Backend tests should verify:

- `/api/detail-data` uses `LIMIT` and `OFFSET`.
- Aggregate statistics are computed from SQL results rather than current page rows.
- Sorting uses allowed fields and direction.
- RMB and local-currency modes still choose the correct snapshot table.
- Invalid currency behavior remains unchanged.

Frontend tests or static assertions should verify:

- Detail requests send pagination and sort parameters.
- Sorting triggers a fresh server request instead of sorting only the current page.
- Pagination controls update the requested page.
