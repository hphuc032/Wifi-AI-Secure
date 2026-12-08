-- APP-01 draft. Apply manually to an isolated database for schema tests.
CREATE TABLE detection_events (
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
