# Raw 9 validation and semantic dependencies

[Wave 1 matrix](../wave1/FEATURE_COMPATIBILITY_MATRIX.csv) supplies the source
CSV positions. These zero-based indices identify DATA columns, never offsets
into a header. Every passive semantic match remains **NOT VERIFIED**.

The AI matrix at bundle revision `d8e9d31` identifies frame.len (D01)
and wlan.duration (D02) as UNKNOWN. Type, subtype, More Fragments,
More Data, Protected, Power Management and Retry are CONDITIONAL.
These are semantic classifications pending DATA acceptance. The earlier
observability categories describe decoder fields only.

| Raw | CSV | Exact name | Inclusive domain | Evidence required from DATA |
|---:|---:|---|---|---|
| 0 | 1 | frame.len | 1–4294967295 | Original length basis including wrapper, FCS and padding. Reject captured-length substitution. |
| 1 | 19 | wlan.duration | 0–65535 | Subtype-specific Duration/ID and special values. Reject unresolved ID. |
| 2 | 32 | wlan.fc.type | 0–3 | Revision and eligible family for numeric type. |
| 3 | 34 | wlan.fc.subtype | 0–15 | Valid pair within family, no composite code. |
| 4 | 27 | wlan.fc.frag | 0–1 | More Fragments applicability, never fragment number. |
| 5 | 29 | wlan.fc.moredata | 0–1 | Exact More Data field and alias rules. |
| 6 | 30 | wlan.fc.protected | 0–1 | Explicit Protected bit without decryption. |
| 7 | 31 | wlan.fc.pwrmgt | 0–1 | Applicable role and Power Management bit. |
| 8 | 33 | wlan.fc.retry | 0–1 | Explicit Retry bit independent of duplicate rows. |

Apply the [record completeness gate](PASSIVE_ADAPTER_INTERFACE.md) first.
Encapsulation describes the link wrapper and byte accounting. DATA must
specify whether wrapper, padding and FCS contribute to exported `frame.len`.
Neither length alone establishes that feature. The other eight values are
parsed WLAN fields. Successful parsing proves neither completeness nor
applicability. Reject the whole observation if any field is missing, invalid,
non-applicable or ambiguous, even when its bit pattern is within range.

Check exact version, width, uniqueness, spelling and order before numeric
validation. Any mismatch blocks the batch, including labels or extra metadata.
Require plain dense ndarray, dtype `<f8`, shape (N,9), 1 ≤ N ≤ 256 per
projection call. Reject masks, subclasses, booleans, objects, strings, nulls,
NaN, ±Infinity, fractional and out-of-domain values. No implicit casting,
sorting, imputation, clipping, deduplication or guessed flags. Presence must
be established before a numeric zero is accepted. Numerical validity cannot
resolve reserved pairs or establish exporter equivalence.

DATA must provide independently paired expected rows with the same ordinals,
coverage of each approved family and flag, explicit exclusions and a versioned
missingness decision. Compare each integral field exactly. Report denominators,
rejections and mismatches by approved stratum. Uncovered strata stay NOT VERIFIED.
Any unexplained mismatch blocks progression. See [projection](PREPARED71_EVIDENCE.md).
