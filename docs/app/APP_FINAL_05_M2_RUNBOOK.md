# Prototype v0.1.0 — M2 synthetic checkpoint

**Partial. Both models UNVERIFIED.** Official inference DISABLED, G2/G3/G4 BLOCKED,
G5 NOT READY. No Test split, training or scientific performance claim for M2.

## Reproduce on Windows

From the repository root, use the existing Python 3.11.9 XGBoost environment.
Set M2_ROOT to the directory containing xgb-binary and xgb-multiclass.
See [inventory and observed digests](APP_FINAL_05_M2_PREFLIGHT.md) for exact versions.
The earlier preflight numbers there are historical.

```powershell
$env:M2_ROOT = "$HOME/Downloads/m2-handoff/run"
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -m pytest tests/api/check_m2_preflight.py tests/api/check_m2_adapter.py -q --tb=short
& $py -m pytest tests/api/check_m2_localhost.py -q -s --tb=short
& $py -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py -q --tb=short
& $py -m pytest tests -q --tb=short -rs
& $py -m pip check
git diff --check
```

The explicit check files require external inputs and are outside default discovery.
On implementation commit `daaab95993127eb5f2c36dadd44ca361d717f036`, M2 passed
83 checks, API/APP passed 426 and pip check passed. The subset excludes legacy
runtime fixture construction. The full suite ran on the same code before commit,
including that module, with 692 passed and 3 skipped (WIFI_ZENODO_ROOT absent
for DATA audit, preprocessing and splitter). Warnings concern OpenTelemetry logs
and Starlette TestClient. Suite counts overlap.

## Localhost evidence

[Process smoke](../../tests/api/check_m2_localhost.py) passed once per invocation.
Final pre-commit run used API port 2731 and Streamlit ports 2735 then 2744.
The test chooses new loopback ports, generates a temporary bearer token, launches
Uvicorn and Streamlit separately and restarts both with the same temporary SQLite
file. Check both health responses, missing-token 401, authenticated 503 on repeated
requests and zero events and replay runs before deleting the database. The test
terminates its own children. It proves neither graceful shutdown nor browser rendering.
The body is a rejection probe. No M2 upload succeeded.

## Evidence still required for a positive demo

- AI Owner must confirm both manifest hashes externally. The server pin registry
  is empty. Even a matching pin cannot enable serving until the approved loaded
  fingerprint verifier and binary decision/tie policy are integrated. Byte hashes
  cannot substitute for loaded fingerprints.
- Confirm the export dependency policy and authenticated Prepared provenance.
  Approve a distinct M2 manifest contract for Raw 9 and Prepared 71, including
  the 71-column exception only for M2. Existing replay still enforces legacy
  names and its 32-column ceiling. Keep legacy configuration for rollback.
- Verify exact labels and every probability against 257 pre-export rows per task
  at absolute tolerance 1e-7 and zero relative tolerance for 1/255/256/257.
  Current tests check transformations and comparator rejection using corrupted
  copies. No measured model output exists.
- After approval, start the verified API and Streamlit on isolated loopback ports,
  upload the authorized Raw and authenticated Prepared fixture separately, execute
  256 + 1 rows, and record replay IDs, source, model identity and ordered event IDs.
  Compare persisted counts with Overview, open matching History and policy-driven
  Alerts details, retry and restart against the same database. Check failure
  rollback and prefix preservation. Capture redacted screenshots and logs.
  These steps remain BLOCKED. No M2 success endpoint or upload command is approved.
