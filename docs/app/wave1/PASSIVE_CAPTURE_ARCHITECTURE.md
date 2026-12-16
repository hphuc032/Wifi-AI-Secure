# Passive capture architecture | Proposed only

Default state **DISABLED**. No implementation or permission to acquire frames
is delivered here. The existing [replay registry](../../../src/api/awid3_replay.py)
and [experimental routes](../../../src/api/replay_routes.py) remain closed to
monitoring data. No shared database, token, queue, model instance or UI action.

## Trust and data flow

```text
Signed-off lab scope + local operator + qualified device evidence
        ↓ all checks pass
Local supervisor → isolated receive-only worker → bounded header decoder
        ↓ stop signal                                ↓
Scope watchdog                          field presence and domain checks
                                                     ↓
                                      bounded in-memory FIFO of Raw rows
                                                     ↓
                                      approved comparison or discard
                                                     ↓
                                    aggregate health counters only
```

The supervisor owns the approved device, scope, fixed channel, time window,
policy version and stop control. A local operator must deliberately start an
approved session. No client-provided grant, web upload, arbitrary device path,
shell command or autostart. The collector exposes no transmit interface. No
probing, scanning, association, injection, channel hopping, packet replay on
air, decryption, active discovery or generated validation traffic.

The privileged component, if necessary, opens only the approved receive source.
Use an unprivileged parser in a separate process. Keep the API and Streamlit
unprivileged. Reject unsupported link types, ambiguous wrapper lengths, extra
encapsulation, unsupported revisions and incomplete required headers before extraction.
Check scope before copying any derived values. If an excluded transmitter
cannot be distinguished under the approved privacy policy, close the session.

## Proposed resource budget for review

| Boundary | Initial ceiling | Exhaustion behavior |
|---|---|---|
| Session | One worker, one device and one fixed channel, maximum 10 minutes or earlier authorization expiry | Stop and require a fresh decision |
| Capture-library buffer | 1 MiB requested, effective provider limit must be verified | No start if the provider cannot enforce an approved bound |
| Decoder | One bounded header view, maximum 512 bytes, no payload copy or reassembly | Reject data requiring bytes outside the view |
| FIFO | 256 numeric rows and 64 KiB total queue allocation, whichever comes first | Drop newest, count loss and mark evidence incomplete |
| Drain | Up to 32 rows or 250 ms, maximum row age 1 second | Discard expired rows, invalidate comparison window |
| Worker | Proposed 128 MiB process ceiling, fixed counter set, zero disk spool | Terminate on limit or watchdog loss |

These are proposals, not measured capacities or changes to the replay limits.
256 × 9 × 8 = 18,432 bytes for numeric values. Account separately for bookkeeping,
IPC, allocator overhead, library buffers and kernel memory. Require bounded
allocation and measured headroom. A short frame may include payload even in
a limited view. A byte cap alone is insufficient for privacy. Require an
approved header-only boundary and discard incidental bytes immediately.
If that boundary or the original length cannot be verified, stop. A deliberate
header-only view is eligible only if the provider independently reports the
intact original length and DATA approves that convention. Reject ambiguous
capture truncation. Never use the view size as frame.len.

## Validation and lifecycle

- Start only from DISABLED through preflight. Validate the authorization,
  worker identity, effective resource controls and evidence card. No permission
  inherited from a prior session. No automatic restart.
- Each frame is untrusted. Bounds-check lengths and offsets. Require independent
  presence and applicability for every [matrix field](FEATURE_COMPATIBILITY_MATRIX.csv).
  Reject nonfinite, fractional, out-of-range or missing values, duplicate
  names and order drift. Preserve FIFO order and repeated observations.
  Keep transient sequence and monotonic age outside the nine inputs.
- An isolated malformed frame increments a fixed reason counter. A schema
  change, unsupported device transition, repeated decoder fault, unknown
  scope, authorization expiry or revocation, privacy failure or buffer
  breach stops collection. A full FIFO drops the arriving row without
  allocating more memory and ends the comparison window. Never silently
  report complete coverage after loss.
- On stop, deny new input, close the receive handle, discard queued and
  in-flight data, terminate the worker and check handles. If cleanup fails,
  quarantine the session and require operator review. Never flush to disk.
- No downstream prediction, alert or DetectionEvent path. Any future inference
  requires separate owner review of semantic parity and validation procedure.
  Health counters never enter replay KPIs.

See [privacy controls](PRIVACY_AND_SECURITY.md) and [failure tests](TEST_STRATEGY.md).
