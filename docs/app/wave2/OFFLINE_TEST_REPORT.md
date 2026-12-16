# APP Wave 2 | Offline test evidence

Documentation alignment baseline `ca8dc04fd9a2b595900de145a7409307ddd3f004`
(Wave 1 merged via PR #41). Historical APP results predate this merge.

PR #42 review baseline `7f5b57bdbd43c022b46286b9f9581cab1f0def12`.
The [decision table](PASSIVE_ADAPTER_INTERFACE.md) is SPECIFIED. Its adapter
cases are NOT RUN. Historical commands below are for reproduction only.

## Historical APP checks | TESTED

When APP reported these checks, the working HEAD on
`feature/app-wave2-offline-feature-compatibility` was
`3920a1239add2680c4b3c965e6232d59686772cc`. That commit added only Wave 1
documentation above develop `7c9d32d2ca4c039799fec2e529439f5f1e630bc7`.
It contains no Wave 2 runtime test evidence. This report records the
historical APP commands, environment, results and warnings.

Windows, Python 3.11.9,
NumPy 2.4.6. Run from repository root with the DATA Git object available.

- Static comparison **PASS** for ordered names, Raw 9 and Prepared 71,
  against the pinned DATA model JSON. No semantic or fitted-state comparison.
- Numeric guard **PASS** for 59 synthetic invalid matrices. Five structural
  cases and six mutations for each of nine columns. The bounds-only dictionary
  deliberately lacks scaling parameters. Only rejection before scaling counts.
  The numeric seed is a test operand with no claimed frame semantics.
- [Existing isolation suite](../../../tests/api/test_awid3_isolation.py)
  **9 passed, 2 warnings in 2.86s**, exit 0. Covers denied approvals,
  restart refusal, DB separation, staging suppression and nested history
  features. Warnings concern deprecated OpenTelemetry logs and Starlette
  httpx TestClient. No private replay, full regression or UI verification.

```powershell
.\.venv-xgb\Scripts\python.exe -B -m pytest -p no:cacheprovider tests/api/test_awid3_isolation.py -q
@'
import csv, json, subprocess
import numpy as np
from src.api.m2_preflight import RAW, PREPARED, transform
ref = 'db035b5d5acb90d7e75bab8d648d23b3c065e94d:docs/data/awid3_csv_derived_v0_1_0/'
data = json.loads(subprocess.check_output(['git','show',ref+'AWID3_MODEL_FEATURE_CONTRACT_V1.json']))
with open('docs/app/wave1/FEATURE_COMPATIBILITY_MATRIX.csv', encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))
assert len(RAW)==9 and RAW==data['baseline_raw_order']==[r['feature'] for r in rows]
assert len(PREPARED)==71 and PREPARED==data['prepared_order']
bounds = [[int(x) for x in r['integer_domain'].split('..')] for r in rows]
state = {'spec': {'bounds': bounds}}
base = np.zeros((1,9), dtype='<f8')
base[0,0] = 1
cases = [base[:,:8], np.zeros((1,10)), base[:0], base.repeat(257,0), base.astype('f4')]
for i,(lo,hi) in enumerate(bounds):
    for v in (lo-1,hi+1,lo+0.5,np.nan,np.inf,-np.inf):
        row = base.copy()
        row[0,i] = v
        cases.append(row)
for case in cases:
    try:
        transform(case,state)
    except ValueError as exc:
        assert str(exc)=='raw domain'
    else:
        raise AssertionError('unexpected acceptance')
print(len(RAW),len(PREPARED),len(cases))
'@ | .\.venv-xgb\Scripts\python.exe -B -
```

The second command printed `9 71 59` and exited 0. Run without Python
optimization so assertions execute.

## AI Wave 2 | OWNER-REPORTED

Quốc Đạt reports local commit `bc952239c98610e1f25ade6273e1e572e846685c`.
The historical APP checkout lacked that object. The later private bundle
contains it as an ancestor of AI closeout. APP did not reproduce this run.

| Scope | AI Owner report |
|---|---|
| Frozen preprocessing, Binary and Multiclass manifests | PASS |
| Raw 9 → Prepared 71 positive cases | 65/65 PASS |
| Negative DATA transform cases | 97/97 PASS |
| Offline synthetic frame fixtures | 11/11 PASS |
| APP isolation | 9/9 PASS |
| Maximum numerical delta | 0.0 |
| Semantic classification | 7 CONDITIONAL, 2 UNKNOWN |

Do not sum these counts with historical APP checks or infer that the 11
fixtures cover O3a. Semantic compatibility remains **NOT VERIFIED** pending
DATA acceptance. See [required evidence](PREPARED71_EVIDENCE.md).

## Proposed offline cases only | NOT RUN

| ID | Fixture or perturbation | Required observation |
|---|---|---|
| O1 | Approved paired descriptors, explicit zeros, duplicate values at distinct ordinals | Exact ordered rows, no inferred values, no deduplication |
| O2 | Absent flag versus zero, null, masked cell, object, subclass, swapped names, duplicate column, wrong version | Reject before transform, schema drift stops run |
| O3 | Truncation, invalid integrity, inconsistent length, unknown wrapper, ambiguous Duration/ID, reserved pair | No row or projection, bounded reason only |
| O3a | Synthetic descriptor with caplen=24, original_length=100 and all nine fields apparently extractable | Reject as truncated before extraction. Zero rows, transforms, predictions or writes |
| O3b | Missing counts, caplen above original, byte-count discrepancy or truncation flag with equal counts | Reject. Equal verified counts without truncation permit only the next checks |
| O3c | Ethernet or USER0, then a separate WLAN record with equal counts but incomplete header | REJECT at gate 2 or 4 respectively |
| O3d | Ambiguous Radiotap length, FCS inclusion or padding versus complete metadata awaiting DATA accounting | REJECT malformed/ambiguous record. HOLD only the fully described pending convention |
| O3e | PS-Poll ID presented as duration, unresolved Duration/ID, non-applicable or absent flag | REJECT even with in-range numeric values |
| O3f | Client Prepared71, including correctly shaped data | REJECT at source gate before decoding |
| O3g | Otherwise valid fixture lacking mapping approval or independent state evidence, then a confirmed digest conflict | HOLD for pending evidence. REJECT the conflict on fresh evaluation |
| O4 | Expired approval, modified bytes, changed Train hash, wrong scope, stale oracle | Deny before use, no fallback |
| O5 | Approved frozen extrema, constants, out-of-Train-range values within domain, 1/255/256/257 rows | Match independent 71 columns, one transform per Raw batch, zero on oracle, final split 256+1 |
| O6 | Wrong pair bit, shifted flags, one missing reference, changed tolerance | Block acceptance and report aggregate mismatches |
| O7 | Queue bounds ±1, slow drain, crash, cancellation and restart | Loss accounted, comparison invalidated, no residue or auto-resume |
| O8 | Sensitive sentinel and simulated replay routing attempt | No log leakage, network, prediction, database writes or dashboard changes |

For every HOLD/REJECT assert zero Raw rows released, zero transform and
prediction calls, zero persistence and no fallback. O1 requires all nine
gates for ACCEPT. O1–O8 require the proposed adapter or owner evidence. No physical capture,
traffic generation, training, independent Test or inference was performed.

## DATA closeout check on 16 December 2026

The separate private WAVE2-INDEPENDENT-REPRODUCTION.zip measured
`3b7a0706334b8aa4169b4e5f6af03ad6c2ca03e65f8769234f1ac6554301d764`.
This is a local measurement without a separate publisher ZIP pin.
CRC passed. Both inventories matched the original bytes (11/11 outer
entries and 7/7 nested entries, overlapping). Git bundle verification
passed against the PR #40 base. All seven nested files including the
harness matched Git blobs at `d8e9d3102c68146edffbf5b35c52051038ad7e54`.

DATA rechecked the original state digest and ran transform_frozen at
the DATA revision above using Python 3.11.18 and NumPy 2.4.6. The checker
at `514e870d35d98ae1a3d7edced5be4ddd539dc9bc` read the packaged results
and state directly from ZIP members in memory instead of file paths.
Exit 0. All 65 synthetic rows matched byte for byte across 71 positions
(delta 0). Output SHA-256 in little-endian float64 C order was
`e07df10d5bf4ec4e041ebc684a7e0551940a71b1ce66016f536f0c0bc5a9bf95`.
The 96 reconstructed invalid matrices and one digest conflict were
rejected. This checks DATA arithmetic against supplied fixtures. It
does not establish an independent exporter oracle or APP execution.

TShark executable and independent source oracle were NOT AVAILABLE.
Eleven recorded frame results were inspected. Original AI runner,
dissector regeneration, adapter runtime and private APP E2E were NOT RUN.
The APP isolation module alone ran again on a clean archive of
`26a710ba882bfaa8f8f61dbcab691cc09614a3d8` with Python 3.11.18.
The command below returned 0 with 9 passes and 2 deprecation warnings.
Use a fresh temporary path outside the archive.

```powershell
python -B -m pytest -q -p no:cacheprovider tests/api/test_awid3_isolation.py --basetemp=../pr42tmp
```
