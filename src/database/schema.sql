-- APP-04 uses the APP-01 table layout and constraints.
CREATE TABLE IF NOT EXISTS detection_events (
    event_id TEXT NOT NULL PRIMARY KEY CHECK (length(trim(event_id)) > 0),
    timestamp TEXT NOT NULL CHECK (length(trim(timestamp)) > 0),
    source TEXT NOT NULL CHECK (length(trim(source)) > 0),
    predicted_label TEXT NOT NULL CHECK (length(trim(predicted_label)) > 0),
    confidence REAL CHECK (confidence BETWEEN 0.0 AND 1.0),
    model_name TEXT NOT NULL CHECK (length(trim(model_name)) > 0),
    model_version TEXT NOT NULL CHECK (length(trim(model_version)) > 0),
    alert INTEGER NOT NULL CHECK (alert IN (0, 1)),
    details TEXT NOT NULL CHECK (
        CASE WHEN json_valid(details) THEN json_type(details) = 'object' ELSE 0 END
    )
) STRICT;


-- APP-12.2 experimental replay metadata and immutable staged CSV bytes.
CREATE TABLE IF NOT EXISTS replay_runs (
    replay_id TEXT NOT NULL PRIMARY KEY CHECK (
        length(replay_id) = 32 AND replay_id NOT GLOB '*[^0-9a-f]*'
    ),
    input_source TEXT NOT NULL CHECK (length(trim(input_source)) BETWEEN 1 AND 256),
    input_mode TEXT NOT NULL CHECK (input_mode IN ('raw', 'prepared')),
    csv_sha256 TEXT NOT NULL CHECK (
        length(csv_sha256) = 64 AND csv_sha256 NOT GLOB '*[^0-9a-f]*'
    ),
    total_rows INTEGER NOT NULL CHECK (total_rows BETWEEN 1 AND 10000),
    committed_rows INTEGER NOT NULL DEFAULT 0 CHECK (
        committed_rows >= 0 AND committed_rows <= total_rows
    ),
    status TEXT NOT NULL CHECK (
        status IN ('VALIDATED', 'RUNNING', 'PARTIAL', 'FAILED', 'COMPLETED')
    ),
    provenance_json TEXT NOT NULL CHECK (
        CASE WHEN json_valid(provenance_json)
        THEN json_type(provenance_json) = 'object' ELSE 0 END
    ),
    csv_payload BLOB CHECK (
        csv_payload IS NULL OR length(csv_payload) BETWEEN 1 AND 1048576
    ),
    created_at TEXT NOT NULL CHECK (length(trim(created_at)) > 0),
    updated_at TEXT NOT NULL CHECK (length(trim(updated_at)) > 0),
    failed_start_row INTEGER CHECK (failed_start_row IS NULL OR failed_start_row >= 0),
    last_error_code TEXT,
    CHECK (status != 'COMPLETED' OR committed_rows = total_rows),
    CHECK (status NOT IN ('VALIDATED', 'FAILED') OR committed_rows = 0)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_replay_runs_status_updated
    ON replay_runs(status, updated_at DESC);

CREATE TABLE IF NOT EXISTS replay_event_rows (
    replay_id TEXT NOT NULL,
    row_index INTEGER NOT NULL CHECK (row_index >= 0),
    row_sha256 TEXT NOT NULL CHECK (
        length(row_sha256) = 64 AND row_sha256 NOT GLOB '*[^0-9a-f]*'
    ),
    event_id TEXT NOT NULL UNIQUE,
    batch_start INTEGER NOT NULL CHECK (batch_start >= 0),
    batch_size INTEGER NOT NULL CHECK (batch_size BETWEEN 1 AND 256),
    PRIMARY KEY (replay_id, row_index),
    CHECK (row_index >= batch_start AND row_index < batch_start + batch_size),
    FOREIGN KEY (replay_id) REFERENCES replay_runs(replay_id) ON DELETE CASCADE,
    FOREIGN KEY (event_id) REFERENCES detection_events(event_id) ON DELETE RESTRICT
) STRICT;

CREATE INDEX IF NOT EXISTS idx_replay_event_rows_event
    ON replay_event_rows(event_id);
