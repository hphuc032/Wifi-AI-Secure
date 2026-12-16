# Verification strategy | No capture executed

Wave 1 checks documents and pinned contracts only. The tests below are
**proposed, NOT RUN**. Simulated results cannot qualify a radio. Hardware
checks and paired comparisons require [written scope](PRIVACY_AND_SECURITY.md)
and [project clearance](INTEGRATION_PLAN.md). No test directs generation
of Wi-Fi traffic. Use authored in-memory cases for negative paths.

| ID | Scenario and oracle | Required result | Owner |
|---|---|---|---|
| T01 | Missing, expired, revoked or mismatched approval. Simulate clock uncertainty and restart. | Zero source opens before approval. On revocation deny further rows, close handles, discard pending work and do not restart. | APP + custodian |
| T02 | Capability fixtures for managed-only RZ616, Ethernet presentation, unknown wrapper and unsupported revision. | All fail closed. No replacement with cached frames, synthetic rows or zero values. | APP |
| T03 | Synthetic headers with incomplete fields, inconsistent lengths, invalid offsets, non-applicable flags, absent versus present zero, ambiguous Duration/ID. | Reject the full invalid observation, increment one bounded reason and emit no sensitive content. | APP + DATA |
| T04 | Check 8/9/10 columns, swapped type/subtype, duplicate names, string values, float32, NaN, infinities, fractions, domain edges and one beyond each bound. | Accept only eligible exact ordered finite integral float64 rows. Preserve order and duplicates. In-range values still require applicability. | DATA + APP |
| T05 | Owner-reviewed synthetic projection examples. Cover extrema, constants, unclipped values, pair endpoints and flag order. | Raw transforms once, Prepared never twice. Exactly 71 positions, correct single active pair and five preserved flags. No fitting. Do not use real capture input. | DATA + AI |
| T06 | Future paired lab comparison with frozen exporter and independently reviewed expected values. | Follow the protocol below. Any unreviewed mismatch blocks that profile. | DATA + AI |
| T07 | Witness qualified equipment and compare capability, wrapper, FCS convention, channel and operating scope to the authorization. | Unsupported combinations remain blocked. No active operation, out-of-scope collection or uncontrolled transmissions. | Custodian + APP |
| T08 | Simulate 255/256/257 queued rows, byte ceiling ±1, stalled consumer, expiry, disconnect, decoder crash and shutdown with backlog. | No unbounded memory or disk spill. Verify FIFO order, counted losses, incomplete-window flag, stopped worker, freed handles and no recovery without authorization. | APP |
| T09 | Synthetic privacy canaries in rejected data and exceptions. Inspect logs, crash reports, browser state, temp files, SQLite and telemetry. | No canary, row, identifier or payload leaves the boundary. No capture-triggered inference, alert, HTTP call or event write. | APP + custodian |
| T10 | Existing authorized replay regression with passive mode disabled, failed and stopped. | Unchanged authentication, limits, event provenance, retry, rollback and dashboard totals. No mixing of replay and passive sources. | APP |

## Proposed T06 protocol

1. Before observation, DATA and AI sign off the exact extraction versions,
   reference method, frame families, coverage and minimum sample counts per
   stratum. Include applicability, missingness and loss limits. These counts
   and limits are open decisions. Do not tune them after seeing results.
2. Compare the same eligible observation in two independent decoding paths
   in memory. Align via a transient ordinal, never an address or persisted
   timestamp. If alignment is ambiguous, report unmatched counts and block
   the comparison. Never discard hard cases to improve agreement.
3. Track examined, excluded by approved rule, missing, malformed, unmatched,
   lost and compared totals separately. Reconcile each stage. For aligned
   rows require exact equality on all nine fields and their presence states.
   Report per-field mismatches by approved aggregate stratum. Missing coverage,
   loss or disagreement prevents a pass pending owner review.
4. A correct parser does not establish model suitability. AI reviews sampling
   bias, hardware effects and deployment differences before a separate decision.
   Do not import a probability tolerance as a field tolerance. No predictions,
   retraining, independent Test or performance claim belongs to this procedure.

Evidence contains sanitized aggregate outcomes, versions, decision references,
operator, cleanup result and remaining unknowns. A missing result is NOT VERIFIED.
A failed safety control is FAIL. A missing prerequisite is BLOCKED.
