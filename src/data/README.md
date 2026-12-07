# Data pipeline — Hoàng Phúc

Implement AWID3 inventory, loading, validation, cleaning, preprocessing and reproducible splitting here. See [interface contract](../../docs/INTERFACE_CONTRACT.md) and [work plan](../../docs/WORK_PLAN.md).

Do not commit raw AWID3 files. Add tests under `tests/data/` and document verified label/feature names.

From the repository root, run `python -m src.data.cli inventory --help` or
`python -m src.data.cli profile --help`. The CLI uses Python 3.11+ with no
runtime dependencies. Install pytest in a development environment for tests.
Output JSON goes to stdout by default. `--output` creates a new file outside
the input directory. Exit status 1 indicates at least one read/row issue or
no CSVs. Exit status 2 indicates invalid arguments or an input/output error.

See the [inventory](../../docs/data/DATA_INVENTORY.md) and
[quality report](../../docs/data/DATA_QUALITY_REPORT.md) for usage and verification status.

## Run against the approved AWID3 CSV package

Extract the approved archive into `data/raw/awid3/`, or use a private
directory outside the checkout and pass its path using `--dataset-path`.
Keep the archive and its usage terms locally. Before copying data into an
existing checkout, add `/data/raw/` and `/data/processed/` to
`.git/info/exclude` and verify with `git check-ignore`. These are local
rules pending agreement on the shared Git ignore policy.

From the repository root in PowerShell:

```powershell
New-Item -ItemType Directory -Force data/processed/awid3 | Out-Null
$awidRelease = Read-Host 'Approved AWID3 package identifier'
python -m src.data.cli inventory --dataset-path data/raw/awid3 --source AWID3-CSV --version $awidRelease --output data/processed/awid3/inventory.json
if ($LASTEXITCODE -eq 0) {
    python -m src.data.cli profile --dataset-path data/raw/awid3 --source AWID3-CSV --version $awidRelease --output data/processed/awid3/quality_report.json
}
```

Review file errors and malformed row counts before trusting the reports.
Keep default timings for performance assessment. Add `--omit-timing` for
byte-stable output on the same input and settings. Choose a fresh name for
a rerun. Record available scratch disk before profiling a large release.

## Loader, cleaning and preprocessing foundation

Use the Python APIs with synthetic CSVs until the approved AWID3 files
are available. Inventory and profile commands retain their existing interface.

- [Strict CSV loader](../../docs/data/DATA_LOADER.md)
- [Batch cleaning](../../docs/data/DATA_CLEANING.md)
- [Versioned feature schema](../../docs/data/FEATURE_SCHEMA.md)
- [Train-only preprocessing foundation](../../docs/data/PREPROCESSING_DESIGN.md)
