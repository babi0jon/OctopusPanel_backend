# OctopusPanel Backend API Report

## Overview

- `listings` is the persistent current-state table for parsed/posting data
- parse runs are supported through `parse_run_listings`, which links runs to stable listing ids without duplicating listing rows
- parse sources are stored in a separate persistent DB (`data/parse_sources.db`)
- parse jobs use only enabled source rows from that separate DB
- file upload is supported through source import endpoint

## Endpoints

- `GET /health`
- `GET /config`
- `PATCH /config`
- `GET /parse-sources`
- `POST /parse-sources`
- `PATCH /parse-sources`
- `DELETE /parse-sources`
- `POST /parse-sources/import`
- `POST /lolz/parse`
- `GET /lolz/parse-runs`
- `POST /g2g/cleanup`
- `POST /g2g/post/validate`
- `POST /g2g/post`
- `POST /g2g/cookies/load`
- `GET /g2g/configured-profiles`
- `GET /jobs/{job_id}`
- `GET /listings`
- `PATCH /listings/bulk`
- `PATCH /listings/{listing_id}`
- `PATCH /parse-runs/{parse_run_id}/assignments`
- `GET /parse-runs/{parse_run_id}/listings`

## Parse Sources

Storage model:

- `platform`
- `notes`
- `link`
- `markup`
- `enabled`

Rules:

- `platform` is auto-detected from `link`
- duplicate `link` is rejected
- delete removes the row from DB
- parsing uses only rows where `enabled=true`

### `GET /parse-sources`

Optional filters:

- `platform`
- `enabled`

### `POST /parse-sources`

Create one row.

```json
{
  "notes": "steam source",
  "link": "https://lzt.market/steam/?pmin=18&pmax=30",
  "markup": 40,
  "enabled": true
}
```

### `PATCH /parse-sources`

Update one row by `current_link`.

```json
{
  "current_link": "https://lzt.market/steam/?pmin=18&pmax=30",
  "markup": 45,
  "enabled": true
}
```

### `DELETE /parse-sources`

Delete one row by `link`.

```json
{
  "link": "https://lzt.market/steam/?pmin=18&pmax=30"
}
```

### `POST /parse-sources/import`

Upload UTF-8 text content (for example from a `.txt` file) as `text/plain` body with lines:

`url;markup`

Example:

```text
https://lzt.market/steam/?pmin=28&pmax=4;90
https://lzt.market/steam/cs2-prime/?pmin=10;100
```

Import behavior:

- imported rows are inserted with `enabled=true`
- duplicate links are rejected

## LOLZ

### `POST /lolz/parse`

Enqueues parse job using enabled rows from parse source DB.

Request body:

- `max_accounts_per_link` (`integer`, required, `>= 1`)

Failure case:

- `400` when no enabled parse sources exist

### `GET /lolz/parse-runs`

Returns parse run history.

## Listings

### `GET /listings`

Returns persistent listings.

Query params:

- `page`
- `page_size`
- `parse_run_id` (filters to listings that were included in that parse run)
- `status` (`parsed`, `posted`, `failed`)

### `PATCH /listings/{listing_id}`

Manual partial update of one listing row.

Listing payloads use:

- `assigned_account`
- `marketplace_price`
- `marketplace_category`
- `status`

There is no top-level `marketplace` field on listing responses.

## Posting

### `POST /g2g/post/validate`

- validates a parse run before posting
- returns `ready_to_post`, `message`, `summary`, and per-listing `items`

### `POST /g2g/post`

- posts rows for `g2g`
- uses rows with status `parsed` or `failed`
- skips `posted`

## Cleanup

### `POST /g2g/cleanup`

- removes dead offers on G2G
- deletes matching DB listings by `source_item_id`
- job result returns only the compact cleanup summary counters

## Jobs

### `GET /jobs/{job_id}`

Status values:

- `queued`
- `in_progress`
- `complete`
- `failed`
- `not_found`
