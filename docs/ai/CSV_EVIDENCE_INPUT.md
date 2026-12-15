# CSV pilot evidence verifier · read-only

Run in a clean AI checkout with WAVE2_ROOT pointing to Wave 2 efa1671.
This command neither materializes assignments nor fits a scaler or a model.

    python -B -m src.training.csv_approval --approval <owner.json> --trusted-sha <external SHA256>

OWNER_PINS is intentionally empty. An input or CLI hash cannot authorize itself.
Require separate review of the owner's authenticated digest before accepting any
real input. All files must be immutable in a trusted private directory. Digests are
lowercase SHA-256 of exact bytes. This is a proposed AI consumption interface,
not an accepted DATA or APP protocol.

- owner.json binds data_commit, sequence, dataset, config (canonical m2.json digest),
  split, leakage, state, embargo, min_support per class and partition, scope
  EXPLORATORY_ONLY and explicit grants listed in verify_evidence.
- sequence.json must match the existing pinned 18-source sequence-screen/v1 pilot.
  raw/ is a separate externally verified Wave 2 SAMPLE release for those exact
  sources. The two-file smoke release is incompatible. No rediscovery by filename.
- split.json binds sequence, dataset, assignments, train_sha256, support, partitions
  TRAIN and VALIDATION only, ratio [80,20], ordering SOURCE_ORDINAL, context,
  embargo, capture_independent false, ties_reviewed and regressions_reviewed true.
  chains list externally adjudicated ordered source IDs in sources and a boundary
  equal to floor(4N/5) in original logical ordinals, before filtering. Each source
  occurs once. Exclude gap frames on both sides, gap >=1024 and greater than context.
  Short or ambiguous chains require an owner decision. No implicit concatenation.
- assignment.jsonl contains [id,role] per projected row in release order, including
  EMBARGO. Checks use SQLite for ID uniqueness and cross-partition feature hashes.
  leakage.json binds dataset, split and all nine CHECKS with PASS. Sequence overlap,
  clock resolution, authorized joins and unknown lineage require independent DATA
  evidence. The verifier does not derive those conclusions from counters.
- DATA must provide a separately approved frozen state.json. Preserve Wave 2
  projection/v1 with source AWID3_CSV_DERIVED, selector ALL, TRAIN_ONLY, code_sha,
  seed, release_id, split_digest and class order. Fingerprint all eligible TRAIN
  rows in release order before AI sampling by concatenating each 9-value little
  endian float64 vector and little endian int64 label into one SHA-256 stream.
  Check count, bounds, constant mask and observed pair IDs against that stream.
  Never relabel this state SYNTHETIC. No real fit or transform enabled here.

The verifier emits provenance only. Existing csv_pilot real and m2-xgb/v1
synthetic-only loaders remain unchanged. A passing fixture is not permission to run.
