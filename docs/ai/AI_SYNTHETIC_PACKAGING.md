# Synthetic training and candidate packaging

Synthetic experiments only. No ranking, official selection or deployment.
This candidate already contains the training code and DATA interfaces. Use a
clean checkout directly. Never copy modules from another branch onto it.

## Separate test processes

Start from the repository root with Python 3.11.9. Use two independent package
environments. Do not add the training environment to the service import path.

* Offline AI tests need the APP test stack, requirements-ai-xgboost.txt,
  PyTorch 2.10.0+cpu from https://download.pytorch.org/whl/cpu and skops
  0.16.0. These are observed test versions, not a new shared lock. Do not
  install the historical Wave 2 dependency file.
* APP integration uses requirements-app.txt and requirements-ai-xgboost.txt
  without Torch or skops. The isolated check needs the original synthetic
  pre-fitted baseline directories at WIFI_AI_PREFITTED_FIXTURES.
  It must run in a fresh process. Do not collect the training suite here.
* The full-regression setting is for offline tests only. Never start an APP
  server with it. Run the following in separate PowerShell sessions with the
  corresponding interpreter activated.

Offline AI (includes RF rejection, positive FeedForward round trip, AI-09/10
and packaging):

    $env:WIFI_AI_RUNTIME_PROFILE = 'full-regression'
    python -m pip check
    python -B -m pytest tests/models -p no:cacheprovider -q --tb=short -rs

Isolated XGBoost:

    $env:WIFI_AI_RUNTIME_PROFILE = 'xgboost'
    python -m pip check
    python -B -m unittest discover -s tests/models -p check_xgboost_runtime.py -v
    python -B -m pytest tests/api/test_replay_runtime.py tests/app/test_replay_dashboard_e2e.py -q

## Optional new synthetic run

Use the training environment only, a clean revision and an unused path.
The existing APP handoff is immutable. Do not replace it with this output.

    $env:AI_REV = git rev-parse HEAD
    python -m src.training.synthetic_package candidate --seed 42 --git-sha $env:AI_REV --export-family xgboost

Omit --export-family for comparison without a model artifact. Use a fresh output
directory. FeedForward export is for a separate offline process with
WIFI_AI_RUNTIME_PROFILE=full-regression only. RF and Isolation Forest disk
export are not supported here. Do not enable full-regression in APP.

## Evidence boundary

Seeded independent Train and Validation streams contain 24 and 10 examples per
class. The mapping has 16 ordered synthetic columns and codes 0–13 with Normal at
0. No feature or label is claimed to be from real traffic. Fit experimental min-max
on Train only. The callback retains the requested fitted instance from AI-10 without
a second fit. FeedForward checkpoint and anomaly threshold use Validation.
Isolation Forest fits 24 Normal Train examples, selects its strict > threshold on
10 Normal Validation examples and reports binary detection separately.
The 0.1 target is a smoke-test parameter only. A score equal to the threshold is
not anomalous. The score is not a probability. No calibration or confidence implied.

validation.json is an offline report, not part of the wire manifest. It links the
configuration, runtime versions, model state, candidate manifest LF digest, Train
fingerprint, mapping and preprocessing. Wall times vary. Verify package bytes and
loaded fingerprint separately. The manifest still has training_evidence=null.
Locally generated manifest.json is not independent trust. Review its digest and
promote it to separately protected server configuration before any integration
test with APP. No self-attestation from a replay request, checkpoint, or probe.
An output directory is published only after validation. Never reuse it for retraining.

## Integration

Tiến Đạt can load the approved synthetic candidate via load_verified_replay_bundle,
pin bundle.identity and call verify_identity before each batch and retry. Use
predict_raw for raw rows or predict_transformed for validated TransformResult.
Use the same bundle throughout a replay. Test authorization of the server config,
HTTP 409 and rollback/retry/idempotency in APP. Compare ordered probe predictions,
including the absence of uncalibrated confidence. No new wire fields.
