# Wave 2 integration plan | Conditional proposal

Wave 1 ends with documentation. The [project matrix](../../PARALLEL_WORK_MATRIX.md)
places PCAP/live capture after G4. No schedule or gate is changed. An owner
decision on sequencing is required before implementation. While blocked, limit
work to design review, evidence requests and planning with synthetic descriptions.

| Step | Accountable participants | Inputs and exit criteria |
|---|---|---|
| 1. Scope review | Tiến Đạt (APP), Hoàng Phúc (DATA), Quốc Đạt (AI), project lead | Record allowed work, G4 dependency decision, named lab custodian and explicit exclusions. No collection permission implied. |
| 2. Paper contract review | DATA leads, APP and AI review | Approve a versioned comparison protocol, eligible frame families, exporter versions, length convention, Duration/ID behavior, missing-field policy, evidence thresholds and coverage plan for all nine fields. |
| 3. Isolated software proposal | APP | After implementation authorization, review a separate worker, strict parser and bounded queue using synthetic inputs only. No model, networking, DB or UI dependency. Pass T01–T05, T08 and T09 in the applicable simulated scope. |
| 4. Lab readiness | Custodian and APP | After project clearance and written lab authorization, qualify one specific hardware/software profile. Record receive-only evidence, exclusions and a clean stop. H01/H02 must be resolved for the selected setup. |
| 5. Comparison only | DATA leads, APP measures, AI reviews | Under a dedicated approved procedure compare paired in-memory observations with the owner reference. Require all supported strata to pass T06. No storage of frames or model calls. |
| 6. Separate inference decision | DATA and AI jointly, project lead records | Written semantic acceptance and validation approval, explicit input rights, an eligible model profile and approved handling of distribution shift are mandatory. Until then no capture data enters XGBoost. |

### Proposed PR boundaries

1. Submit the evidence card, protocol and unresolved decisions as docs only.
2. If authorized, isolate synthetic parser and resource tests in a new APP-owned
   module. No edits to DATA transforms, AI loaders, existing replay schemas,
   pins or the [replay dashboard](../APP_AWID3_EXPERIMENTAL_RUNBOOK.md).
3. After the hardware, privacy and roadmap gates, review a receive-only worker
   separately. Its sole output is bounded comparison input or aggregate health.
4. If approved later, design a separate status view with authorization, loss
   and stopped states. No event counts or attacks inferred from observations.
   Any new HTTP API, storage, source identity, model binding or alert policy
   requires separate design review before coding.

### Acceptance and rollback

Record the commit, setup ID, protocol revision, approvals, check results and
open [blockers](BLOCKER_REGISTER.md). Every relevant security failure blocks
advancement even if schema checks pass. Missing observations remain unverified.
If a profile changes, invalidate its acceptance. Stop the worker, clear its
buffers and verify unchanged synthetic and AWID3 replay behavior with their
existing authorized tests. Never route a failed passive session to demo data.

**Decision requested for Wave 2:** agree on the review sequence and owner
evidence responsibilities. No approval for a radio session, live prediction,
training, independent Test or official release is requested by this plan.
