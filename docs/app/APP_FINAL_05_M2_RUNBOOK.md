# Prototype v0.1.0 — synthetic M2 localhost demo

**PASS for the authorized synthetic demonstration only.** Official inference DISABLED.
G2/G3/G4 BLOCKED. G5 NOT READY. No Test split, live capture or scientific evaluation.

## Trust and input contract

APP received explicit task-specific manifest confirmations from the AI Owner via
the operator's separate message. The standalone APP_CONFIRMATION.md was identical
to the ZIP entry and was not used for authentication. All 13 ZIP entries matched
the local copies by SHA-256. Observed M2-APP.zip digest
`c5dbe3cebfa285153e5c2e11b76684affeed58fb198925b92b65338ebb994241`
identifies this copy only. Use the [inventory](APP_FINAL_05_M2_PREFLIGHT.md)
for file digests. The [server pins](../../src/api/m2_adapter.py) are:

| Task | External manifest SHA-256 | Verified loaded fingerprint |
|---|---|---|
| binary | `28d4898f34928d67dc6cad2547fd6d3d3d6dbcef3b487879963a392fbb857b50` | `c888c7fc3c2a785e580ed38180ee0ce64eff056fd5bbe54ef081617d154af7c4` |
| multiclass | `2d34bef0193001c301b2fa3b5daa5eae21dad57cad0584f816b61472998d6bcd` | `f9bf26d1d7aa4c6fa1839b95e10671d36184a75ef0cb2fed661dee6af68fdcfc` |

AI revision `be2d1e6a64d36a87fbc7739e780a4982c4248d57` defines
`src/models/csv_handoff.py::verify_package`. APP uses the same CPU XGBClassifier
construction, AI XGBoost wrapper and loaded_model_sha256 implementation. The
wrapper and fingerprint files matched that revision. The first maximum in
class_order wins, including Normal for a binary tie. No manual threshold.
Both models matched 257 labels and all probability values (2 or 14 columns)
for Raw and Prepared, prefixes 1/255/256/257, maximum absolute error 0.0,
atol 1e-7 and rtol 0. The 257 case used 256 + 1. Oracle labels never become events.

Only LocalM2Config enables this profile. The same authenticated replay paths
use a server-selected M2 declaration (m2-xgb/v1, projection/v1, synthetic
TRAIN_ONLY). Legacy declarations retain their 32-column ceiling. Only ordered
prefixes of the signed-off inputs are permitted, 1–257 rows, 1 MiB maximum,
256 rows per operation. Canonical CSV uses ASCII names, comma separators,
Python 3.11 float repr, LF including final LF and no BOM. Both the hash and
bytes must equal the server rendering of the pinned reference inputs. A
numerically equivalent reformat is rejected. Raw 9 transforms once per attempt.
Prepared 71 bypasses transformation. Startup parity is a separate check.

## Windows reproduction

Use the existing XGBoost environment (Python 3.11.9, NumPy 2.4.6,
scikit-learn 1.7.2, XGBoost 3.1.3). Keep handoff, DB and credentials outside Git.
Use a trusted local workstation without a proxy, public tunnel or port forwarding.
Existing read APIs and legacy POST /events are not protected by the replay token.
Use a fresh demo DB per task. Run from repository root in PowerShell.

```powershell
$py = (Resolve-Path '.\.venv-xgb\Scripts\python.exe').Path
$env:M2_ROOT = "$HOME/Downloads/m2-handoff/run"
$task = 'binary' # repeat in a new demo directory with 'multiclass'
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$env:M2_DEMO_DB = Join-Path $demo.FullName 'demo.sqlite'
& $py -m scripts.m2_demo verify $task
if ($LASTEXITCODE) { throw 'M2 verification failed' }
$env:M2_DEMO_TOKEN = & $py -c "import secrets; print(secrets.token_hex(32))"
function Start-M2DemoApi {
    $process = Start-Process -FilePath $py -ArgumentList '-m','scripts.m2_demo','serve',$task -WindowStyle Hidden -PassThru
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        if ($process.HasExited) { throw 'Demo API exited' }
        try {
            $null = Invoke-RestMethod 'http://127.0.0.1:18761/health' -TimeoutSec 1
            return $process
        } catch { continue }
    }
    $process.Kill()
    throw 'API timeout'
}
$api = Start-M2DemoApi
& $py -m scripts.m2_demo raw $task
& $py -m scripts.m2_demo prepared $task
Invoke-RestMethod 'http://127.0.0.1:18761/dashboard/event-summary'
```

In a second terminal without the token, from the same directory:

```powershell
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:18761'
& .\.venv-xgb\Scripts\python.exe -m streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=18762 --server.headless=true --browser.gatherUsageStats=false
```

Open [Streamlit](http://127.0.0.1:18762). Use **Dữ liệu đã lưu**. The HTTP client
above submits fixtures, not the CSV Offline validation page. Capture Overview,
Detection History → Chi tiết sự kiện and Alert Management → Chi tiết cảnh báo.
Match the last Prepared alert ID across both pages, source synthetic_m2_TASK,
m2-v1, MEDIUM, null confidence/anomaly and experimental declaration. Normal
has no alert. Save screenshots without credentials outside Git.

Stop Streamlit with Ctrl+C. In the first terminal, restart the API without
changing the DB, token, task or keys. Restart Streamlit and repeat the checks.

```powershell
$api.Kill()
$api.WaitForExit()
$api = Start-M2DemoApi
& $py -m scripts.m2_demo raw $task
& $py -m scripts.m2_demo prepared $task
Invoke-RestMethod 'http://127.0.0.1:18761/dashboard/event-summary'
```

After inspection stop Streamlit and run `$api.Kill()`, `$api.WaitForExit()`
and `Remove-Item Env:M2_DEMO_TOKEN`. Retain or remove only the isolated demo
directory after closing handles. No changes to default startup are needed for
legacy rollback. HTTP 401 indicates auth failure, 413 size, 422 invalid declaration
or fixture, 409 identity or retry conflict and 503 unavailable runtime. Restore
the original pinned package before retry. Never weaken pins to make a demo run.

## Evidence and limitations

Two OS processes plus headless Chrome on implementation commit
`d81c10461d871fe67e2539bcbc535a42fc95c666`, 2026-12-15, Windows.
The harness used disposable ports and temporary DBs, terminated both processes,
restarted and replayed both keys. IDs, timestamps and alert flags were identical.
The DBs were deleted after closing. Termination tests do not prove graceful shutdown.

| Task | API | UI before / after | Events | Alerts | Non-alert | Prepared event inspected |
|---|---:|---|---:|---:|---:|---|
| binary | 38796 | 38807 / 38835 | 514 | 460 | 54 | replay/6a10bdbc66a2a39a288267c30d0e2ff2/256 |
| multiclass | 1887 | 1907 / 27882 | 514 | 476 | 38 | replay/ab546a15ea0f7b21a4c56de4d7ca1c89/256 |

Each DB intentionally contains two representations of the same 257 synthetic
rows. Counts are persisted events, not independent traffic samples. Local evidence
outside Git is in sibling directory APP-FINAL-EVIDENCE/m2-v010 (live.py,
browser.cjs and six task-prefixed PNGs). Automation used locally available Chrome
and Playwright. No model or screenshot is required in Git.

## Regression

Executed on the implementation working tree before the implementation commit:

```powershell
& $py -m pytest tests/api/check_m2_preflight.py tests/api/check_m2_adapter.py tests/api/check_m2_replay.py tests/api/check_m2_localhost.py -q --tb=short
& $py -m pytest tests/api tests/app --ignore=tests/api/test_replay_runtime.py -q --tb=short
& $py -m pytest tests -q --tb=short -rs
& $py -m pip check
& $py -m compileall -q src tests scripts
git diff --check
```

106 explicit M2 checks, 426 API/APP subset and 692 default tests passed, all
exit 0. The subset omits the legacy runtime fixture suite included in full pytest.
External check files need explicit invocation. Three DATA cases require
WIFI_ZENODO_ROOT and were skipped (audit, real PKL preprocessing, splitter).
Two warnings concern OpenTelemetry logs and Starlette TestClient. Dependency
and compile checks passed. The blocked-profile smoke is separate from the
successful browser run. Negative tests include tampered bytes, metadata, failed
startup parity, wrong fingerprint, non-loopback clients and a SQLite trigger
aborting row 256. The first 256 rows survived and retry committed the tail once.

## AWID3 exploratory handoff — BLOCKED

The AI branch at `e7f4e5fed38b3d7eb60fe82d5151bd5bbd8bcbea` illustrates
a separate gate even when a version string overlaps. Synthetic validation rejects
real context flags and non-synthetic sources. Before implementing a real adapter:

1. DATA must approve sequence and lineage evidence, release and temporal split
   digests, leakage review, Train fingerprint and frozen TRAIN_ONLY state.
2. AI must supply independently confirmed per-task pins, reviewed approval
   evidence, exact format, dependency policy, class mapping and decision rule,
   Raw and Prepared schema, frozen transform, model fingerprint algorithm and
   pre-export vectors with tolerances. Verify state code and training code separately.
3. APP must independently qualify a separate profile against those contracts,
   reject cross-profile retries and retest rollback, persistence and UI provenance.
   No synthetic defaults may supply missing real evidence. Exploratory scope is
   Train/Validation only. No Test set or capture-independent generalization claim.
