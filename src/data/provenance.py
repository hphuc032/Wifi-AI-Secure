"""Original-source evidence and release-local block coordinates."""

from dataclasses import dataclass

VERIFIED = "VERIFIED"
INFERRED = "INFERRED"
UNRESOLVED = "UNRESOLVED"

@dataclass(frozen=True)
class BlockProvenance:
    source_dataset: str
    dataset_version: str
    source_file: str
    block_size: int
    block_index: int
    source_capture_id: str | None = None
    source_session_id: str | None = None
    source_start_row: int | None = None
    source_end_row: int | None = None
    source_sequence_id: str | None = None
    provenance_status: str = UNRESOLVED
    evidence: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.source_file or self.block_index < 0 or self.block_size < 1:
            raise ValueError("Block provenance requires a file and valid coordinates")
        if self.provenance_status not in (VERIFIED, INFERRED, UNRESOLVED):
            raise ValueError("Unknown provenance status")
        source_fields = (self.source_capture_id, self.source_session_id, self.source_start_row,
                         self.source_end_row, self.source_sequence_id)
        if any(value is not None for value in source_fields):
            if self.provenance_status == UNRESOLVED or not self.evidence:
                raise ValueError("Source identities and offsets require evidence")
