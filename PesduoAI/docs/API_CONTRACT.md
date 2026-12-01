# API contract

`/openapi.json` is the current machine-readable schema. Production UI and API share a loopback origin. Pydantic rejects unknown mutation fields and out-of-range configuration. Request errors carry an error code, message, field details and correlation ID.

| API v1 route | Purpose |
| --- | --- |
| GET /health and /ready | Application version/local scope and SQLite readiness. |
| GET /dashboard | Counts, recent datasets, runs and latest completed-run statistics. |
| GET /image-families | Warehouse capabilities and planned family availability. |
| POST and GET /datasets | Start generation or list immutable versions with limit/offset. |
| GET /datasets/{id} | Stored configuration, scene metadata, visibility and questions. |
| GET /datasets/{id}/scenes/{index}/{asset} | RGB, instance mask or overlay. |
| GET /datasets/{id}/export | Integrity-checked archive with a relative-path manifest. |
| GET /jobs/{id} | Persisted job stage, observed counters, terminal outcome and target ID. |
| GET /models and POST /models/verify | Model configuration summary and live blue-square probe. |
| POST and GET /evaluations | Start a bounded idempotent evaluation or list recent runs. |
| GET /evaluations/{id} | Model provenance, raw responses, metrics, breakdown and blind spots. |
| GET /reports/{id} | JSON research report or CSV question ledger for a completed run. |
| GET /labs/capabilities and POST /labs/variants | Supported interventions and linked immutable variants. |
| GET /labs/paired | Common scored sample counts, exclusions and measured change. |

Generation and evaluation return HTTP 202 with a job record. The client polls until a terminal status. Dataset IDs identify frozen builds and variants use a new ID with a source link. A UUID request ID deduplicates identical evaluation submissions. Download filenames never interpolate user-entered names.

## Track 2 endpoints

- Dataset creation accepts warehouse_logistics, kitchen_household or board_games_patterns via family. Older requests default to warehouse.
- POST /api/v1/datasets/crate-move generates two images in one frozen dataset and records the scenario.
- GET /api/v1/models/providers returns supported providers, the operator allowance and HTTPS status. POST /api/v1/models/connect requires the exact model ID, key, request allowance and consent, and performs a real image probe. DELETE /api/v1/models/connections/{id} removes a browser-scoped connection.
- POST /api/v1/models/verify accepts a configured local model ID as an optional query parameter. Evaluation accepts an optional browser-scoped connection_id for an authorized remote provider model.
- GET /api/v1/evaluations/compare takes two completed run IDs. It validates the dataset, exact frozen question set, prompt protocol and scorer before returning aggregate and paired metrics, provider failures and actual wrong answers. Model-specific inference caps are recorded.
