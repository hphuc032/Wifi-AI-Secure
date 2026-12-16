# Frozen projection evidence | BLOCKED for passive compatibility

The [DATA snapshot and references](../wave1/PASSIVE_MONITORING_FEASIBILITY.md)
identify draft contract `1.0.0-draft.1`. Field order matched statically in
[offline checks](OFFLINE_TEST_REPORT.md). Approval for AWID3 Validation
Reference replay does not transfer to a new fixture or passive source.

## Handoff required for independent APP verification

AI reports frozen preprocessing and both manifests passed its checks.
[DATA closeout](OFFLINE_TEST_REPORT.md) verified one original state and
the synthetic DATA projection. APP-side parity remains unmeasured.
An independently approved oracle and M01 domain review remain outstanding.
Before reproducing the projection, request the following through an approved
offline channel, keeping private fixtures outside Git.

- Reviewable AI commit, exact runner, commands, dependency versions and
  per-task manifest hashes authenticated separately from the bundle. Identify
  which frozen state each task uses by exact file SHA-256 and version. Record
  the hash convention, contract digests and Train lineage.
- Hash-pinned ordered Raw 9 vectors and expected Prepared 71 outputs for
  each positive case, paired by case ID and ordinal. Include dtype, shape,
  expected rejection stage and reason for negatives, and frame descriptors
  with length, encapsulation and applicability evidence for frame cases.
  Supply the oracle's generation provenance. Never regenerate expected
  outputs using the implementation being checked.
- Agree on absolute and relative tolerances before comparison. For scaled
  entries require `abs(actual - expected) <= atol + rtol * abs(expected)`.
  Record maximum absolute delta, mismatch counts and coverage per case group.
  A reported zero delta does not define the tolerance. Missing evidence
  blocks parity sign-off. This procedure ends before either model runs.

## Proposed offline comparison sequence

1. DATA approves the [Raw semantics](RAW9_VALIDATION.md), paired fixture
   identity and input scope. AI supplies a separately authenticated state
   digest, manifest identity, independent expected Prepared 71 rows, numeric
   precision/tolerance and dependency lock. Bind these to release, split,
   assignment, Train fingerprint, task, code revision and mapping hashes.
   A checksum inside a fixture cannot grant trust.
2. Check against [AWID3 metadata](../../../src/api/awid3_preflight.py)
   and [projection contract](../../../src/api/m2_preflight.py). Require
   `TRAIN_ONLY`, selector ALL, consistent Train count, exact bounds, two
   finite ordered minima/maxima, matching constant mask, class order per
   task and exact Raw/Prepared lists. Reject unknown versions, refitted or
   synthetic substitute state. No model load or prediction is required.
3. After separate evidence approval use the unchanged
   `src.api.m2_preflight.transform(raw, state)` once per validated snapshot
   with `projection/v1`. Its numeric interface assumes trusted state and
   positional order. Enforce presence, names and provenance upstream.
   Split 257 eligible offline rows into 256 + 1 when testing boundaries.
   Never pass Prepared through transform. Never call fit.
4. Require finite (N,71) `<f8` in exact order with unchanged ordinals.
   Positions 0–1 are unclipped Train min-max values for length and duration,
   zero only by the defined constant rule or a genuine scaled zero.
   Positions 2–65 are fc_pair_00 through fc_pair_63 with one 1 at
   `2 + 16 * type + subtype`. Positions 66–70 retain Raw 4–8.
   Compare all rows to the independent oracle. Require exact bits and order,
   owner-approved tolerance for scaled values, zero missing or excess rows.
   Block if the oracle, tolerance or coverage decision is missing.

## Isolation invariant

[AWID3Execution](../../../src/api/awid3_replay.py) retains its complete
257-row Validation reference requirement and task-specific replay rights.
Its [verification boundary](../../../src/api/awid3_adapter.py), Binary and
Multiclass pins, synthetic M2, FastAPI authentication, SQLite history and
Streamlit stay unchanged. Offline output never enters those paths. No
DetectionEvent, alert, confidence or model-quality claim follows from parity.
Passive Monitoring stays DISABLED even after a successful offline comparison.
