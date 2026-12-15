# Conditional CSV pilot · EXPERIMENTAL only

The current 18-file candidate fails. No owner pin is installed. Neither a CLI
digest nor an existing synthetic artifact can authorize training. This runbook
supersedes the preflight-only instructions for these two local branches.

Use a private single-writer workspace. Python 3.11.9, M2 offline dependencies.
Set WAVE2_ROOT to the clean DATA pilot checkout b4a9d8a8c1cdc95f760a7f068e5a853afb643791.
For the diagnostic only, run from that DATA checkout with the original extracted
root, pinned CSV manifest, quarantine ledger, sequence file and a fresh filename.

    python -B -m src.data.awid3_csv_derived.temporal ROOT INVENTORY LEDGER SEQUENCE OUTPUT

The scanner tests floor(4*N/5) separately per file as a hypothesis. No verified
joins. It screens the cut and both 1024-frame edges for epoch and relative ties.
Any unresolved timestamp discontinuity or reset invalidates the file. No short
segment adjustment or class-dependent rescue. Counts for invalid boundaries are
diagnostic only. Reuse exact-feature and adjacent-pair evidence only after checking
each ordered record digest. No claim of capture independence or full leakage clearance.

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
