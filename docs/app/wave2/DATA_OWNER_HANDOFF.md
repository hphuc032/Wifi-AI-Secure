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

## APP contribution to WAVE2 FINAL ACCEPTANCE HANDOFF

Use this checklist as the APP index in the shared package. Baseline PR #42
`7f5b57bdbd43c022b46286b9f9581cab1f0def12` plus the pending documentation
diff. Include the four documents below and this index once. Attach the
reviewed revision and decisions in the shared package after owner review.

- TESTED historically by APP. Use [OFFLINE_TEST_REPORT.md](OFFLINE_TEST_REPORT.md)
  for commands, environment, results and warnings. `3920a12` identifies the
  working HEAD at reporting time. It contains only Wave 1 documentation changes.
- OWNER-REPORTED by AI at local `bc95223`. Independent parity awaits M01.
- SPECIFIED decision gates and fixtures O1–O8 including O3a–O3g. Adapter
  execution NOT RUN. Review A01/A02 before any integration claim.
- Request DATA decisions on D01/D02 and joint AI review. Project Owner
  retains Feature Mapping Acceptance and Wave 3 decisions. Neither follows
  automatically from an individual offline ACCEPT.

### SHA-256 inventory

Hashes cover the exact UTF-8 LF file bytes in this review snapshot. Compare
before any checkout conversion or packaging. CRLF changes the digest.
Record this index's own digest externally in the shared inventory to avoid
self-reference. Recompute after edits. Hashes alone grant no approval.

| File | SHA-256 |
|---|---|
| OFFLINE_TEST_REPORT.md | `7E22D4801C457B2CD094C244015BF61F9BD968F21ABB4065174172A2940BED75` |
| PASSIVE_ADAPTER_INTERFACE.md | `E146C5AB4C07E8E24E64EF197F3A90AF3E5DF69D25EB8F7ED028644DD753EDB4` |
| PREPARED71_EVIDENCE.md | `E9E5D276ACDAFC0B901C3223E57B91B1E747F9C5723C5304AD2D12D292694F1E` |
| RAW9_VALIDATION.md | `8BAC55E8B0D9229B8840FFAABE8BED887EC969D672B2B44AB3A5CCB3DB22FECC` |

From the repository root in PowerShell, record both HEAD and working changes.

```powershell
git rev-parse HEAD
git status --short
git diff --check
Get-ChildItem docs/app/wave2/*.md | Get-FileHash -Algorithm SHA256 | Format-List Path, Hash
```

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
