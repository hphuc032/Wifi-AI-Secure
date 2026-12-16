# Conditional CSV pilot · EXPERIMENTAL only

Use the clean DATA revision db035b5d5acb90d7e75bab8d648d23b3c065e94d as WAVE2_ROOT.
Use Python 3.11.9. For exact reproduction and checkpoint identity use AI
0a2f794f8a1715d0792c10c0906421c8e8ce5f6c with the DATA revision above.
Keep the existing candidate, raw release, state and artifacts. The following
DATA command documents the original audit only. It is unnecessary for handoff.

    python -B -m src.data.awid3_csv_derived.expanded ROOT INVENTORY LEDGER SEQUENCE candidate.json --jobs 8 --cache PRIVATE_CACHE

SEQUENCE pins the original 18. The new candidate binds the exact union with all
RogueAP, SSDP and Evil_Twin files by sorted path, digest and logical length.
Use fresh private cache or the same trusted local invocation only. Never accept
cache files supplied by another party. Keep indexes and raw staging out of Git.
Reject frame gaps, missing or decreasing clocks, inconsistent relative deltas,
offset spans over one second and absence of subsecond positive steps. Compare
relative time only inside each file. Exclude whole groups tying across retained
ends after a 1024-frame embargo per side of floor(4*N/5). Exclude empty sides.
Do not interpret shared Raw9 bins alone as source leakage. The legacy
csv_approval path still pins the original sequence inventory and cannot issue
expanded approvals. The new path is conditional_xgb.Approved and DATA.review.
A candidate hash alone never authorizes model fitting.

DATA independently reviews leakage and source
continuity, verifies the immutable Wave 2 raw/ release against the pilot, and pins
the SHA-256 of the owner decision via reviewed DATA revision and AI dependency update.
The decision uses compact sorted UTF-8 JSON without a trailing newline and binds
scope EXPLORATORY_XGB_BINARY_MULTICLASS, candidate (candidate.json SHA-256), release
(raw/manifest.json SHA-256), sequence (sequence.json SHA-256), config (canonical
m2.json SHA-256), rule (candidate policy digest), per_file_floor_confirmed and
leakage_cleared true. The reviewed decision SHA-256 for this scope is
0a47f82aa6d5ab7dcaf66de8308ef6c33158666976ca174bfa3053c68acc39d3.

From the clean AI checkout, with OWNER_DECISION beside candidate.json and raw/:

    python -B -m src.training.csv_pilot real --approval OWNER_DECISION --trusted-sha OWNER_PIN --out PRIVATE_OUTPUT

Only after gate success materialize ordered IDs and state in frozen/. Profiles
are binary and multiclass XGBoost only. Retain at most 5000 per original class by
seeded ID hash then restore original order. Binary weights equalize total Normal
and Attack weight. Validation is untouched. Frozen TRAIN SHA covers all TRAIN rows
in dataset order, little-endian float64 Raw and int64 label. No Validation or Test
fit. m2-xgb/v1 carries AWID3_CSV_DERIVED provenance and independent pre-export
probabilities. Verify both model folders against separately trusted pins. Review-only
APP adapter required. Local checkpoints assume a private workspace, never untrusted uploads.
No automatic deployment or official gate promotion.

## Local APP integration

Use separate AWID3_CSV_DERIVED and synthetic profiles. Accept each manifest
pin through the authenticated AI Owner channel. The command below loads the
native UBJ and evaluates private reference vectors. Run only within the
authorized reference-use scope, once per task. It returns a verification delta.

    python -B -m src.training.csv_pilot verify --out TASK_FOLDER --trusted-sha TASK_PIN

Training approval does not authorize APP replay, persistence or redistribution
of real reference vectors. Confirm permitted use with DATA first. Keep the
original TRAIN_ONLY state and the verified model together. Transform Raw9
once and verify Prepared71 without transforming again. Preserve class order
and take the first maximum probability. Confidence stays null without
calibration. Fail closed on identity changes, including retries across profiles.
