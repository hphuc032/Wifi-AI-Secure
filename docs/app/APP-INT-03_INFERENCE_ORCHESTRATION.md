# APP-INT-03 · Experimental inference orchestration

The APP service accepts a FeatureBatch and invokes the existing PredictorAdapter.
Construct ExperimentalInference with an explicitly supplied predictor, trusted
PredictorMetadata and AlertPolicy, then pass it as the experimental_inference
keyword argument to create_app. Configuring a predictor also requires
experimental_inference_token, a randomly generated URL-safe bearer token of
at least 32 characters supplied from local secret configuration. Clients send
it as Authorization: Bearer. Keep it out of source control and logs. The default
app has no predictor. Metadata and policy must agree on model identity, labels
and confidence calibration.

POST /experimental/inference is intended for controlled technical testing only.
It accepts already prepared fixture rows with source, schema_version,
preprocessing_version and ordered feature_names. It accepts up to 4,096 rows
with at most 16 values per row. The adapter validates the exact schema and
versions for the injected predictor. A valid empty batch returns 201 with an
empty list and makes no predictor or event write calls. A valid request without
a configured predictor returns 503. Malformed requests return a generic 422.
The body limit is 2 MiB (2,097,152 bytes), allowing about 32 bytes per numeric
slot in a full 4,096 × 16 batch, including typical JSON separators and overhead.
The route rejects an oversized Content-Length before reading the body and counts
actual ASGI body bytes regardless of the header. It stops at the first chunk
that exceeds the limit, before JSON decoding, and returns a generic 413. This
limit does not apply to legacy POST /events.

Use a loopback bind (127.0.0.1) for local development with no public proxy or
tunnel forwarding this route. On shared technical infrastructure, restrict
ingress to authorized testers, use TLS for bearer credentials, and enforce a
body limit and read timeouts at the proxy as well. Leave the predictor
unconfigured and block /experimental/inference at public ingress. No deployment
or network isolation has been independently verified. The endpoint accepts
prepared features directly and does not certify their DATA preprocessing
provenance.

The service evaluates classification and anomaly policy independently and
prepares the entire set of events before writing any. It returns events in
input order with distinct experimental-prefixed IDs and UTC timestamps.
Confidence and the optional anomaly score come only from validated prediction
output. The event details include experimental mode, optional anomaly score,
and each alert signal's configured severity and decision reason. Feature rows
are neither persisted nor included in application error messages. Existing
POST /events and GET /events behavior is unchanged, including the list API's
newest-first ordering.

Prediction, output validation or alert preparation failures result in no
writes. The existing EventService commits each event individually. If a
storage failure interrupts a batch, the request fails, later rows are not
attempted, and the error includes persisted_event_ids in input order for the
committed prefix. The endpoint is non-idempotent and has no idempotency keys.
A lost response may hide events that are already committed. Reconcile known
committed IDs and investigate unknown outcomes before retrying. Blindly
retrying the entire batch may create duplicate events with new IDs. Atomic
batch persistence would require a repository transaction API.

There is no official inference endpoint. Official rollout still requires a
real predictor bundle and runtime, a fitted state bound to that bundle through
verified metadata and checksum, the verified DATA transformation boundary,
and an approved model-specific alert policy. G2 remains blocked. Tests
exercise the experimental path with synthetic features, a fake predictor and
temporary SQLite storage. They do not measure model performance.
