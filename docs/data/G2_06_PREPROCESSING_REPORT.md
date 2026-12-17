# TRAIN_ONLY preprocessing

2026-12-14 · BLOCKED · e00119e · [Evidence and reproduction](DATA_G2_AUDIT_REPORT.md)

No admissible Train partition. Official fit scope, fingerprint and state SHA are null. The existing experimental state is excluded. After approval, fit_train_state revalidates assignments and fits only Train. load_train_state checks the state SHA, mapping, scope, sample count and fingerprint. New synthetic Validation and Test checks forbid refitting and compare reloaded transforms under reversed input order. Production scaling, schema semantics and conversion parameters still require source evidence.
