# APP-12.2 — XGBoost synthetic review only

G2 BLOCKED. G3/G4 unaccepted. No APP endpoint approval, production deployment or final model selection.

## Install and generate a disposable probe

Use a fresh Windows x64 CPython 3.11.9 environment. Run from the repository root.
The AI branch supplies src/models and src/training. Provide DATA's src/data package
on the Python path in the integration snapshot (verified at cd76dd32d982c951204cc701744f01cec70208d3).
It supplies feature_mapping, feature_schema, preprocessing and their dependencies.
No APP code or DATA implementation is bundled. Reaudit the resolved stack if adding APP packages.

```powershell
py -3.11 -m venv .venv-xgb
.\.venv-xgb\Scripts\Activate.ps1
python -m pip install --only-binary=:all: -r requirements-ai-xgboost.txt
python -m pip check
$env:WIFI_AI_RUNTIME_PROFILE = 'xgboost'
$probe = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
python -c "import runpy; runpy.run_path('tests/models/fixtures/app12_model_artifact.py',run_name='__main__')" $probe --family xgboost
```

This generator fits only a small synthetic fixture. probe.json holds sample rows and expected
outputs. For disposable tests use xgboost.model, manifest.json, mapping.json and state.json.
For server startup independently approve the manifest and provision read-only locations as
described in [the loader policy](AI_MODEL_ARTIFACT_LOADER.md). Never publish the fixture files.

## Startup and ReplayExecution

```python
from dataclasses import asdict
from src.models.model_artifact import load_verified_replay_bundle
from src.models.verified_replay_bundle import VerifiedBundleIdentity

bundle = load_verified_replay_bundle(
    config.artifact_path, manifest_path=config.trusted_manifest_path,
    mapping_path=config.mapping_path, state_path=config.preprocessing_path,
)
# At creation store this server-generated pin with the replay.
pin = asdict(bundle.verify_identity(bundle.identity))

# For each uncommitted batch and retry use the original server-side record.
expected = VerifiedBundleIdentity(**stored_pin)
with bundle.verified_batch(expected):
    if raw_input:
        records = bundle.predict_raw(matrix, feature_names=feature_names)
    else:
        records = bundle.predict_transformed(result)
# Persist only after successful context exit.
```

Fail startup closed for replay on any configuration, verification or dependency error.
Use the same bundle as PredictorAdapter and verifier. No second predictor. Keep each
guarded operation synchronous on one thread. Use bundle.identity.app_provenance() for
the existing wire projection. Never overwrite a stored pin with the current identity.
Raw N×16 float64 uses one transform. Prepared requires DATA TransformResult with verified
metadata and order, zero further transforms. APP limits each transaction to 256 rows.
Never persist predictions or events on mismatch. Preserve prior committed batches.

## Evidence — 2026-12-12

Isolated Python 3.11.9 with only six pinned distributions, pip check and compileall exit 0.
PyPI release JSON and GitHub reviewed pip advisories returned no active matches for those
six versions at audit time. This excludes the separate full stack and the interpreter.
The isolation guard checks package absence and attempted imports before loading the AI modules.

For parity use the approved external fitted synthetic baseline root in
WIFI_AI_PREFITTED_FIXTURES (random_forest, feedforward and xgboost folders with artifacts
and manifests, plus XGBoost reference.json, mapping.json and state.json). Baseline stack
torch 2.8.0+cpu and skops 0.13.0. Do not regenerate on the target stack or claim a different
XGBoost version was tested. The smoke probe alone cannot replace this baseline.

```powershell
python -B -m unittest discover -s tests/models -p check_xgboost_runtime.py -v
```

6 passed, 0 failed/skipped, exit 0. Labels and probability parity (atol 1e-6, rtol 0)
on nonempty sizes 1, 16, 255, 256, 257, 513 and 1024 versus chunks of 256. Empty input
returns no records. No refit during replay. Real synthetic RF and FeedForward exports
rejected before decode. Malformed payload, identity, order and checksum failures rejected.

Separate full environment only, set WIFI_AI_RUNTIME_PROFILE to full-regression before
starting Python. With the same six pins plus torch 2.10.0+cpu, skops 0.16.0, pytest 9.2.0
and dependencies, run python -B -m pytest tests/models -q -rs --tb=short -p no:cacheprovider.
56 passed, 2 failed, 1 skipped, 160 subtests passed, exit 1. RF cross-version and RF
round-trip subtest still expect loading and fail. Combined APP snapshot missing for one test.
Do not deploy the full environment. Torch advisories and RF Tree trust remain unresolved.

## Joint checks for Tiến Đạt

- Check startup failure and manifest permissions, raw/prepared paths and matching probe outputs.
- Swap weights with identical name/version, reject before batch and retry, then retry with original.
- Verify ordering, rollback, no duplicate (replay_id, row_index) and unchanged committed prefix.
- Run APP endpoints, SQLite and combined dependency audit at the agreed APP SHA.
