# APP-FINAL-05 — M2 offline preflight

**Historical checkpoint.** The trust and activation status below describes the
initial offline inspection. [Current synthetic acceptance and demo](APP_FINAL_05_M2_RUNBOOK.md)
supersede those decisions for the two pinned localhost profiles only.

Working tree based on `7bc56ea8d6beeefd89e251f96053b8ca6f0bcfe8`, Windows Python 3.11.9,
NumPy 2.4.6, scikit-learn 1.7.2, XGBoost 3.1.3. **Activation BLOCKED**.
The [offline checker](../../src/api/m2_preflight.py) has no route, model loader or database access.

## Observed SHA-256 of exact bytes

| File | Binary | Multiclass |
|---|---|---|
| manifest.json | 28d4898f34928d67dc6cad2547fd6d3d3d6dbcef3b487879963a392fbb857b50 | 2d34bef0193001c301b2fa3b5daa5eae21dad57cad0584f816b61472998d6bcd |
| model.ubj | ab796261f6f5c6fa1a1e826130b3b13702dd1744ae9db06e2cbaeeeac1d2985e | 8a4704d272fe4e2df719ea9ff5794274e74aa117af45666cdb08c5ca33f5d62a |
| reference.json | d4379a42806832d6a6c5025abd47262c6178ae4c65748a5fe377a6ce7e986187 | bdc5ff5d5ee5a2667bb13a22990323c19906346f45010069019791e70348ae23 |

Both state files hash to `98879d9c08423b50e2faf881ee4c057a7415820ff6f02b61278e0dc89d5db346`.
All five SHA256SUMS entries per task matched. Only model, state and reference are
bound by the manifest. The adjacent checklist supplies regression expectations.
Independent operator pins remain outstanding. No runtime may trust these test constants.

## Reproduction

```powershell
$env:M2_ROOT = "$HOME/Downloads/m2-handoff/run"
$py = '.\.venv-xgb\Scripts\python.exe'
& $py -m pytest tests/api/check_m2_preflight.py -q --tb=short
& $py -m pip check
& $py -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py -q --tb=short
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/Verify-AppAiHandoff.ps1 -Preview -Archive "$HOME/Downloads/ai-xgboost-synthetic-app-handoff.zip"
```

- Explicit external-fixture checks passed 26 cases. Both synthetic TRAIN_ONLY
  states (448 records, projection/v1) reproduced the supplied Prepared values
  exactly for prefixes 1, 255, 256 and 257 (256 + 1). Prepared served as the
  untouched comparator. Reference labels and probability dimensions were checked
  (Normal/Attack 257 × 2 and ordered multiclass 257 × 14). No model predictions ran for M2.
- Dependency check passed. API/APP passed 426 with two deprecation warnings
  (OpenTelemetry logs and Starlette TestClient). Excluded test_replay_runtime.py
  to avoid fitting models. No full repository claim.
- Legacy 16-feature preview passed metadata 19, security 21, compatibility 18.
  Local temporary log `app-ai-gate-6b29cfac-2166-4120-8dfc-51ba7d3d13fb.txt` in TEMP.

## Required before serving

1. Obtain independent per-task manifest pins and the AI verifier at
   `be2d1e6a64d36a87fbc7739e780a4982c4248d57` with verified DATA checkout
   `efa1671fdcce3775100fed3fb7992b0ea1e7485a`. Confirm CPU dependency policy
   (export metadata includes torch 2.10.0+cpu, absent locally), actual loaded
   fingerprint algorithm and binary decision/tie rule. Pooling labels alone
   does not determine that rule.
2. Approve server-selected M2 schema and Prepared provenance policy. Current
   replay accepts at most 32 manifest columns and checks legacy names. Propose
   exactly 71 Prepared columns for M2 only, retaining byte, row and batch limits.
3. Verify both loaded instances against all original outputs (exact labels,
   absolute tolerance 1e-7, relative tolerance zero), then exercise authenticated
   replay, rollback, retry, restart, SQLite and two-process UI. All are NOT RUN
   for M2. No localhost ports or screenshots claimed. Official inference DISABLED.
   G2/G3/G4 remain BLOCKED.
