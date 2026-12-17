# Reconstruction Deauth

2026-12-14 · BLOCKED · e00119e · [Evidence and reproduction](DATA_G2_AUDIT_REPORT.md)

Handoff ce7f88b, SHA-256 ZIP 7efbcfd181ea8bac1a6eafe6162343ac826a1872f33beed782291dfbf88986e0. Verified OUTPUT_SHA256SUMS.txt including report.json (e38f389d33e83f04a88c6a078a6cbba6ac058d885052046f9c6c0a448793c263) and blocks.jsonl (0d1c56c57a2af6e2c90099ef7a538eae8e7a06773a52f722118d929d8ee96e06). SOURCE_VERIFICATION.json reports 58/58 CSV copies, 33 Deauth files, 1,626,469 records and zero malformed. SOURCE_CHECKSUMS.txt pins AWID3_Dataset_CSV.zip to 377943132dcdf89c501e84c6bfe20d62a2bee80e0f1bd6cc80a705d4eccb56df. These are handoff claims. The original CSV and records.jsonl.gz were unavailable locally.

The repository, project, download directories and indexed AWID3 filenames on the local drives yielded no identifiable producer serializer, sampled row ledger, capture export log or AWID3 capture. The adjacent tcphandshake.pcapng has no documented AWID3 link. [Zenodo v1](https://zenodo.org/records/17406710) distributes preprocessed data. Local INFO.pdf SHA-256 89829f591c4272b406fb34162b1325ce3bde044d519b20ac33328299725d22be. These sources establish package identity with high confidence. They do not establish the producer recipe.

| Producer rule | Status | Evidence still required |
|---|---|---|
| Header and axis_order | PARTIALLY_VERIFIED | 254 CSV fields reported, 16 output features observed. Need ordered serialization map. |
| author_parser | UNVERIFIED | Producer parser, dialect, decoding and discard policy |
| missing_tokens, multi_value, encoding | UNVERIFIED | Token tables, precedence, expansion and unseen categories |
| conversion_dtype, transform | UNVERIFIED | Intermediate types, rounding, transformation and scaling parameters |
| min_max_clipping, constant_policy | UNVERIFIED | Fit population, extrema, caps and zero ranges |
| sampling_order, tie_break | UNVERIFIED | Selected logical IDs in order, RNG and tie resolution |
| window_boundaries, tail | PARTIALLY_VERIFIED | Derived extents verified. Need reset, concatenation and dropped/padded rows |
| stride | VERIFIED | Observed B/2 across this pilot only |
| label_propagation_rules | UNVERIFIED | Per-record mapping and mixed-window priority |

Matching NOT_RUN. Exact, partial, no-match, feature and label mismatch counts are null. All 7,977 block origins remain unresolved. g2_matching.csv_batches preserves one-based logical CSV indices on a checksummed disk snapshot. compare_position consumes candidate vectors already projected by a separately verified producer and compares all 16 finite axes exactly. Equal best candidates remain ambiguous. A label disagreement is reported separately. block_positions only addresses derived rows. These primitives cannot authorize a producer configuration.

An alternative to obtaining the original implementation is an independently authenticated ordered export containing source file SHA, logical index, selected sequence position, ordered vector, transformation version and propagated labels per window. Require the corresponding source CSV, deterministic transformation specification and independent replay against every PKL scalar and boundary. A golden sample alone cannot attest the rest of the sequence.
