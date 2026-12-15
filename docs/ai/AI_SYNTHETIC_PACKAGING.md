# Synthetic training and candidate packaging

Local experiment only. No DATA release, Test input, ranking, official selection or startup
activation. Use the isolated combined source described below. The Wave 2 parent alone
lacks DATA modules and contains an older loader. Do not deploy that tree or install its
legacy requirements. The separate XGBoost service environment must not import training.

## Combined test source

Start with a clean archive of develop ab440699aa5bb05298a72f11954d1de39eaa2c67.
Retain DATA, APP, the XGBoost loader, bundle, validation module and integrated
tests/models/fixtures/app12_model_artifact.py. In a disposable directory only, supply
the Wave 2 checkout's src/evaluation, src/training except validation.py,
src/models/isolation_forest.py, and tests/models except the fixture above.
The experimental mapping and preprocessing JSON already tracked in develop are
needed for one older test. No recovered CSV, PKL or Test partition is needed.

Verified training environment: CPython 3.11.9, NumPy 2.4.6, SciPy 1.16.3,
scikit-learn 1.7.2, XGBoost 3.1.3, torch 2.10.0+cpu, skops 0.16.0.
Do not use this as a service dependency change. Run from the combined root.
Supply the full training commit SHA from the clean AI checkout as AI_REV.
Record the develop SHA and hashes of overlay files independently.

    python -m src.training.synthetic_package candidate --seed 42 --git-sha $env:AI_REV --export-family xgboost
    python -m pytest tests/models/test_synthetic_package.py -q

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
