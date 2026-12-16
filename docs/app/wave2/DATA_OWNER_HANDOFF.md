# Wave 2 handoff to Hoàng Phúc | APP owner Tiến Đạt

**Decision requested jointly from DATA and AI.** Offline fixture work is
authorized. Semantic compatibility remains **NOT VERIFIED** until DATA
acceptance. Independent APP verification of frozen parity remains BLOCKED.
This checklist records requests for review. No additional owner sign-off
or external delivery is claimed.

| Review | Evidence to return | Status |
|---|---|---|
| Hoàng Phúc · DATA D01/D02 | [Nine fields](RAW9_VALIDATION.md), eligible families, length and Duration/ID conventions, flag presence, exporter versions, fixture hashes, paired ordinals, coverage and exclusions | BLOCKED |
| Quốc Đạt · AI M01 | [Frozen projection](PREPARED71_EVIDENCE.md), trusted state and mapping hashes, Train linkage, independent expected rows, numeric tolerance, approved offline invocation | BLOCKED |
| DATA + AI | Record both decisions against the same fixture, contract, state, procedure and allowed scope. Resolve any disagreement before execution. | BLOCKED |
| Tiến Đạt · APP A01/A02 | [Interface](PASSIVE_ADAPTER_INTERFACE.md) and [evidence](OFFLINE_TEST_REPORT.md). Review outstanding O1–O8, failure isolation and cleanup. | Partial evidence only |

## Review checklist

- [ ] Obtain the [AI Owner report](OFFLINE_TEST_REPORT.md) and reviewable
      source. Confirm the seven CONDITIONAL and two UNKNOWN assignments
      field by field with DATA. Require explicit O3a truncation evidence.

- [ ] Confirm scope and revocation contact. Record reviewer, date, decision,
      immutable revision, evidence references and expiry for each approval.
- [ ] Resolve [Wave 1 blockers](../wave1/BLOCKER_REGISTER.md) relevant to the
      offline procedure. Keep hardware, collection and roadmap decisions separate.
- [ ] Verify all nine field comparisons and all 71 projected positions against
      independently reviewed fixtures. Reject incomplete coverage or unexplained drift.
- [ ] Review aggregate evidence, resource failures, cleanup and unchanged replay.
      Invalidate affected results on any change of input, policy or state.
- [ ] Record a scoped offline decision. Do not promote it to capture or inference rights.

## Hardware evidence stays profile-specific

| Owner | Profile | Evidence boundary |
|---|---|---|
| Tiến Đạt (APP) | MediaTek RZ616 Wi-Fi 6E, tested Windows configuration | [Npcap WlanHelper reported managed only](../wave1/HARDWARE_COMPATIBILITY.md). Raw monitor-mode capture BLOCKED on that configuration. |
| Hoàng Phúc (DATA) | Killer AX1650i | NOT VERIFIED. Request separate OS, driver, provider, supported modes and link-format evidence. No capability inferred from the APP machine. |

Neither profile gains hardware qualification from offline synthetic cases.
No hardware purchase or radio operation is authorized. [Project sequencing](../../PARALLEL_WORK_MATRIX.md)
remains unchanged. G2/G3/G4 BLOCKED, G5 NOT READY, official inference DISABLED.
