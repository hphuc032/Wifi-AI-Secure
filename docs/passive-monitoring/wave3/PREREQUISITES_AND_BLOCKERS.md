# Evidence requests and privacy review

| ID and state | Responsible party | Smallest useful next delivery |
|---|---|---|
| G01 BLOCKED | Hoàng Phúc + all owners | Meet G4 or record an explicit reviewed sequencing amendment. [Earlier register](../../app/wave1/BLOCKER_REGISTER.md) remains controlling. |
| P01 NOT AUTHORIZED | Project Owner and named custodian | Sign scope and satisfy checklist below. |
| H01/H02 BLOCKED | Tiến Đạt, Hoàng Phúc and custodian | Complete [separate profiles](HARDWARE_READINESS_MATRIX.md), receive-only assurance and visibility limitations. |
| D01/D02 UNKNOWN | DATA | Approve source reconstruction plan or exclude unsupported layouts. Keep conditional flags on hold. |
| A01/A02 BLOCKED | APP | Verify bounded queue, cancellation, expiry, denied paths, cleanup and separation using offline fixtures. Supply reviewed O1–O8 results, including zero downstream calls on denial. |
| Model identity BLOCKED | Quốc Đạt | Supply the authorized private awid3-xgb-app-private.zip via controlled storage. Both xgb-binary/ and xgb-multiclass/ require manifest.json, model.ubj, state.json, reference.json, report.json and SHA256SUMS. Include top-level AWID3_VALIDATION.md. Expected archive SHA-256 da8790a36b5d83b8cbb2d0863b24c39ca78bdde0b6939fec9b4172cf824442d9. |
| APP parity BLOCKED | Tiến Đạt + DATA + AI | Approve comparison scope, oracle independence, exact tolerance and coverage. Verify both task bindings before integration. |
| M01 BLOCKED | Quốc Đạt and Hoàng Phúc | Approve support, drift, uncertainty and alert budgets before evaluation. No permission to score new traffic. |

AI M01 plan SHA-256 1fa337bf1ba34178a7798aac0deaea482af6a42a709d2ec2bc0b5fa1bfea1129. Require disjoint capture groups and independently assigned truth. Compare TRAIN quantiles and numeric tails, pair and flag frequencies, unseen pairs and ambiguous tuple support. The 32 known pairs and extrema cannot replace full distributions. Require minimum independent sessions and class coverage per profile. Predefine Normal FPR and false alerts per hour, confidence intervals, abstention and stop rules. No default threshold. Model confidence and historical Validation do not establish transfer.

## Privacy and security | NOT AUTHORIZED

Every box requires a named reviewer, date and sanitized evidence reference. Unchecked means no observation. No live process exists in this package.

- [ ] Prove ownership or written permission for the exact environment, participants, operator, approved device, purpose, allowed fields, start, expiry and revocation contact.
- [ ] Exclude bystanders before admission. If isolation cannot be assured, decline the session.
- [ ] Verify no transmit or injection capability, no automatic start, no credentials, communications content, addresses, network names, device identifiers or public raw captures.
- [ ] Restrict access to named local operators with least privilege. No external transfer, remote telemetry, shared log sinks or automatic backup.
- [ ] Approve a retention deadline and deletion responsibility before admission. Default to transient bounded memory, no raw files or replay staging. Keep only explicitly permitted sanitized aggregates.
- [ ] Use synthetic sentinels to check logs, crash output, UI, temporary storage and database sidecars. Require zero leakage on success, failure, cancellation and restart.
- [ ] Audit grant reference, software hashes, operator role, interval, aggregate rejects, stop reason and deletion receipt. Restrict audit access and expiry.
- [ ] Demonstrate revocation and shutdown. On incident stop immediately, isolate the session, notify custodian, dispose of temporary material under the agreed incident policy and verify cleanup before reconsideration.
