# Owner decision | NOT READY

Proposed minimum for operational entry. No single check overrides another. Treat absent evidence as an open condition. The [test plan](WAVE3_TEST_PLAN.md) describes future checks, not prerequisites already passed.

| # | Criterion | Status | Evidence needed to close |
|---|---|---|---|
| 1 | Independent APP evidence | CONDITIONAL | [Numeric match](AI_APP_INDEPENDENT_VERIFICATION.md) established. Approve oracle, tolerance, scope and independent review. |
| 2 | Original preprocessing | VERIFIED | Pinned state and exact synthetic parity only. Recheck on identity change. |
| 3 | Model checksums | BLOCKED | Both private manifests, UBJs, state bindings and fingerprints. |
| 4 | Fail-closed adapter | NOT RUN | O1–O8 including truncation and digest conflicts with no side effects. |
| 5 | Feature applicability | CONDITIONAL | Sign eligible types, roles, directions and exclusions per [matrix](FEATURE_MAPPING_FINAL_STATUS.md). |
| 6 | Length and Duration handling | UNKNOWN | DATA-approved paired exporter review and explicit HOLD policy for unresolved inputs. |
| 7 | Hardware inventory | BLOCKED | Complete each candidate profile or explicitly exclude that device. |
| 8 | Privacy and authorization | NOT AUTHORIZED | G01 sequencing decision and [signed controls](PREREQUISITES_AND_BLOCKERS.md). |
| 9 | Plan and recovery procedures | VERIFIED | Written plan exists. Actual recovery exercises remain NOT RUN. |
| 10 | Joint agreement | NOT AUTHORIZED | Dated owner decisions on the same revisions and allowed stages. |

Recommended next scope is document review, private artifact verification and approved synthetic negative testing only. No equipment changes or monitoring. If the owners choose a narrower inventory-only phase, record the exclusion of every later stage explicitly. Do not infer authority from this suggestion. Semantic acceptance, model suitability and live operation require distinct decisions.
