# APP-12.1 · Offline CSV replay preparation

The new **CSV Offline** page uses the existing Streamlit navigation.
Upload a synthetic CSV and select **Kiểm tra CSV** to validate it.
The page reports a row count or a safe validation error. This stage runs
offline CSV validation only. Official AI inference and live Wi-Fi detection
are outside its scope.

## Input and architecture

`src/app/csv_replay.py` consumes a binary stream from its current position.
The caller must supply ordered column names and a numeric kind for each
column (`int` or `float`). The validator reads the first row as an exact
header, checks every field, then yields bounded tuples of numeric rows.
It preserves input order and duplicate rows. An earlier batch can have
been yielded before a later row is rejected, so a consumer must finish
iteration to declare the whole file valid.

The UI supplies an APP-owned synthetic schema, independent of the DATA
mapping. A minimal fixture is:

```csv
demo_count,demo_signal
2,0.25
3,1e-2
```

Input is comma-separated UTF-8 without BOM. LF and CRLF are accepted.
Header names are exact, including case and whitespace. Blank, duplicate,
missing, extra or reordered columns fail validation. Records occupy one
physical line, with quoted fields supported on that line. Missing values,
header-only files, nonnumeric fields, NaN, infinities and float overflow
are rejected. Integers use signed decimal notation; floats use decimal or
scientific notation. Errors report a position or limit and omit raw
values, header content and filesystem paths.

## Limits and security boundary

All reader limits are configurable through CsvLimits. The UI uses these
defaults:

- Upload/file: 1 MiB (1,048,576 bytes).
- Data rows: 10,000, excluding the header.
- Columns: 32 maximum, with the supplied schema fixing the exact count.
- Physical line: 16 KiB, including the line ending.
- Batch: 256 data rows.

The uploader accepts CSV only and checks the suffix and declared size
before validation. Streamlit holds the bounded upload in memory. The
reader independently counts actual bytes, limits each readline call and
keeps only the current line and a bounded batch of parsed rows. It neither
copies the whole file into another buffer nor reads arbitrary paths.
The UI discards validated batches after counting them. On failure its
partial count represents only batches already returned by the reader.
This is a per-upload limit. Deployment-wide request and concurrency limits
remain separate controls.

The page does not call FastAPI, invoke a predictor, write SQLite events,
or save uploaded files to disk. It does not use private captures or AWID3
data. The DATA loader and shared contracts remain unchanged.

## Verification and next gate

`tests/app/test_csv_replay.py` covers synthetic inputs, exact limits,
streamed batch boundaries, type and encoding validation, and safe errors.
Streamlit tests exercise the upload page and assert zero HTTP, inference,
and event-insert calls. They substitute a binary upload fixture for the
browser upload transport.

G2 remains BLOCKED on verified capture/session lineage, leakage-safe splits
and a verified Train-fitted state. G3 remains BLOCKED on an approved model
bundle and its bound metadata. G4 official readiness is not achieved.
APP-12.2 needs a reviewed DATA CSV schema and preprocessing contract, bundle
and mode verification, and explicit review of replay-to-inference and
persistence behavior, including failure and retry handling. A future
fixture-only experimental replay must remain clearly separate from official
inference.
