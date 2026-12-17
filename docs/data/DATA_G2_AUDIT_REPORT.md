# G2 evidence review

2026-12-14 · **G2 BLOCKED** · develop d85bca8 · pilot ce7f88b · reviewed code e00119e · CPython 3.11.18 · g2-review-1

- [G2_02_RECONSTRUCTION_REPORT](G2_02_RECONSTRUCTION_REPORT.md)
- [G2_03_PROVENANCE_REPORT](G2_03_PROVENANCE_REPORT.md)
- [G2_04_SPLIT_REPORT](G2_04_SPLIT_REPORT.md)
- [G2_05_LEAKAGE_AUDIT_REPORT](G2_05_LEAKAGE_AUDIT_REPORT.md)
- [G2_06_PREPROCESSING_REPORT](G2_06_PREPROCESSING_REPORT.md)
- [G2_07_RELEASE_REPORT](G2_07_RELEASE_REPORT.md)

## Reproduction

Set G2_HANDOFF to the pinned ZIP and WIFI_ZENODO_ROOT to the extracted v1 directory. Choose a new scratch destination. Use the original LF bytes of the pinned mapping.

```powershell
python -m src.data.g2_review --handoff $env:G2_HANDOFF --pkl-root $env:WIFI_ZENODO_ROOT --out ./g2-scratch
python -m pytest tests/data -v
python -m compileall -q src/data tests/data
python -m pip check
```

294 passed, 0 failed, 0 skipped in 19.33 s. Compile and package checks passed. Real PKL checks ran twice. CSV integration requires original inputs and the four pinned metadata files described in G2-01. The raw CSV regression here used synthetic fixtures.

## Audit evidence

[Machine report](../../data/processed/awid3_feature_fusion/provenance_audit.json) records the pilot separately from the existing Zenodo-wide split. Every row inherits timestamp 2026-12-14T12:33:37.024423+00:00, tool g2-review-1, threshold zero violations, input fingerprint 5874c6f0c8fa6e6f22bb4cacc5bf0f3e59afc71a9485985034e2ab901a7aa9be and references split_manifest.json and split_leakage_report.json. Findings are null for each check because there are no admissible partitions.

| Check | Status | Method |
|---|---|---|
| block_identity | BLOCKED | Compare release block keys across partitions |
| exact_rows | BLOCKED | Compare canonical row hashes across partitions |
| exact_sequences | BLOCKED | Compare full and feature-only sequences |
| overlapping_sequences | BLOCKED | Compare known edges and ordered overlaps of at least 25 rows |
| group_integrity | BLOCKED | Check capture/session/sequence and component isolation |
| conflicting_labels | BLOCKED | Compare labels for identical feature content |
| cross_configuration | BLOCKED | Check linked views across partitions |
| required_provenance | BLOCKED | Require evidence-backed source identifiers and coordinates |
| unknown_lineage | BLOCKED | Reject unresolved source relationships |
