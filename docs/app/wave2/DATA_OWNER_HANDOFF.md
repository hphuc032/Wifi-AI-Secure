# Wave 2 handoff to Hoàng Phúc | APP owner Tiến Đạt

**Documentation closeout for offline work only. Joint acceptance pending.**
**Wave 3: NOT APPROVED.** Hardware validation and live capture remain unauthorized. Feature
mapping still requires DATA acceptance. Semantic compatibility is **NOT VERIFIED**.
Independent APP transform parity remains BLOCKED pending an agreed procedure,
tolerance and execution approval. No new security permissions follow from closeout.

| Review | Evidence to return | Status |
|---|---|---|
| Hoàng Phúc · DATA D01 | `frame.len` semantics, original length basis and exporter accounting for Radiotap, FCS and padding | UNKNOWN · BLOCKED |
| Hoàng Phúc · DATA D02 | `wlan.duration` semantics, Duration/ID interpretation and PS-Poll association ID handling | UNKNOWN · BLOCKED |
| DATA + APP · separate mapping review | [Seven frame-control fields](RAW9_VALIDATION.md), type/subtype applicability, eligible families, flag presence, exporter versions, fixture hashes, paired ordinals, coverage and exclusions | CONDITIONAL |
| Quốc Đạt · AI M01 | [Frozen projection](PREPARED71_EVIDENCE.md), trusted state and mapping hashes, Train linkage, independent expected rows, numeric tolerance, approved offline invocation | BLOCKED |
| DATA + AI | Record both decisions against the same fixture, contract, state, procedure and allowed scope. Resolve any disagreement before execution. | BLOCKED |
| Tiến Đạt · APP A01/A02 | [Interface](PASSIVE_ADAPTER_INTERFACE.md) and [evidence](OFFLINE_TEST_REPORT.md). Review outstanding O1–O8, failure isolation and cleanup. | Partial evidence only |

## APP contribution to WAVE2 FINAL ACCEPTANCE HANDOFF

Use this index once with the four documents below. APP reviewed the nine
gates at local `5a64433791806a9f2bb55b089d2ebcfec8b6eb07`, which supersedes
the PR #42 snapshot `7f5b57b` referenced in the AI handoff.

All gates must pass before ACCEPT releases an immutable snapshot for approved
offline comparison only. No inference or persistence is authorized. HOLD
requires missing owner evidence to be supplied and all gates rechecked.
REJECT applies to invalid inputs and identity conflicts. Neither releases
Raw 9 or permits preprocessing. G01/H01/H02/P01 remain open for the project
lead, APP and lab custodian, including scope, privacy, retention and revocation.

- TESTED historically by APP. Use [OFFLINE_TEST_REPORT.md](OFFLINE_TEST_REPORT.md)
  for commands, environment, results and warnings. `3920a12` identifies the
  working HEAD at reporting time. It contains only Wave 1 documentation changes.
- OWNER-REPORTED by AI at `bc95223`, carried into reported closeout `d8e9d31`.
  Semantic compatibility **2 UNKNOWN, 7 CONDITIONAL**. The D01/D02 labels
  above follow the Wave 2 closeout. The Wave 1 register used an earlier grouping.
- SPECIFIED decision gates and fixtures O1–O8 including O3a–O3g.
  **Adapter runtime tests: NOT RUN.** Review A01/A02 before any integration claim.
- Request DATA decisions on D01/D02 and joint AI review. Project Owner
  retains Feature Mapping Acceptance and Wave 3 decisions. Neither follows
  automatically from an individual offline ACCEPT.

### Historical APP-reported independent offline verification at `5a64433`

| Check | Evidence |
|---|---|
| Ordered names | Raw 9/9 and Prepared 71/71 matched the APP definitions. |
| Oracle inventory | 65/65 fixture IDs in original order (`pair-00` through `pair-63`, then `repeat-05`). The decoded 65 × 71 oracle matched its C-order little-endian float64 digest. |
| Frozen state | Both task copies matched the original frozen-state SHA-256 below and their respective pinned Binary and Multiclass manifest bindings. |
| Metadata conflict | APP rejected 2/2 in-memory state digest conflicts, one per task. |
| AI transfer | Six files matched the supplied Git blob LF hashes after CRLF normalization. The original transferred bytes differed. The seventh file, `tests/ai/passive_monitoring/offline_wave2.py`, was unavailable. |

Frozen-state SHA-256 `19c6b235cf5f9a01f8983371e61a99f887d6810767fa2e86228572276def21d5`.

**APP transform execution: BLOCKED.** APP-produced Prepared71 rows: **0**.
APP independent numerical delta: **NOT MEASURED**. The oracle digest verifies
the reference only. DATA, AI and the Project Owner must confirm the scope,
state identity, procedure and tolerance before an APP comparison.

### SHA-256 inventory

Hashes cover the exact UTF-8 LF file bytes in this review snapshot. Compare
before any checkout conversion or packaging. CRLF changes the digest.
Record this index's own digest externally in the shared inventory to avoid
self-reference. Recompute after edits. Hashes alone grant no approval.

| File | SHA-256 |
|---|---|
| OFFLINE_TEST_REPORT.md | `F7ECC406C147463EEE4BC649350355F5C825722A1F3E2994B5774860D67438CA` |
| PASSIVE_ADAPTER_INTERFACE.md | `E146C5AB4C07E8E24E64EF197F3A90AF3E5DF69D25EB8F7ED028644DD753EDB4` |
| PREPARED71_EVIDENCE.md | `21DC18D58DFD7347EB55C81BD97FCB8A2BFC8DE9427C1BEC27875C9AE5B01A32` |
| RAW9_VALIDATION.md | `2345BF40EAE88A18FC662B0023067A256A4BE26423FFFFF1C911D86E505A58DE` |

From the repository root in PowerShell, record both HEAD and working changes.

```powershell
git rev-parse HEAD
git status --short
git diff --check
# Hash blob bytes even on a CRLF checkout. Check working changes separately.
python -c "import hashlib,subprocess,pathlib; print([(f.name,hashlib.sha256(subprocess.check_output(['git','show','HEAD:'+f.as_posix()])).hexdigest()) for f in pathlib.Path('docs/app/wave2').glob('*.md')])"
```

## Review checklist

- [x] Verify the later AI harness against the [private inventories](OFFLINE_TEST_REPORT.md).
- [ ] Review the procedure before APP execution.
      Confirm the seven CONDITIONAL and two UNKNOWN assignments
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

The RZ616 report concerns the available mode list. The Windows build,
Wi-Fi driver and firmware versions, Npcap version and installation options,
dated transcript and test date are unavailable. Preserve this as an owner
observation. Neither profile gains qualification from offline synthetic cases.
No hardware purchase or radio operation is authorized. [Project sequencing](../../PARALLEL_WORK_MATRIX.md)
remains unchanged. G2/G3/G4 BLOCKED, G5 NOT READY, official inference DISABLED.
