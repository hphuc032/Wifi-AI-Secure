# APP-11.3.1 · Experimental inference to Overview acceptance

The [E2E test](../../tests/app/test_inference_dashboard_e2e.py) posts a
synthetic feature batch with a test-only bearer credential to the existing
experimental endpoint. The production application code constructs the
FeatureBatch, uses PredictorAdapter to validate input and prediction output,
applies AlertPolicy, and writes through EventService to temporary SQLite.
The fake predictor at the model boundary is deterministic. A fixed UTC
clock makes the stored timestamp and expected daily bucket repeatable.

The fixture has one non-alert, one classification alert with independent
confidence and anomaly values, and one anomaly-only alert. The test
expects HTTP 201, three distinct event IDs, matching SQLite-backed
GET /events records, and a matching summary with two alerts, one non-alert,
both label counts, the synthetic source count, and one UTC day bucket.

Streamlit AppTest runs the actual persisted Overview. Its HTTP calls alone
are redirected to the same FastAPI TestClient, so the UI consumes real
responses from the same SQLite database without starting a network server.
The test checks the four KPI cards, persisted IDs and timestamps, the
declared experimental marker, distinct scores and severities, and the
notice explaining the scope of event counts. A mock-loader spy fails
if invoked.

A typed repository failure on the summary read exercises the actual API
503 handler and UI error state. The UI retains the independently available
persisted history, suppresses the internal diagnostic, and neither invokes
the mock loader nor reruns prediction. Existing
[experimental API tests](../../tests/api/test_experimental_inference.py)
cover missing or invalid bearer credentials, predictor and alert failures
before writes, body limits and interrupted database writes. This test adds
the cross-layer success path and a failed summary read without repeating
those cases.

Run from the repository root with Python 3.11.9:

```powershell
python -m pytest tests/app/test_inference_dashboard_e2e.py -v
python -m pytest tests/api tests/app -q
python -m pytest tests -q
python -m pip check
python -m compileall -q src tests
git diff --check
```

This is experimental application wiring evidence once the test executes
successfully. It does not establish real model calibration, official
inference readiness, DATA preprocessing provenance or deployed network
security. The fixture claims no real-world attack counts or model metrics.
