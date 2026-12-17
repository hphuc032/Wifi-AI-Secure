# AI handoff

2026-12-14 · BLOCKED · e00119e · [Evidence and reproduction](DATA_G2_AUDIT_REPORT.md)

Release ID, official checksums and training authorization are absent. The assessed scope is Deauth only. SQL Injection is excluded pending complete source verification. No release directory was published.

g2_release.verify_files checks a separately pinned SHA-256 index against the closed nine-file artifact set. check_split separately requires a validated split, populated partitions, nine PASS results and TRAIN_ONLY metadata. File integrity alone cannot certify content. Before publication, revalidate provenance, reproduce the assignments against source blocks, load the fitted state with the approved mapping, and bind the release ID, tool commit, schema and model input order to the signed dataset manifest. See [AI handoff](DATA_HANDOFF_TO_AI.md).
