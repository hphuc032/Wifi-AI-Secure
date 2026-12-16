# Wave 1 blocker register

Status as of 2026-12-16. **Passive WiFi Monitoring DISABLED.** All items
below remain open. P0 blocks the indicated activity. P1 blocks acceptance
of evidence or downstream work. No item changes a project gate.

| ID | Priority and status | Risk and affected activity | Owner | Evidence needed for closure |
|---|---|---|---|---|
| G01 | P0 BLOCKED | Project matrix defers PCAP/live capture until after G4. Premature implementation would change the agreed sequence. | Project lead + all owners | G4 prerequisite met or explicit reviewed roadmap amendment. No unilateral exception. |
| H01 | P0 BLOCKED | Only managed mode reported for the tested RZ616 Windows stack. Raw header availability is unproven. | APP | A different qualified lab setup or new evidence for a changed stack. Keep the original negative observation in the record. T02/T07. |
| H02 | P0 NOT VERIFIED | Firmware behavior, radio isolation, frame delivery and channel coverage could invalidate passive scope. | APP + lab custodian | Signed [setup evidence](HARDWARE_COMPATIBILITY.md), receive-only assurance, no scope drift and documented visibility limits. T07. |
| P01 | P0 BLOCKED | No passive collection authorization, named lab custodian or retention decision supplied. Third-party exposure possible. | Project lead + custodian | Scoped written approval, participants and isolation, expiry, revocation, incident plan, permitted evidence. T01/T09. |
| D01 | P0 BLOCKED | Original length basis and Duration/ID interpretation may differ across exporters. | Hoàng Phúc (DATA) | Approved wrapper/FCS, length and subtype rules plus paired evidence. T03/T06. |
| D02 | P0 BLOCKED | Frame-family applicability, flag aliases and reserved values can yield plausible but invalid rows. | DATA + Tiến Đạt (APP) | Reviewed nine-field [matrix](FEATURE_COMPATIBILITY_MATRIX.csv), extractor versions, missingness policy and supported strata. T03/T04/T06. |
| A01 | P1 NOT VERIFIED | Queue overflow, parser faults or residual data could invalidate evidence and expose observations. | APP | Measured bounded resource behavior, privacy checks and handle cleanup. T08/T09 before lab admission. |
| A02 | P1 NOT VERIFIED | New collection could contaminate replay history or destabilize the demo. | APP | Independent failure domain and unchanged replay regression. T10 before integration. |
| M01 | P0 BLOCKED | Replay parity gives no evidence for inference on newly observed inputs. Distribution shift and permissions remain unresolved. | Quốc Đạt (AI) + DATA | Approved comparison procedure before T06, then written semantic acceptance, separate model suitability review and explicit inference rights before any prediction. |

### Review order

Resolve G01 and identify the P01 decision maker first. APP can collect
sanitized existing capability records while DATA and AI review the paper
contract. Hardware eligibility, privacy controls and all prerequisite
[tests](TEST_STRATEGY.md) must be reviewed before any lab observation.
Reopen affected items on any change of device, driver, decoder, approval or
contract version. Closure requires a dated decision, owner and evidence
reference. No passage of time or successful offline demo closes an item.

G2/G3/G4 remain BLOCKED. G5 remains NOT READY. Official inference remains DISABLED.
