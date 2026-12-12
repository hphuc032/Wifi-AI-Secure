# AI Model Artifact Loader — XGBoost EXPERIMENTAL

APP uses `src.models.model_artifact.load_verified_replay_bundle`. See
[the handoff](AI_APP12_RUNTIME_HANDOFF.md) for setup, lifecycle and test evidence.

## Startup boundary

The server operator controls all four paths. Use a read-only manifest store with a separate
publisher from the artifact writer. Never accept a replay request, an uploaded manifest,
caller_attestation or an internal artifact digest as a trust anchor. If the distribution channel
is shared, verify a signature against an independently pinned key before calling the loader.
The loader cannot enforce filesystem ACLs or authenticate the publisher.

[Manifest template](TRUSTED_MODEL_MANIFEST.example.json) has null digests and must fail until
the publisher supplies real values. Require exact keys, no duplicates, lowercase SHA-256,
a single filename, synthetic training_source, null training_evidence, EXPERIMENTAL fit scope
and execution mode. A seed/config and fitted state do not independently establish training history.

1. Read the startup profile once at module import. Default xgboost. Reject unknown profiles
   and families. RandomForest disk loading stays blocked in all profiles. FeedForward is
   available only to the separate full-regression test process. Never enable it for APP.
2. Bound the read to 128 MiB plus one sentinel byte. Match artifact_file_sha256 against
   the exact byte buffer before parsing. Format wifi-ai-model-v1 contains magic, JSON
   family/provenance header and the pinned XGBoost writer's native CPU UBJ payload.
   A prefix check excludes alternate formats but cannot validate arbitrary untrusted UBJ.
   Only deploy operator-approved exports from save_model_artifact(path, fitted_model).
3. Check provenance, seed, configuration, feature/class order, backend dimensions and
   class IDs. Compare model_artifact_sha256 to the wifi-ai-loaded-model-v1 fingerprint
   of the restored model. This remains the existing wire identity. Reject drift on upgrades.
4. Verify mapping and preprocessing hashes after CRLF to LF normalization. Load those
   verified bytes through DATA. Require mapping/schema 1.0, state format 2, ordered
   float64 raw features, 14 labels including Normal and matching transformed model order.
   Recheck the isolated model copy under the bundle lock. No fit, download or fallback.

The model_artifact registry previously imported FeedForward at module scope. The bundle
also evaluated the FeedForward union eagerly and the fixture imported the adapter globally.
The disk policy now precedes decoder dispatch. Type-only references and exact class checks
against an already loaded module avoid importing Torch during XGBoost fingerprinting.
The model package has no eager package initializer. ExperimentalPredictor imports DATA
when binding the bundle. RF adapter uses sklearn, with skops needed only for RF export.
The lock protects synchronous bundle operations, not arbitrary code running in the same process.
