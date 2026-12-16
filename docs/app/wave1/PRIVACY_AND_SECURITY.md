# Privacy and security | Passive lab proposal

**Current permission: none for passive acquisition.** Approval for the AWID3
Validation Reference applies only to the existing localhost replay. Do not
reuse its bearer, grants, artifact identities, retention rules or databases.
A passive receiver can still encounter third-party data. Lab ownership alone
does not demonstrate authority over everyone within radio range.

## Before any future session

The lab custodian and designated project approver must record an authorization
reference outside Git. Include purpose, permitted location, participating devices,
radio isolation, fixed frequency scope, equipment identity, responsible operator,
start and expiry, permitted fields, permitted recipients, retention limits,
revocation contact and incident process. Obtain required participant and
institutional approvals. Unclear authority, bystander exposure or missing
controls means no start. Use a controlled RF environment with independently
verified isolation. A software filter alone cannot establish this.

APP verifies that the local operator, device profile and approval match and
that expiry can be enforced. Check scope continuously and on every worker
restart. A user checkbox, local admin access, machine name or uploaded file
cannot grant authority. Keep stop and revocation available independently of
Streamlit and the processing queue.

## Minimize at the boundary

| Data | Handling and lifetime |
|---|---|
| Radio bytes and capture metadata | Only the minimum approved transient header view in the isolated worker. Immediately release after parsing or rejection. No full-frame archive, disk queue or network export. |
| Payload, credentials, keys, SSID, MAC/BSSID, addresses and device identifiers | Never export, log, hash for tracking, display or store. No payload parsing or decryption. Reject any design requiring unauthorized identifiers. |
| Nine candidate values and ordering metadata | Sensitive even without addresses. RAM only within the [queue budget](PASSIVE_CAPTURE_ARCHITECTURE.md). Discard on comparison, expiry or stop. No SQLite, browser state, CSV or model input. |
| Operational counters | Fixed categories only, local session totals with no per-device dimensions. Clear at stop. No packet timestamps or per-frame logs. |
| Review evidence | Only owner-approved, manually sanitized summaries with run ID, coarse window, profile versions, result, losses and cleanup outcome. Named custodian and expiry required before retention. |

Disable debug dumps, packet logs, telemetry, crash uploads and persistent
capture-library caches. Review swap and crash dump policy before admission.
Memory release alone cannot guarantee secure erasure. If the operating
environment cannot meet the approved controls, keep collection disabled.

## Security controls and incident response

Treat frame bytes, lengths and metadata as untrusted. Use bounded parsing,
fixed schemas, least privilege and local authenticated IPC with a single
approved producer. Refuse malformed inputs and unexpected control messages.
Do not interpolate frame-derived text into HTML, commands, paths, exception
messages or logs. Stop on lost authorization, unexpected transmission,
scope drift, unexpected persistence or cleanup failure.

The operator stops collection first. APP isolates the worker, closes handles,
discards volatile state and records only an approved incident code. Notify the
lab custodian through the approved process. Follow institutional directions
for any unintended stored data. Do not circulate captures as debugging evidence.
Restart requires documented remediation, fresh authorization and a repeated
[privacy test](TEST_STRATEGY.md).
