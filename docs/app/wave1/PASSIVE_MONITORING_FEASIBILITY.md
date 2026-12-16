# Wave 1 | Passive WiFi Monitoring feasibility

**Decision — NO-GO for capture on the tested Windows host.** The APP Owner
reported that Npcap WlanHelper listed only `managed` for the MediaTek RZ616
Wi-Fi 6E. There is no verified path from that configuration to a complete
nine-field observation. No device tests, captures or predictions were run for
this review. A separate, authorized receive-only lab setup is a candidate for
study, with no compatibility claim.

Baseline on 2026-12-16 is develop after PR #40,
`7c9d32d2ca4c039799fec2e529439f5f1e630bc7`. This directory is design only.

| Mode | Allowed input and purpose | Current decision |
|---|---|---|
| AWID3 Experimental Replay | Owner-approved 257-row Validation references per task in Raw and Prepared form, local XGBoost replay and persisted results | Existing prototype remains unchanged. See [APP-12.2 evidence](../APP_AWID3_EXPERIMENTAL_RUNBOOK.md). |
| Passive WiFi Monitoring | Future authorized lab observations for feature comparison | DISABLED. No collector, UI switch, route, model call or event sink in Wave 1. |

An AWID3 replay approval does not cover collection, retention, relabeling or
inference on a new source. Offline parity demonstrates export consistency.
It cannot establish channel coverage, detection latency, accuracy on new
traffic or capture-independent generalization.

## What the nine fields would require

The [matrix](FEATURE_COMPATIBILITY_MATRIX.csv) uses zero-based model order.
The separate CSV indices locate fields in the original export. Read the
classification column under the assumption of a complete, supported 802.11
header and known link metadata. Read the Windows column for the actual host.

- **Directly observable** means the supported header explicitly encodes the
  value. Type and subtype still require a matching dissector and paired checks.
- **Conditionally observable** means frame family, revision or field presence
  affects interpretation. All five flags require applicability checks.
- **Requires evidence** means a numeric observation alone cannot settle the
  export convention. This applies to frame length and Duration/ID.
- **Unsupported** means the profile lacks the required evidence path. In the
  managed-only profile all eight WLAN fields are unsupported for this decision.
  A reported frame length alone cannot qualify a row.

These are engineering classifications. No field has passed capture-to-DATA
parity. One missing, ambiguous or reordered field rejects the whole observation.
No default zeros, inferred flags, imputation, padding or deduplication.

## Raw 9 → Prepared 71

[APP preflight](../../../src/api/m2_preflight.py) defines RAW, PREPARED, the
domain checks and transform. [AWID3 preflight](../../../src/api/awid3_preflight.py)
binds the release and frozen TRAIN_ONLY state. The draft contract version is
`1.0.0-draft.1`, projection `projection/v1`. Existing grants are release-specific.

1. Require nine finite, integral-valued little-endian float64 columns in exact
   model order. Validate domains before any projection. A valid zero differs
   from an absent field. Labels, addresses, timestamps and signal strength are excluded.
2. Prepared positions 0 and 1 retain the names frame.len and wlan.duration.
   The frozen state uses (x − minimum) / (maximum − minimum) without clipping.
   A verified constant column projects to zero. This rule never fills missing input.
3. Positions 2–65 are fc_pair_00 through fc_pair_63. Exactly one active position
   is 2 + 16 × type + subtype. Positions 66–70 preserve the five flags in order.
   Check type/subtype semantics even if the pair fits numerically.
4. The current replay transforms Raw once and verifies Prepared without a
   second transform. A future projection comparison requires separate DATA
   authorization. Do not fit, update state, feed live rows into replay or
   assume either model is eligible.

## Evidence and decisions

- [Project sequence](../../PARALLEL_WORK_MATRIX.md) places PCAP/live work
  after G4 with approved lab data and compatible extraction. [Interface contract](../../INTERFACE_CONTRACT.md)
  requires distinct provenance. G2/G3/G4 remain BLOCKED, G5 NOT READY,
  official inference DISABLED.
- DATA snapshot `db035b5d5acb90d7e75bab8d648d23b3c065e94d` is a separate Git
  revision. Inspect [Raw fields](https://github.com/hphuc032/Wifi-AI-Secure/blob/db035b5d5acb90d7e75bab8d648d23b3c065e94d/docs/data/awid3_csv_derived_v0_1_0/AWID3_RAW_FEATURE_CONTRACT_V1.json),
  [model order](https://github.com/hphuc032/Wifi-AI-Secure/blob/db035b5d5acb90d7e75bab8d648d23b3c065e94d/docs/data/awid3_csv_derived_v0_1_0/AWID3_MODEL_FEATURE_CONTRACT_V1.json)
  and [transform_frozen](https://github.com/hphuc032/Wifi-AI-Secure/blob/db035b5d5acb90d7e75bab8d648d23b3c065e94d/src/data/awid3_csv_derived/conditional.py).
  The Raw contract explicitly leaves Duration/ID interpretation unresolved.
- [Hardware](HARDWARE_COMPATIBILITY.md) records the owner observation and
  vendor references. [Architecture](PASSIVE_CAPTURE_ARCHITECTURE.md) and
  [privacy](PRIVACY_AND_SECURITY.md) define the proposed boundary.
- [Integration plan](INTEGRATION_PLAN.md), [test strategy](TEST_STRATEGY.md)
  and [blockers](BLOCKER_REGISTER.md) define the evidence required for Wave 2.
