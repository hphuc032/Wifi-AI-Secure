# Wifi-AI Secure

AI-assisted tool for detecting attacks in Wi-Fi networks.

## Project workstreams

| Member | Workstream | Branch |
|---|---|---|
| Hoàng Phúc | AWID3 data ingestion, cleaning, preprocessing, feature engineering | `feature/data-pipeline` |
| Quốc Đạt | ML models, training, evaluation, inference | `feature/ai-models` |
| Tiến Đạt | Backend/API, dashboard, database, alerting | `feature/dashboard` |

## Start here

1. Read [the team work plan](docs/WORK_PLAN.md).
2. Read [the module interface contract](docs/INTERFACE_CONTRACT.md).
3. Clone the repository and check out your assigned branch.
4. Work only in your module's folders and open a pull request to `develop`.

## Important

- AWID3 is research/training data. Do not commit the dataset or large model files to Git.
- Keep raw data local under `data/raw/`; use Git LFS or external storage only if the team explicitly decides to version large artifacts.
- Do not use a random row-level split if it can leak related traffic between train and test. Document the split strategy.
- The initial API/schema examples are contracts for integration, not measured model results.
- Only use this project on networks and traffic captures you are authorized to monitor.

## Run the local application

Start with [DOC-02 — installation, API, demo and release checklist](docs/app/DOC_02_APP_GUIDE.md).
Use **CPython 3.11.9 x64** for this reproducibility baseline. Run from the repository root in PowerShell.
Set `$base` to your verified interpreter if the default per-user path differs. No activation or launcher is required.

```powershell
$base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
if (!(Test-Path -LiteralPath $base -PathType Leaf)) { throw 'Set $base to the verified interpreter' }
& $base -c "import sys; print(sys.executable,sys.version); sys.exit(0 if sys.version_info[:3]==(3,11,9) and sys.maxsize>2**32 else 1)"
if ($LASTEXITCODE -ne 0 -or (Test-Path .venv)) { throw 'Check Python or use the existing environment instructions in DOC-02' }
& $base -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Cannot create venv' }
.\.venv\Scripts\python.exe -m pip install -r requirements-app.txt
if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
.\.venv\Scripts\python.exe -m pip check
```

After a successful check, start FastAPI in terminal A. SQLite defaults to `~/.wifi-ai-secure/events.sqlite3`.
For a disposable demo database, follow DOC-02 before starting the API.

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Start Streamlit in terminal B, then open [the dashboard](http://127.0.0.1:8501) or [API docs](http://127.0.0.1:8000/docs).

```powershell
$env:WIFI_AI_API_BASE_URL = 'http://127.0.0.1:8000'
.\.venv\Scripts\python.exe -m streamlit run src/app/main.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

- **Standard APP** uses [requirements-app.txt](requirements-app.txt). View stored events or select MOCK / DEMO. The default server starts without a predictor.
- **Synthetic XGBoost replay** requires a separate environment with both APP and [XGBoost dependencies](requirements-ai-xgboost.txt), a verified fixture and explicit server configuration. See [the replay contract](docs/app/APP-12_2_EXPERIMENTAL_REPLAY_CONTRACT.md). Follow the [two-process demo](docs/app/APP_LOCAL_DEMO_GUIDE.md), merged into develop in [PR #30](https://github.com/hphuc032/Wifi-AI-Secure/pull/30).
- **Local use only.** Event reads and writes are outside experimental bearer authentication. Do not expose these services publicly. Official inference is disabled. G2/G3/G4 remain blocked.
