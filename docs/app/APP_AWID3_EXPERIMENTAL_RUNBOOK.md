# APP-AWID3 — APP-12.2 Validation Reference replay

Windows evidence from 2026-12-16, working tree based on
`c743a7dcf60b80911511e3d78d587d363e75e239`, branch
`feature/app-awid3-real-xgb-integration`. Only the two named experimental
exports are approved for private localhost reference replay. Official inference DISABLED.
G2/G3/G4 BLOCKED and G5 NOT READY.

## Authorization and results

| Check | Binary | Multiclass |
|---|---|---|
| Task-specific publisher pin, inventory and native UBJ | PASS | PASS |
| Loaded fingerprint on the measured CPU instance | PASS | PASS |
| Ordered labels | 257/257 | 257/257 |
| Probabilities, maximum absolute error | 257 × 2, 0.0 | 257 × 14, 0.0 |
| Raw 9 to Prepared 71, exact equality | PASS | PASS |
| Reference-row replay rights | PASS | PASS |
| AWID3 HTTP upload, events, retries, rollback, populated UI | PASS | PASS |

AI Owner confirmation relayed through the project team independently supplied
the manifest and loaded-model pins in [awid3_adapter.py](../../src/api/awid3_adapter.py).
[Preflight](../../src/api/awid3_preflight.py) checks the delivery measurement
`da8790a36b5d83b8cbb2d0863b24c39ca78bdde0b6939fec9b4172cf824442d9`.
The 13 ZIP entries match the external directory. Internal SHA256SUMS and
AWID3_VALIDATION.md provide consistency checks only. The verified manifest binds
the exact model, state and reference bytes. No request or local checksum file
can authorize a model. Keep private files off Git and outside the submission.

The decision digest confirmed by the owner matches DATA conditional.REVIEWED at
`db035b5d5acb90d7e75bab8d648d23b3c065e94d`. Scope is
EXPLORATORY_XGB_BINARY_MULTICLASS. APP checks the DATA sequence pin, TRAIN and
VALIDATION support, split, release and training identity, state code SHA and
AI training SHA `0a2f794f8a1715d0792c10c0906421c8e8ce5f6c`.
The authenticated export binds upstream evidence. APP did not rerun leakage
analysis, fit preprocessing or evaluate an independent Test set. There is no
capture-independent generalization claim.

The two projection/v1 contracts and the AI inference implementation were compared
against the above Git revisions. DATA transform_frozen uses TRAIN_ONLY ALL
(9,703,916 training rows), unclipped scaling, pair encoding and five flags.
The real state omits Python metadata. The runtime checks Python 3.11.9 directly.
The synthetic profile still requires its original Python metadata and pins.
The CPU wrapper takes the first maximum in class order. Binary Attack requires
p1 > p0. No calibration or anomaly output is inferred. The verifier checks the
actual loaded fingerprint before and after prediction, and compares each label
and probability at sizes 1, 255, 256 and 257 (256 + 1), atol 1e-7 and rtol 0.
These are serialization and integration checks on the supplied Validation prefix.

## Offline verification

From the repository root with the existing Python 3.11.9 XGBoost environment
(NumPy 2.4.6, scikit-learn 1.7.2, XGBoost 3.1.3), use a private terminal.
Only aggregate deltas are printed. Do not share local paths or private vectors.

```powershell
$py = '.\.venv-xgb\Scripts\python.exe'
$env:AWID3_ROOT = "$HOME/Downloads/awid3-xgb-app-private"
$env:AWID3_ARCHIVE = "$env:AWID3_ROOT.zip"
& $py -m scripts.awid3_demo verify binary
& $py -m scripts.awid3_demo verify multiclass
```

Both commands exited 0. A missing file, issuer pin mismatch, changed model or
invalid state must stop verification. Restore the original release without
editing the trust registry or replacing the reference outputs.

## DATA Owner authorization and retention

Hoàng Phúc granted **CONDITIONAL APPROVAL — EFFECTIVE** on 2026-12-16 for
localhost EXPERIMENTAL replay of exactly 257 approved Validation rows per task
and input representation. The [server registry](../../src/api/awid3_replay.py)
binds each task to the AI Owner manifest and the corresponding reference digest.
It cannot be set by HTTP, a package, CLI arguments or environment variables.
The API accepts only the full canonical CSV from the verified reference (ASCII,
ordered names, Python float repr, LF with final LF). It compares both SHA-256
and bytes. The 71-column exception stays within the opt-in profile. Raw uses
the frozen projection once per inference attempt. Prepared goes directly to the
verified adapter. The inherited experimental policy flags non-Normal as MEDIUM.
Neither confidence nor anomaly score is assigned. No severity is ground truth.

The [route](../../src/api/replay_routes.py) bypasses SQLite payload staging for
server-resolved references. The [repository](../../src/database/replay_repository.py)
binds SQL NULL on insertion. This covers VALIDATED, RUNNING, PARTIAL, FAILED and
COMPLETED, including the journal path. The existing completion update clears the
field again. Retry rechecks the loaded instance, grants, state, payload and row
digests. Staged input exists only in process memory. Stopping the server releases
the in-memory reference cache. No claim of forensic memory erasure is made.

History retains results, event identifiers, timestamps, schema names, source,
model and release provenance and hashes. A strict event detail allowlist blocks
unexpected nested fields before commit. A PARTIAL replay keeps its committed
prefix. Restore the approved files and retry the same request. FAILED cannot be
retried without a reset decision. Inspect the failure and use a new isolated
database for a separately authorized restart. Never edit replay tables by hand.
No CSV cleanup job or persistent CSV copy is required.

## Local demo

Use the same PowerShell session as offline verification. Stop on failed checks.
Use only an isolated single-user machine. Bind both processes to 127.0.0.1.
Do not use proxies, port forwarding, shared hosts or public URLs. Dashboard read
endpoints are local and do not require the replay token. Non-replay writes are
disabled on the AWID3 server. Use an unoccupied port. Start one task at a time.

```powershell
$task = 'binary' # repeat separately with multiclass
$env:AWID3_DEMO_DIR = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))).FullName
$env:AWID3_DEMO_TOKEN = & $py -c "import secrets; print(secrets.token_hex(32))"
function Start-Awid3DemoApi {
    $proc = Start-Process -FilePath (Resolve-Path $py).Path -ArgumentList '-m','scripts.awid3_demo','serve',$task -WindowStyle Hidden -PassThru
    for ($i=0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 500
        if ($proc.HasExited) { throw 'API exited' }
        try {
            $null = Invoke-RestMethod 'http://127.0.0.1:18771/health' -TimeoutSec 1
            return $proc
        } catch { continue }
    }
    $proc.Kill()
    throw 'API timeout'
}
$api = Start-Awid3DemoApi
& $py -m scripts.awid3_demo raw $task
if ($LASTEXITCODE) { throw 'Stop and inspect Raw replay' }
& $py -m scripts.awid3_demo prepared $task
if ($LASTEXITCODE) { throw 'Stop and inspect Prepared replay' }
Invoke-RestMethod 'http://127.0.0.1:18771/dashboard/event-summary'
```

Open a separate terminal without the token for Streamlit.

```powershell
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:18771'
& .\.venv-xgb\Scripts\python.exe -m streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=18772 --server.headless=true --browser.gatherUsageStats=false
```

Open [Streamlit](http://127.0.0.1:18772) and choose persisted data. Check the
AWID3 Validation Reference EXPERIMENTAL notice, KPIs, History detail and Alert
Management detail against GET /events and GET /events?alert=true. No live
capture or independent Test is involved. Keep only sanitized results.

For restart, stop Streamlit with Ctrl+C. Run `$api.Kill()` and
`$api.WaitForExit()`, then repeat from `$api = Start-Awid3DemoApi` with the same
directory, task and keys. Restart Streamlit. After verification, stop the
processes again, clear the token via `Remove-Item Env:AWID3_DEMO_TOKEN` and
remove only the dedicated temporary demo database and sidecars after closing
handles. The automated tests do this in a TemporaryDirectory.

## Acceptance on Windows, 2026-12-16

| Profile | Mode | Rows | Alerts | Non-alert | Batches |
|---|---|---:|---:|---:|---|
| Binary | Raw | 257 | 37 | 220 | 256 + 1 |
| Binary | Prepared | 257 | 37 | 220 | 256 + 1 |
| Multiclass | Raw | 257 | 58 | 199 | 256 + 1 |
| Multiclass | Prepared | 257 | 58 | 199 | 256 + 1 |

The four logical replays produced 1,028 events and 190 alerts across two
databases. Both modes represent the same inputs per model. Retries and repeat
test runs are excluded. Counts describe APP policy decisions only.

- Binary API 47271, UI 47308 → 47319 → 22836. Overview 514 / 74 / 440 (14.4%).
- Multiclass API 39242, UI 39250 → 39263 → 52614. Overview 514 / 116 / 398 (22.6%).
- Each Raw tail insert was intentionally aborted by a SQLite trigger. HTTP 500,
  PARTIAL, 256 rows committed and no CSV retained. Removing the trigger and
  restarting recovered the tail. Replaying both keys after another full stop
  preserved all stored records. Temporary databases and sidecars were removed.
- Chrome checked persisted KPI values and the API-selected IDs on History
  (Prepared row 256) and Alerts (Prepared row 249). Two earlier automation
  attempts read the page before the new details or KPIs were ready. Explicit
  waits resolved these timing issues. Final capture exited 0.
- Six sanitized PNGs and selected console lines are outside Git under
  APP-FINAL-EVIDENCE/awid3-20261216 in the repository's parent directory.

## Regression commands

```powershell
$env:M2_ROOT = "$HOME/Downloads/m2-handoff/run"
& $py -m pytest tests/api/check_awid3_private.py tests/api/test_awid3_isolation.py tests/api/check_awid3_localhost.py tests/api/check_awid3_replay.py -q --tb=short
& $py -m pytest tests/api/check_m2_preflight.py tests/api/check_m2_adapter.py tests/api/check_m2_replay.py tests/api/check_m2_localhost.py -q --tb=short
& $py -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py -q --tb=short
& $py -m pytest tests -q --tb=short -rs
& $py -m pip check
& $py -m compileall -q src tests scripts
git diff --check
```

| Suite | Result |
|---|---|
| AWID3 offline, isolation, missing-artifact smoke and real replay | 77 passed |
| Synthetic M2 | 106 passed |
| API/APP subset | 435 passed |
| Full default discovery | 701 passed, 3 skipped |
| pip check and compileall | PASS |

Counts overlap. The full suite includes the legacy runtime fixture module omitted
from the subset. External check files need explicit invocation. Three PKL tests
require WIFI_ZENODO_ROOT (audit, preprocessing and splitter). Two deprecation
warnings involve OpenTelemetry logs and Starlette TestClient. The full suite
was rerun after the final Overview notice. No training or independent model
evaluation was performed on AWID3. Wider replay, new artifacts, official
inference and release approval remain outside this authorization.
