# M2 · CSV-derived · SYNTHETIC / EXPERIMENTAL

Requires a clean AI checkout, the local trusted Wave 2 checkout at
efa1671fdcce3775100fed3fb7992b0ea1e7485a, Git and the full offline AI profile
(Python 3.11.9, NumPy 2.4.6, sklearn 1.7.2, XGBoost 3.1.3 CPU, PyTorch 2.10.0+cpu).
Run from the AI checkout. Keep Python imports on this checkout, omit user plugins
and use a dedicated, locally controlled output directory outside Git.

~~~powershell
$env:WAVE2_ROOT = Join-Path $HOME '.codex/worktrees/csv-wave2/Wifi-AI-Secure'
$env:WIFI_AI_RUNTIME_PROFILE = 'full-regression'
$env:OMP_NUM_THREADS = '1'
$out = Join-Path $env:TEMP 'm2-synthetic-v1'
python -B -m src.training.csv_pilot synthetic --out $out --config docs/ai/m2.json
python -B -m pytest -q -p no:cacheprovider tests/models/test_csv_pilot.py
python -B -m pytest -q -p no:cacheprovider tests/models
~~~

Re-run with the same private output to resume completed experiments. The run binds
code, DATA revision, dependency versions, config, dataset and ordered split digests.
Changed inputs require a fresh directory. Each model publishes via staged rename.
Checksums catch accidental damage. Checkpoints are trusted local build outputs,
never a deployment trust source. Reproduction compares predictions and stable
identities, excluding wall time, RSS and process-specific measurements.

## Data and comparison

Fixture generation writes temporary CSV and uses Wave 2 build_dataset, verify_release,
iter_batches, fit_train and transform. Only the locally generated SYNTHETIC case is
enabled. It explicitly assigns 32 TRAIN and 20 Validation per original class,
without a temporal split. The split sidecar binds each stable ID in dataset order,
rejects missing/extra/reused IDs, repeated 253-field hashes and Test. The fixture
uses an empty ledger. Real quarantine membership belongs to DATA verification.
No input that merely claims Prepared can bypass projection. The offline package
verifier independently checks the supplied Prepared vectors against Raw transformation.

The adapter takes names from the pinned specification. A new schema needs its own
approved version binding, projection and loader validation. The runner consumes
ordered matrices and labels. The ablation drops the 64 pair columns after the fixed
projection, with neither original field exposed to model input. The remaining seven
columns are independent of both fields. The same state, seed and selected TRAIN IDs
must match between pairs. No reordering by observed frequency.

CPU cap of 5,000 TRAIN rows per original class by smallest SHA-256 of [seed, ID],
without replacement. The classifier scaler fits on this common TRAIN pool.
Binary models additionally downsample the larger target class by that ranking.
RF and FF use balanced weights. IF has a distinct Normal TRAIN state and uses only
Normal Validation for calibration. Larger negative score_samples means more
anomalous. Compare score > threshold, equality stays Normal. No class confidence.
The synthetic 5% target and minimum 10 Normal rows are fixture parameters only.
IF calibration stops beyond 1M Normal scores. FF early stopping uses up to 8,192
Validation rows in source order. Review sampling bias before any real run.
All reported metrics use the entire unresampled Validation stream.

Read comparison.json by task, then each report.json. No automatic winner.
Class order is Normal, Attack or the 14 entries of DATA CLASSES. Rows of the
confusion matrix are true classes. Precision divides TP by predicted support,
recall by actual support. Undefined class ratios use zero with explicit flags.
Macro F1 averages all declared classes. Missing support makes a run ineligible
for selection. Normal FPR divides Normal misclassifications by Normal support.
Accuracy is secondary. Predict timing excludes loading, preprocessing and metrics.
Peak process RSS is cumulative. No independent Test or real performance evidence.

## APP owner verification

Send only the chosen synthetic xgb-binary or xgb-multiclass folder to a controlled
review location. Transmit the corresponding manifest_sha256 independently through
trusted deployment configuration, never via an upload or an adjacent checksum.
Run in the offline review environment before attempting a separate APP adapter.

~~~powershell
python -B -m src.training.csv_pilot verify --out "$out/xgb-multiclass" --trusted-sha $trusted
~~~

m2-xgb/v1 contains native model.ubj, frozen state.json and 257 reference rows from
the evaluated model before serialization. Verify file SHA before native load and
loaded_model_sha256 after load. Compare all probability columns at atol 1e-7,
rtol 0, and exact predictions via Raw and Prepared paths, including chunk 256.
The reference oracle checks serialization parity, not independent model quality.
APP must add an opt-in versioned schema and state adapter, pin the same verified
instance throughout replay and reject identity changes before persistence.
The legacy 16-axis synthetic ZIP gate does not accept this format. RF, FF and IF
stay offline. No official startup, shared wire changes or dataset release.

## Real-data boundary

~~~powershell
python -B -m src.training.csv_pilot real --out $future --approval $request --trusted-sha $ownerPin
~~~

This command is an executable fail-closed preflight only. It cannot train.
The proposed local review envelope is not an approved DATA protocol. Its digest
must be trusted independently. Fields are data_commit, scope EXPLORATORY_ONLY,
partitions ["TRAIN","VALIDATION"], dataset (raw manifest SHA) and sha256 keyed
by wave2_acceptance, sequence, exception_approval, split, leakage and
preprocessing_approval. Put corresponding JSON files and raw/ beside it.
Digests alone cannot establish authorization. No real split materializer or
accepted real TRAIN state API is present at the pinned DATA revision.

1. Phúc reviews Wave 2 and pins the immutable release, full quarantine accounting,
   eligible population and exclusion rates. Re-pin DATA after approved changes.
2. Require per-source hash, ordinal, physical offsets, frame ordering evidence,
   timestamp resolution, ties, resets, clock domains, gaps, boundaries and evidence
   for any joins. File names and lexical order provide no capture guarantee.
3. After explicit exception only, DATA materializes ordered assignments from proved
   chains, first 80% and last 20%, with at least 1,024 frames excluded on both sides
   or more than the longest context. Exclude ambiguous boundaries. Check IDs, exact
   253-field duplicates, exact and overlapping sequences, group integrity, conflicting
   labels and cross-configuration leakage plus required provenance and unknown lineage.
   Adjacent-pair screening alone is insufficient. Pin counts, coverage, seed, assignment
   digest, embargo and approval. Stop if any required class lacks agreed support.
4. DATA supplies an accepted split verifier, inclusion/exclusion view and frozen
   TRAIN-only state factory with release, partition, selection and state identities.
   Wave 2 currently rejects real fit. Bind these at Dataset and experiment, preserve
   synthetic guards, test on a reviewed subset and confirm FPR policy. Never relabel
   real rows as synthetic. Feed the same bounded training and Validation interfaces.
5. Run XGBoost binary and multiclass first, verify a separately versioned real export
   and coordinate APP acceptance. Then compare RF, FF, IF and paired ablations on
   Validation only. No capture-independent claim or gate promotion.
