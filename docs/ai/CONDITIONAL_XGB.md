# Conditional CSV pilot · EXPERIMENTAL only

Use the clean DATA revision 256d03b749e47ce0f085831e21af72b0c41bbe42 as WAVE2_ROOT.
From DATA with Python 3.11.9, run in a private single-writer workspace.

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

Only for a future passing decision, DATA independently reviews leakage and source
continuity, verifies the immutable Wave 2 raw/ release against the pilot, and pins
the SHA-256 of the owner decision via reviewed DATA revision and AI dependency update.
The decision is compact UTF-8 sorted-key JSON, no trailing newline. Fields:
scope EXPLORATORY_XGB_BINARY_MULTICLASS, candidate (candidate.json SHA-256), release
(raw/manifest.json SHA-256), sequence (sequence.json SHA-256), config (canonical
m2.json SHA-256), rule (candidate policy digest), per_file_floor_confirmed and
leakage_cleared true. Never install the failed candidate. No new release or approval
was generated for this run. After a policy change the gates must be reviewed again.

From the clean AI checkout, with decision.json beside candidate.json and raw/:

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
