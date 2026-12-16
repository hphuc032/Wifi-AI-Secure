# APP Wave 2 | Passive Capture Adapter interface

**Proposed local boundary, runtime DISABLED.** Hoàng Phúc approved offline
fixture testing only. This interface describes a future isolated checker.
It exposes no HTTP route, radio, capture file reader, transmitter or model.
See the [Wave 1 architecture](../wave1/PASSIVE_CAPTURE_ARCHITECTURE.md).

## One input, one decision

| Input | Required representation and trust |
|---|---|
| Local review record | APP supervisor resolves an opaque fixture ID against independently reviewed bytes, SHA-256, allowed scope, expiry, extractor and exporter revisions, link convention, eligible families, contract hashes and comparison procedure. No caller paths or self-approval. |
| Offline observation | Immutable synthetic header description with ordinal (nonnegative integer), wrapper and revision, original and available byte counts, integrity and completeness status, field presence and applicability masks (nine booleans each), ordered names and typed values. No payload or device identifiers. |
| Comparison context | Separate owner-pinned reference ID and state identity. Domain-only negative probes require neither a model nor a fitted state. Missing authority for comparison blocks projection. |

Validate the envelope before allocating rows. Reject duplicate ordinals or gaps
as incomplete evidence. Repeated feature values at distinct ordinals are valid.

**Completeness gate before extraction.** Require positive integer byte counts
from the reviewed fixture record. Validate captured length (`caplen`) against
the actual available record size at the trusted fixture boundary. Compare it
with the producer's pre-truncation `original_length` on the same encapsulation
basis. Reject absent or unverifiable counts, `caplen < original_length`
(truncated), `caplen > original_length` (inconsistent), or any truncation
indicator even if counts agree. With `caplen=24, original_length=100`,
reject even if a decoder returns nine plausible fields. Emit no row.

Only after completeness is established may a bounded header view omit payload.
Its size cannot substitute for either record length. Validate link type,
wrapper revision and offsets before interpreting WLAN fields. Reject unknown
integrity, invalid FCS, malformed offsets, unsupported families, reserved or
ambiguous values and false or unknown presence/applicability. A descriptor
alone cannot certify the completeness of an underlying record.

- **Eligible** returns a private, immutable ordered Raw 9 snapshot and ordinal
  to the offline comparator only. Batch consecutive rows as C-contiguous
  little-endian float64. Keep provenance outside the matrix. Apply the
  [field rules](RAW9_VALIDATION.md) on the same snapshot used downstream.
- **Rejected** returns one bounded reason (FRAME, MISSING, TYPE or DOMAIN),
  no row. Count the rejection and invalidate the comparison window. Never
  compact survivors into a successful comparison.
- **Blocked** stops the run on authorization, schema, version, integrity of
  fixture bytes, comparator or resource failure. Discard pending results.
  No partial publication, retry with guessed data or fallback to replay.

## Resource, privacy and failure policy

Carry forward proposed Wave 1 bounds for review. One isolated unprivileged
worker, 128 MiB process ceiling, 512-byte maximum header view, FIFO up to
256 rows or 64 KiB including metadata, whichever comes first. Drain up to
32 rows every 250 ms or sooner when full batches are ready. Expire rows at
one second. Drop newest on overflow, count loss and invalidate the run.
Batch-limit probes for the transform are separate from queue tests.

Run without network, device, model, replay token, DB or spool access. On EOF,
expiry, revocation, crash, timeout or cancellation stop intake, discard queued
and working buffers, close handles and terminate the worker. Verify no residual
files or live children before another run. Cleanup failure blocks restart.
Do not assume memory erasure from object deletion. Disable dumps and verbose
traces. Retain only approved aggregate reason counts, version/digest references
and decision. Exclude bytes, rows, addresses, SSIDs, timestamps and exception
payloads from logs, screenshots and Git. See [privacy](../wave1/PRIVACY_AND_SECURITY.md).
