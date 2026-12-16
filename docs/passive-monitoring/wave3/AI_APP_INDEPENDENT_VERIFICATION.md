# AI and APP | independent numerical comparison

## VERIFIED inputs

The owner-pinned WAVE2-INDEPENDENT-REPRODUCTION.zip measured `3b7a0706334b8aa4169b4e5f6af03ad6c2ca03e65f8769234f1ac6554301d764`. CRC passed. Both inventories matched (11 outer, 7 nested, overlapping). The seven AI files matched bundle Git blobs at d8e9d3102c68146edffbf5b35c52051038ad7e54, child of bc952239c98610e1f25ade6273e1e572e846685c via the direct parent link. The earlier parent 0b949811273d9bf5092974322e0d6dd91fec2eed descends directly from #40. This is private bundle provenance, not develop ancestry for the AI changes.

DATA db035b5d5acb90d7e75bab8d648d23b3c065e94d follows 256d03b749e47ce0f085831e21af72b0c41bbe42. Extracting the DATA archive with core.autocrlf=false preserved Git bytes. The first local archive failed byte comparison, so it was excluded. All Python files in the fresh awid3_csv_derived module matched the DATA blobs. The actor-specific training pin 0a2f794f8a1715d0792c10c0906421c8e8ce5f6c resolves locally. Training was not repeated.

| Object | SHA-256 |
|---|---|
| Original frozen state | 19c6b235cf5f9a01f8983371e61a99f887d6810767fa2e86228572276def21d5 |
| AI offline_wave2.py | a30a297f319654d92dff69684a1c68d45e6665f28263668877c356b7593dbc98 |
| PREPROCESSING_PARITY_RESULTS.json | ed52785314c42d07121675f9864a37d907b2d66a3b6ffab5a6c1ea9e9424370f |
| Ordered Raw9 bytes | afd3daa34d5e1ef32e5bf166ea17b8269fc8fdaa54fab04cce7931a7c8f12922 |
| Prepared71 bytes | e07df10d5bf4ec4e041ebc684a7e0551940a71b1ce66016f536f0c0bc5a9bf95 |

## VERIFIED execution

Local Windows CPython 3.11.18, NumPy 2.4.6. Producer Python 3.11.9 and TShark 4.4.8 were not reproduced. Run from the repository root in the APP test environment with the authorized ZIP outside Git.

```powershell
python -B docs/passive-monitoring/wave3/verify_projection.py "$HOME/Downloads/WAVE2-INDEPENDENT-REPRODUCTION.zip"
python -B -m pytest tests/api/test_replay_repository.py -p no:cacheprovider -q
```

[Verifier](verify_projection.py) exit 0. Parsed the existing sparse results, restored their recorded positions and checked their original dense digest before comparison. The unchanged APP m2_preflight.transform returned 65/65 byte-identical rows, maximum absolute delta 0.0, little-endian float64, ordered pair-00 through pair-63 then repeat-05. Raw input bytes stayed unchanged. All 9 input and 71 output names matched in order, with TRAIN_ONLY ALL state for 9,703,916 rows and the multiclass order. Nine deleted-column and nine NaN probes were rejected. The verifier enforces pins and names outside the numeric function. This does not establish those checks in a passive runtime.

Separately, on the exact DATA archive with its root first on the Python import path, load only the hash-verified AI module with a non-main module name. Call check(state_bytes) on frozen/state.json and compare every returned key with the supplied results JSON. Exit 0, 65 positives and 97 rejections including state tampering matched. The original DATA checks were used here to bind APP inputs to the original harness instead of relying on reconstructed mutations. The complete CLI, its model verify step and frame generation were NOT RUN. No new expected outputs were accepted as an oracle.

Repository regression exit 0, four synthetic tests passed. Atomic commit, idempotent retry, conflicting hashes, rollback and retained prefix were covered. Reused [APP isolation evidence](../../app/wave2/OFFLINE_TEST_REPORT.md) for nine tests at the approved APP tree, including database separation and suppression of staged fields. No new private E2E, crash cleanup, UI or transaction provenance verification. Those remain NOT RUN for passive input.

## BLOCKED artifact and integration review

The two recorded manifest IDs match [APP registry](../../../src/api/awid3_preflight.py). [Adapter](../../../src/api/awid3_adapter.py) contains expected loaded fingerprints. These pins are expectations only. The ZIP lacks both manifests, task state copies, reference probabilities and both UBJs. No private export was located in the project or Downloads search. The observed state and synthetic outputs cannot authenticate weights. Per-task order, hashes, loaded fingerprints, label and probability parity remain NOT RUN. The expected contract uses Normal/Attack and the ordered 14-class list. Compare ordered labels and all probabilities to authenticated task references per the [runbook](../../app/APP_AWID3_EXPERIMENTAL_RUNBOOK.md) only in the authorized environment.

Target only: isolated authorized source → validation → Raw9 → frozen projection → qualified model → separate FastAPI service → isolated SQLite → separately labeled Streamlit view. Existing replay approval covers no passive input. No routing to replay, writes or inference. Independent APP acceptance remains BLOCKED pending approved external oracle, tolerance, scope and actual adapter enforcement.
