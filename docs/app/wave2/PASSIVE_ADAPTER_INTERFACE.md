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

## Validation decision table | SPECIFIED, NOT RUN

Evaluate in order on one immutable offline snapshot. Only a successful gate
advances to the next. Stop at the first failed gate. A known violation takes
precedence over missing review evidence at that gate. HOLD is reserved for
pending owner evidence on an otherwise eligible observation. Missing input
fields and missing permission to read a fixture are always REJECT.

| Gate | Required check | Decision on failure |
|---|---|---|
| 1 | Authorized offline fixture, scope, integrity and sequence. Refuse client-supplied Prepared71, replay uploads and live sources before decoding. | REJECT unauthorized, expired, altered or wrong input |
| 2 | Allowlisted WLAN link type, encapsulation and revision with consistent wrapper boundaries | REJECT Ethernet, USER0, unknown or malformed wrapper |
| 3 | Original and captured lengths are positive, comparable and consistent with available bytes | REJECT missing, unverifiable or impossible counts |
| 4 | No truncation, complete WLAN header including all required variable fields | REJECT short records, incomplete headers or out-of-bounds offsets |
| 5 | Radiotap presence and extent, FCS presence, integrity and padding are explicit where applicable | REJECT ambiguous or inconsistent record metadata. HOLD if fully described but DATA exporter accounting awaits review |
| 6 | Duration versus ID interpretation is unambiguous for this frame | REJECT unresolved Duration/ID or PS-Poll association ID offered as duration |
| 7 | Type/subtype pair and flag applicability established for the supported family | REJECT reserved, unknown or non-applicable combinations |
| 8 | All nine [Raw fields](RAW9_VALIDATION.md) present exactly once with correct dtype, domain and order | REJECT any missing, ambiguous, invalid or reordered field |
| 9 | DATA-approved mapping and [frozen state](PREPARED71_EVIDENCE.md) identity match the scoped review record | REJECT conflicting identity or invalid scope. HOLD pending mapping approval or independent state evidence |

All nine gates must pass for ACCEPT. No timer, default, successful decode or
prior replay approval promotes HOLD. Require fresh review and revalidation
from gate 1. The current evidence cannot establish passive ACCEPT.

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

- **ACCEPT** returns a private, immutable ordered Raw 9 snapshot and ordinal
  to the offline comparator only. Batch consecutive rows as C-contiguous
  little-endian float64. Keep provenance outside the matrix. Apply the
  [field rules](RAW9_VALIDATION.md) on the same snapshot used downstream.
- **HOLD** discards the candidate and records only a bounded evidence-gap
  counter in memory. Do not queue a row for later release.
- **REJECT** discards the candidate and increments a bounded failure counter.
  Stop the run on authorization, schema, version, integrity or resource failure.

HOLD and REJECT invalidate the comparison window. Release no Raw 9 output,
perform no preprocessing, prediction or persistence and discard pending rows.
Never compact survivors, correct, clip, impute, infer defaults or substitute
fields. ACCEPT permits only the scoped offline comparison. No outcome grants
access to XGBoost, APP-12.2, SQLite, FastAPI or Streamlit.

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
