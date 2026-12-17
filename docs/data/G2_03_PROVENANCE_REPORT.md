# Provenance Deauth

2026-12-14 · BLOCKED · e00119e · [Evidence and reproduction](DATA_G2_AUDIT_REPORT.md)

Both runs verified all 39 PKL hashes against inventory and handoff. Three files were decoded using the numeric-only reader. B=50/100/200 produced 4,559/2,279/1,139 blocks. All 7,974 adjacent comparisons and the 114,000-row cross-view comparison matched. The output lineage.jsonl SHA-256 was f1638bb08c4f200abb65f4dc2c00e441e07fa97efe1ebe8255174bdf720e0018 on both runs.

Each key combines PKL digest, size and zero-based index. Each evidence reference points to a one-based line of the pinned blocks.jsonl. Derived offsets start at zero. Original CSV file, digest, start/end, timestamps, capture, session and sequence remain null. Verified captures, sessions and source sequences each total zero. Block-to-source coverage is 0/7,977. Require authenticated export logs linking logical rows to frame ranges, capture and session boundaries. Frame counters and epoch alone cannot supply those identities.
