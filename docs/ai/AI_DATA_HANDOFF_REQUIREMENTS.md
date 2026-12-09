# DATA handoff for Feature Fusion

For the experimental transform, also provide `preprocessing_state.experimental.json`, its checksum and exact load invocation, the matching mapping checksum, and the fit scope and transformed schema. See [experimental integration status](AI_EXPERIMENTAL_PREPROCESSOR_INTEGRATION.md).

- DATA supplies the exact Git SHA, mapping JSON, mapping report, capture provenance report and the verified Normal label with evidence. Include approved dataset identity, source, release, block/file inventory and checksums. Preserve the existing 16-feature order and code mapping.
- For Block 50/100/200, identify permitted and trusted local PKLs and the approved loader. A bounded, deterministic file/row selection per block is sufficient for technical smoke. If the loader materializes entire files, document the memory footprint first. A checksum alone does not authorize pickle deserialization.
- Publish raw and transformed schemas, finite/missing-value policy and explicit feature and label boundaries. Supply a fitted transform only after its version, serialization, fit scope and trusted provenance are known. At inference transform once. Validate post-transform order and dtype before internal model dtype conversion.
- DATA and the group approve split design only after assessing overlap, duplicate/conflicting labels and missing capture/session IDs. Preserve Test for the final approved evaluation. Keep all smoke records outside official splits and reports.
- S0 needs agreement on Predictor metadata, ordered canonical labels, explicit synthetic-training provenance for real-input smoke, omitted or null confidence, independent anomaly signal, event source and persistence, threshold comparator and error mapping. APP owns event ID, timestamp and alert decisions.
