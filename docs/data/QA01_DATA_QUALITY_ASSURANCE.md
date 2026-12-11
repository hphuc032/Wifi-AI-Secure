# QA-01 — DATA Pipeline Quality Assurance

## Executive summary

Base commit: `023ee0e` (`origin/develop`, merge of DATA-12 in PR #20). Tested code and test HEAD: `22b8588`. QA-01 status: **PASS**. Zenodo v1 remains **EXPERIMENTAL**. G1 and G2 remain **BLOCKED**.

## Regression and end-to-end tests

| Check | Result | Evidence |
|---|---|---|
| Baseline Python 3.11.18 | PASS | 244 collected, 244 passed, 0 skipped, 19.27 s |
| Baseline Python 3.14.2 | PASS | 244 collected, 244 passed, 0 skipped, 18.55 s |
| Final Python 3.11.18 | PASS | 257 collected, 257 passed, 0 skipped, 23.97 s |
| Final Python 3.14.2 | PASS | 257 collected, 257 passed, 0 skipped, 23.31 s |
| Test order | PASS | All 257 collected node IDs ran in reverse order on Python 3.11.18, 21.50 s |
| Static and environment checks | PASS | Both runtimes passed `compileall` and `pip check`. Git passed `diff --check`. |
| Synthetic CSV and PKL E2E | PASS | All stages through publication, row count/order/label/provenance checks, no fitting during transformation and synthetic official Train-only check |
| Reproducibility | PASS | Byte parity at chunk sizes 1, 16, 256, 1024 and 4096. A repeated PKL run with the same config matched the stable manifest bytes. |
| Fault injection and recovery | PASS | Source deletion/edit, header mismatch, short/long CSV rows, truncated PKL, invalid PKL label, first/middle/last batch, output OSError after the first row, existing output, modified DATA-06 manifest, wrong state and mapping checksums |
| Source integrity | PASS | Synthetic source hashes preserved except for explicit fault injection. Zenodo PKL hashes match the saved inventory for all 39 files. |
| Full 39 PKL | PASS | See real-data evidence below |
| Performance and memory | MEASURED | See measurements below |

The DATA regression covers inventory and profiling, restricted numeric pickle, CSV and PKL loaders, cleaning, feature schema and mapping, partition validation and leakage checks, preprocessing and state reload, inference validation, and DATA-12 orchestration. The existing data audit and release tests also cover artifact packaging and synthetic leakage cases. The test data use temporary directories, plus an environment-provided real-data root for the Zenodo smoke test. A reverse collection run checked for order dependence.

Hash comparisons cover inventory, profile, processed JSONL and quality report in the output, and mapping and fitted state as manifest inputs. A chunk-size change affects the configuration and content fingerprints and stable manifest bytes. Data identity and output hashes were identical across chunk sizes for the corresponding fixtures. `run.json` has the timestamp and runtime and is outside the stable content fingerprint. The stage artifact hashes were independently recomputed in the PKL suite. Dataset edits/additions/deletions/renames and schema/state/policy changes have separate fingerprint assertions.

Batch failures close the loader and roll back the published row count. The written rows and staging directories are removed, while failure manifests preserve the stage and details. Tests restore the injected state and run again to a fresh destination. Existing output is verified after a conflicting run.

## Bug fixed

**P1 — DATA-12 could publish inconsistent configuration evidence.** The pipeline hashed live configuration artifacts at startup, opened live files again at their processing stages, then checked the live bytes again at validation. An edit restored before validation could leave a successful manifest with different SHA-256 values for the schema. `test_schema_checksum_matches_bytes_used_during_transient_edit` failed on the baseline for this exact mismatch and passed with the fix. The fix snapshots schema, mapping, fitted state and the DATA-06 manifest before processing, hashes the copies and reads those same copies. Validation still checks the original files against the captured hashes. The official Train-only state reference is checked against the original manifest location, and the Train metadata are checked using the private state copy. No public API or artifact schema changed.

## Zenodo v1

Dataset identifier: `doi:10.5281/zenodo.17406710`, v1. There are 39 PKLs totaling 1,871,169,976 bytes, plus the INFO PDF. All 39 PKL SHA-256 values and sizes matched the saved inventory in 1.59 s. The SHA-256 of the compact JSON list of sorted `[relative_path, sha256, size_bytes]` entries is `909400b36c659848d468176effb517c8d1802fe803c521440aed17ee47044ab0`. The feature mapping SHA-256 is `eb5f6d9095ab56f5c6a8308bd27c42b60727ad2e028238b2a63814ee0459ad6c`.

| Block size | Files | Blocks | Row occurrences |
|---:|---:|---:|---:|
| 50 | 13 | 85,427 | 4,271,350 |
| 100 | 13 | 42,707 | 4,270,700 |
| 200 | 13 | 21,347 | 4,269,400 |
| Total | 39 | 149,481 | 12,811,450 |

The fresh restricted inventory took approximately five minutes and matched the saved per-file path, SHA-256, size, shape, row count and errors. It decoded all 39 PKLs and reported 0 errors. The normalized comparison SHA-256 is `bba22ef6ae97cffe472e70d213ebbe947efcd213bd654059e2d9f05541e3f0f9`. Row occurrences across the three overlapping views must be counted by view for analysis.

The full PKL profiling pass took 431.45 s. Each view matched the saved file, block and row counts, with 14 labels per view and identical label frequencies per block and per row. The canonical comparison SHA-256 is `656141bedce3cb9d5faca34e1d021b4fb96c2979b9e2bd7f26e106b887577451`.

The full overlap scan took 349.32 s. Its three view summaries and three cross-view comparisons matched the stored provenance report (comparison SHA-256 `aecb15842e77f8c8293564ba7d84012a36cb683a23ad353806e4e044f2d011dc`). Every checked adjacent block pair within each view matched the half stride. The scan found 68,963 full feature-sequence matches for the 50-row view against each larger view, and 42,707 for the 100-row view against the 200-row view. Matches with different labels occurred in all three comparisons.

The DATA-12 technical runs use the committed EXPERIMENTAL fitted state, chunk size 4096, and separate runs for the three incompatible block sizes. Each run captures the input files in a private snapshot, checks the original files before publishing, and computes its JSONL checksum. Outputs were written to disposable scratch directories.

| Block size | PKLs | Rows written | Rejected | Elapsed s | JSONL SHA-256 |
|---:|---:|---:|---:|---:|---|
| 50 | 13 | 4,271,350 | 0 | 786.84 | `661e2fe8c73634141a57f6d7644c1694323135ba449568b0220f102833db39e1` |
| 100 | 13 | 4,270,700 | 0 | 773.35 | `683d04880501adbf1c08c4d8c77489c6ebcfbfbd068894abd81d555e237a9c78` |
| 200 | 13 | 4,269,400 | 0 | 765.24 | `f61a492068b80ddcdadc6edcc75188429c6be602e128435e648017baf917b98c` |

All three runs returned `SUCCESS`. In total the runs read and wrote 12,811,450 row occurrences, with 0 rejected. The measured durations include profiling and output hashing and overlap in wall time because the runs executed concurrently.

## Performance

Windows x64, Intel family 6 model 154, Python 3.14.2. One fresh process per case. The synthetic input uses 16 numeric features `(i + j) mod 257` and label `i mod 2`, UTF-8 CSV, and a separate 257-row synthetic fit. Each fit was outside the measured E2E operation. The data have low cardinality and repeated rows. The throughput columns measure rows per second based on inclusive wall time. Preprocessing is the fitted transform inside the inference measurement. Peak memory is process peak working set. Shared host and filesystem activity can affect timing. There was no agreed performance acceptance threshold.

| Rows | Chunk | Inventory r/s | Profile r/s | Loader r/s | Cleaning r/s | Preprocessing r/s | Inference r/s | E2E s | Peak MiB | JSONL bytes |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10000 | 256 | 354926 | 12123 | 289549 | 34193 | 62305 | 57641 | 1.551 | 29.9 | 2490771 |
| 10000 | 1024 | 376980 | 23087 | 286999 | 36683 | 62101 | 57728 | 1.161 | 33.1 | 2490771 |
| 10000 | 4096 | 436057 | 31833 | 255070 | 35928 | 63035 | 58659 | 1.025 | 46.7 | 2490771 |
| 100000 | 256 | 809295 | 10953 | 266448 | 29102 | 56235 | 51888 | 16.499 | 29.4 | 25004061 |
| 100000 | 1024 | 750626 | 24533 | 259959 | 29668 | 56162 | 51961 | 11.29 | 33.6 | 25004061 |
| 100000 | 4096 | 770268 | 34304 | 261667 | 30010 | 55059 | 50860 | 10.139 | 47.6 | 25004061 |
| 500000 | 256 | 850500 | 11885 | 243225 | 25753 | 50663 | 46766 | 82.66 | 29.9 | 125464453 |
| 500000 | 1024 | 753578 | 18034 | 253026 | 29712 | 55960 | 51651 | 63.671 | 33.5 | 125464453 |
| 500000 | 4096 | 831964 | 30214 | 248897 | 29310 | 53429 | 49399 | 53.461 | 48.7 | 125464453 |

Profiling accounted for the largest measured stage time at 500,000 rows with chunk 256. Increasing to chunk 4096 reduced E2E time from 82.660 to 53.461 s and raised peak working set from 29.9 to 48.7 MiB. The separate 257-row fit ran at 39,002–46,074 rows/s. Each input size had one JSONL SHA-256 across all three chunks.
- 10000 rows — `323bb3e0ce2b8e12baa095d753d7807ef4b596af9fbfdb5422e8ad530530bf59`.
- 100000 rows — `3519d0ee1b2cd17da2318c1d9763a16f4606274bb410998bc688e0f62ca3c22f`.
- 500000 rows — `24da53a03aa60a56379af2348268b25c3313f05d36ea8908ff8e255b26a4fc9d`.

## Limitations and gates

- Raw AWID3 CSV was unavailable in the local project and dataset directories. Header and lineage verification for the reported 58-file source remains unverified.
- **G1 BLOCKED** pending confirmation of original AWID3 fields and feature semantics.
- **G2 BLOCKED** pending verified capture/session/source sequence lineage, an independent official split and leakage checks on that split. The released views include overlapping rows, and the technical runs use the EXPERIMENTAL preprocessing state.
