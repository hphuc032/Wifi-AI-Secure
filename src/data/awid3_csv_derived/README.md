# Wave 2 · AWID3 CSV experimental staging

Run from the repository root on Python 3.11.9 with the DATA/APP test dependencies,
NumPy 2.4.6, pytest 9.2.0 and jsonschema 4.26.0 (schema test only).

```powershell
python -B -m pytest -q -p no:cacheprovider --tb=short tests/data/test_csv_derived.py
python -B tests/data/test_csv_derived.py "$env:TEMP/w2-example"
python -B -m pytest -q -p no:cacheprovider --tb=short -rs tests/data tests/api/test_data_predictor_bridge.py tests/api/test_predictor_integration.py
```

The second command generates synthetic sources in a temporary folder, builds twice,
compares all bytes and prints the manifest SHA. Retain that digest separately.
Fixture labels intentionally conflict for identical 253-field projections to exercise audit.
Never substitute synthetic mode for snapshot verification.

## Read-only real sample

Pass the extracted root, pinned G2 CSV inventory JSON, internal quarantine JSONL,
an unused local output path and the archive as five positional arguments to this example.
The extracted tree and evidence must be immutable during execution. The output
parent must be private, local, single-writer and on one filesystem.

```python
from pathlib import Path
import sys
from src.data.awid3_csv_derived.release import build_dataset, iter_batches, verify_release

root, inventory, ledger, output, archive = map(Path, sys.argv[1:])
pin = build_dataset(root, inventory, ledger, output, archive=archive,
                    sample=["CSV/6.Kr00k/Kr00k_58.csv", "CSV/11.SSDP/SSDP_148.csv"])
manifest = verify_release(output, pin)
print(pin, manifest["counts"], manifest["groups"])
for x, y, provenance in iter_batches(output, pin, batch_size=256):
    assert len(x) == len(y) == len(provenance)
```

Empty sample selects all 745 sources for INTERNAL raw staging only. The archive
digest and inventory are verified, including sizes across CSV. Only selected CSV
contents are hashed before and after reading, including a digest of the actual stream.
Never infer publisher authenticity. The index uses local SQLite disk proportional
to rows. Provision free space for staging and the index before a full run.
Memory scales with the selected inventory, fixed ledger, shard size, parser limits
and file index in the manifest. Run CSV parsing in a dedicated process because
Python's CSV field limit is process-wide. Use 1024 rows/shard by default.
One writer only. Atomic rename on success, no overwrite of an existing release.
After a hard kill discard incomplete .wave2-* staging directories after inspection.
A matching destination must pass all digest checks before reuse.

## ML boundary

See manifest.schema.json. SHA256SUMS hashes manifest.json and every payload file.
A trusted external manifest SHA is required on reopen. Source keys bind snapshot,
relative path and file SHA. JSONL binds each projected row to ordinal, offset,
length, exact record digest and canonical feature digest. ID is the SHA-256 of
compact JSON [source key, ordinal]. Each NPY pair holds C-order little-endian
float64 Raw and int64 labels. No payload, raw label edits or fitted state in staging.
Accounting partitions raw into quarantined, missing, invalid, range and eligible
(first feature error in input order). Eligible means projection only. Review
exclusion rates and conflicts before any downstream use. Duplicate counts compare
with the first occurrence. Repeated adjacent pairs are screening evidence only.
No sequence, capture, partition or cross-configuration clearance is implied.

Read exact names from manifest.spec.raw (9), manifest.spec.prepared (71) and
manifest.classes (14, Normal index 0). SPECIFICATION pins projection/v1, contract
hashes, numeric bounds and encoding. Never sort class order or adapt legacy PKL axes.
Call transform.fit_train on synthetic TRAIN batches of (x, y) only with ordered names,
scope SYNTHETIC, selector ALL or NORMAL_ONLY, release_id, split_digest, code_sha and
seed. The caller controls fixture provenance. No real-data fitting entry point is
authorized. Pin returned bytes by SHA-256 separately. transform.transform accepts
Raw, names, state_bytes and expected_sha256 and returns Prepared plus drift metadata.
Do not transform Prepared twice. No APP runtime or official model is enabled.

After sequence evidence and explicit exception approval, review a split-bound reader,
all leakage checks, class coverage, FPR budget and a separate real TRAIN state guard.
Proposed pilot config (inert) lives in xgb-pilot.json. Use the AI candidate's
classification_metrics_batched on untouched Validation, macro F1 first, per-class
recall/precision/F1, confusion, FPR Normal and latency. No Test. Secure export
requires schema/version, approved lineage, class order, model and state pins.
