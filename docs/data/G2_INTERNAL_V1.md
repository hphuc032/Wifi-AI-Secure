# G2 internal evidence V1 · PR #35 companion

Applies to the 745-file AWID3 snapshot in G2_INTERNAL_V1.json. Recompute snapshot_id as SHA-256 of compact sorted-key UTF-8 JSON of identities (no BOM, LF or ASCII escaping). Extracted inventory uses lexicographically sorted [path, bytes, sha256] arrays. The CSV manifest digest refers to the shareable G2-FINAL-HANDOFF copy, not the private Phase 2 extension. The provisional header digest covers the case-sensitive ordered list of 254 column names using the same JSON convention. Label index 253. Do not infer PKL axes.

Policy relayed by Quốc Đạt for Hoàng Phúc on 2026-12-15. Temporarily quarantine exact SDDP (43,456), Kr00K (5,630) and empty Label (310 including four blank records). Retain RogueAP. No normalization. 36,913,503 candidates only. Technical inventory PASS, publisher attestation unverified, G2-01 internal review pending. No gate authorization.

Deauth probe (first 256 rows × 33 files) found 6,074 repeat feature tuples and 5,356 repeat epochs beyond first occurrences. T01–14 remain 9 partial, 5 unresolved. Matching NOT_RUN. Of 732 adjacent export boundaries, 38 epochs decrease. At all 38 one epoch is integral and the positive relative-time difference agrees with the right-hand delta field. Representation differences are plausible. Zero verified independent groups.

G2-02/03 BLOCKED. G2-04 through G2-07 NOT_RUN. All nine checks blocked. No official fit, release or inference. See G2-INTERNAL-ACCEPTANCE-V1 for private reproduction and decisions. The offline validator checks pinned metadata only.

    python -m src.data.g2_internal
    python -m pytest tests/data/test_g2_internal.py -q
