# OpenAPI Review Checklist

Review target: current FastAPI/OpenAPI implementation after the API contract refactor.

Overall assessment:
- Core OpenAPI structure is implemented correctly.
- Main frontend routes now use explicit schemas and generate a valid OpenAPI spec.
- Remaining gaps are mostly about consistency and documentation quality, not architecture.

Validation done:
- `python -m compileall app worker`
- `app.openapi()` generation succeeds
- key schema refs exist for `/jobs/{job_id}`, `/lolz/parse`, `/g2g/cookies/load`

## 1. Standardize all request/response schemas

- [x] Every route uses explicit Pydantic response models.
- [x] Main write routes use explicit Pydantic request models.
- [ ] Ad-hoc payloads are fully removed.
  - Partial: `GET /jobs/{job_id}` is much better, but `result` is still a union without discriminator and `cookies` is still `list[dict[str, Any]]` in `app/schemas/g2g.py`.
- [x] `response_model` is present on all frontend-facing routes in `app/api/*.py`.
- [ ] All schemas are fully documented for frontend use.
  - Partial: many models still lack field descriptions/examples in `app/schemas/config.py`, `app/schemas/listings.py`, `app/schemas/jobs.py`.

## 2. Standardize async job API format

- [x] One enqueue response model exists: `JobEnqueuedResponse` in `app/schemas/jobs.py`.
- [x] Parse/post/cleanup now return the same enqueue format in `app/api/lolz.py` and `app/api/g2g.py`.
- [x] One polling response model exists: `JobStatusResponse` in `app/schemas/jobs.py`.
- [x] `GET /jobs/{job_id}` no longer exposes a free-form raw dict contract in `app/api/jobs.py`.
- [ ] Job result typing is fully clear in OpenAPI.
  - Partial: FastAPI generates `anyOf` for `result`, but there is no discriminator tied to `job_type`, so frontend typing is improved but not perfect.

## 3. Standardize error format

- [ ] One error format is fully standardized across the API.
  - Partial: business errors use `ErrorResponse(detail: str)` in `app/schemas/common.py`, but validation errors still use FastAPI's default `422` format.
- [ ] Validation and business errors are consistent across endpoints.
  - Partial: `400/404/500` are documented on important routes, but `422` is still a different shape.
- [ ] Error behavior is fully predictable for frontend consumers.
  - Partial: `GET /jobs/{job_id}` returns `200` with `status="not_found"` instead of an HTTP `404`, which is valid but should be treated as a contract rule.

## 4. Fix naming at the API boundary only

- [x] Public API naming now consistently uses `profile_id` for G2G profile input/output.
- [x] Old internal names stay internal (`g2g_id`, `seller_id`) and are mapped before response serialization.
- [x] Mixed public naming was removed from request/response schemas.
- [ ] Public descriptions are fully cleaned up.
  - Partial: some descriptions still mention "seller/account key" wording, which is not wrong, but less clean than the schema name.

## 5. Make route docs accurate

- [x] Route summaries were added for all main frontend endpoints in `app/api/*.py`.
- [x] API report was updated to match the new enqueue/job response contract in `API_REPORT.md`.
- [x] Required vs optional fields are correctly reflected by Pydantic/OpenAPI.
- [ ] Field descriptions/examples are complete.
  - Partial: only some fields have descriptions/examples; many response fields are still bare schema fields.
- [ ] Query parameter documentation is complete.
  - Partial: `limit` is described, but listing query params like `page`, `page_size`, `parse_run_id`, and `status` have no descriptions.

## 6. Keep routers predictable for frontend work

- [x] Each route now has one clear output model.
- [x] Listings routes serialize through schema models instead of returning raw ORM objects directly in `app/api/listings.py`.
- [x] Enqueue endpoints return structurally consistent success responses.
- [ ] Failure cases are fully documented and uniform.
  - Partial: main business errors are documented, but validation errors are still default FastAPI `422` responses.

## 7. Clean up config API contract

- [x] `GET /config` response schema is standardized.
- [x] `PATCH /config` request and response schemas are standardized.
- [x] OpenAPI now reflects only the public config fields actually supported by the route.
- [x] The major config/docs mismatch was removed from `API_REPORT.md`.

## 8. Clean up listings API contract

- [x] `GET /listings` response schema is standardized.
- [x] `PATCH /listings/{listing_id}` request and response schemas are standardized.
- [x] Listing schema matches the actual returned shape.
- [ ] Filter and pagination docs are complete.
  - Partial: constraints are correct in OpenAPI, but descriptions are still thin.

## 9. Clean up LOLZ and G2G API contracts

- [x] `POST /lolz/parse` uses standardized request/response docs.
- [x] `GET /lolz/parse-runs` uses a typed response model.
- [x] `POST /g2g/post` uses standardized request/response docs.
- [x] `POST /g2g/cleanup` uses standardized request/response docs.
- [x] `POST /g2g/cookies/load` now exposes `profile_id` instead of `g2g_id`.
- [x] `GET /g2g/configured-profiles` uses a typed response model.

## 10. Verify OpenAPI correctness

- [x] OpenAPI JSON generation works from `app.openapi()`.
- [x] Reusable schemas are referenced for core contract pieces.
- [x] Nullable optional fields are represented correctly for key job fields (`job_type`, `result`, `error`, `finished_at`).
- [ ] `/docs` visual review is fully confirmed.
  - Not fully verified here in-browser; only spec generation was checked.
- [ ] Examples are complete and realistic across the spec.
  - Partial: examples exist in a few places, but coverage is still limited.

## Main result

- [x] OpenAPI is now usable as the main backend contract source for frontend integration.
- [x] The big contract cleanup is done: explicit schemas, shared job envelope, better naming, cleaner route metadata.
- [ ] OpenAPI polish is fully complete.
  - Remaining work is small and focused:
    - unify `422` validation error format if you want one frontend error contract
    - add more field descriptions/examples
    - add clearer docs for query params
    - optionally make job `result` use a more explicit discriminator model

## Recommended next fixes

- [ ] Decide whether to keep FastAPI default `422` responses or wrap them into the same error contract.
- [ ] Add descriptions/examples to `app/schemas/jobs.py`.
- [ ] Add descriptions/examples to `app/schemas/config.py` and `app/schemas/listings.py`.
- [ ] Add descriptions to listing query params in `app/api/listings.py`.
- [ ] If needed for frontend type generation, make job `result` more explicit than plain `anyOf`.
