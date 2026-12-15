# APP-INT-02 · DATA to PredictorAdapter

Use the same trusted `PredictorMetadata` as `PredictorAdapter(..., expected=...)`.
Construct `DataPredictorBridge(mapping_path, expected=metadata, mode="technical")`
for a technical integration run. Load DATA's existing preprocessor with the
verified mapping schema, call DATA's `transform` or `transform_batches`, and
pass each result through `adapter.predict(bridge.prepare(result))`. For a
`LabeledTransformResult`, pass only `result.features`.

The bridge reads at most 64 KiB plus one overflow byte and rejects oversized
mapping files before hashing or parsing. It replaces CRLF byte pairs with LF, then
computes SHA-256 over those bytes and parses the same checked bytes. The
expected digest is
`EB5F6D9095AB56F5C6A8308BD27C42B60727AD2E028238B2A63814EE0459AD6C`.
LF and CRLF checkouts are supported. Other whitespace, encoding or content
changes alter the digest. This is a file-content digest with an explicit
line-ending convention, independent of Git object IDs and raw checkout hashes.

The verified mapping defines the feature schema and canonical labels in
encoded class order. APP metadata must match that order and declare its 16
columns as `float`. The transform schema and state format version must match
the mapping schema and expected preprocessing version. APP represents the
DATA integer format version as a decimal string (e.g. `2` becomes `"2"`).
The format version identifies the serialization format. Enable official
inference only when the exact fitted state is bound to a real model bundle
using verified metadata and an artifact checksum.

The matrix must contain 16 ordered columns (`feature_00` through
`feature_15`, excluding `axis_16`). DATA's native list of lists must consist
of finite built-in Python floats. NumPy input must be a plain two-dimensional
native float64 ndarray with finite values. Masked arrays, ndarray subclasses,
other dtypes and malformed rows are rejected. The bridge copies values into
immutable Python tuples without preprocessing, casts across numeric dtypes,
column reordering or row deduplication.

For NumPy, the bridge copies the validated shape and dtype into independent
storage, then checks finiteness and converts that copy. For DATA lists it
captures at most `max_rows + 1` row references and at most 17 values per row,
then validates the captured counts and scalars. The extra entries let it
reject overflow without truncating it. Callers must keep inputs stable while
they are being copied. The snapshots are not atomic under concurrent writes.

The default and hard ceiling are 4,096 rows (512 KiB for float64 NumPy
elements, excluding conversion overhead). Callers can lower the ceiling
with `max_rows`. Structural checks enforce it before scanning or converting
the matrix. Upstream allocation and transform costs are outside this limit.
Empty list and empty `(0, 16)` float64 arrays produce empty FeatureBatch rows.
The existing adapter still validates metadata and returns `[]` without
calling the predictor.

Technical mode accepts DATA's `EXPERIMENTAL` state. Official mode requires
`TRAIN_ONLY` scope and rejects experimental or unrecorded provenance. The
scope check does not certify the split or artifact. G2 remains blocked; a
trusted model bundle, approved Train state and verified provenance are still
required. This change does not wire inference into the API or produce metrics.

Focused tests use the tracked DATA mapping and experimental state, plus an
in-memory fake Predictor. They require no model files or PKL.
