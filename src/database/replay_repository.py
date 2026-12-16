"""Atomic SQLite persistence for experimental CSV replay runs and events."""

import json
import re
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone

from src.api.schemas import CreateDetectionEvent, DetectionEvent
from src.database.repository import (
    EventRepository,
    _decode,
    _utc_text,
)

_SHA256 = re.compile(r"[0-9a-f]{64}")
_REPLAY_ID = re.compile(r"[0-9a-f]{32}")
_MAX_PAYLOAD_BYTES = 1024 * 1024
_MAX_BATCH_ROWS = 256


class ReplayConflict(Exception):
    """A replay operation conflicts with already committed immutable rows."""


class ReplayNotFound(Exception):
    """The requested replay does not exist."""


class ReplayPayloadUnavailable(Exception):
    """The replay payload was released after successful completion."""


class ReplayRepository(EventRepository):
    """Replay persistence sharing the application's existing SQLite database."""

    def create_replay(
        self,
        *,
        replay_id: str,
        input_source: str,
        input_mode: str,
        csv_sha256: str,
        total_rows: int,
        provenance: Mapping[str, object],
        csv_payload: bytes,
        stage_payload: bool = True,
    ) -> dict[str, object]:
        if not _REPLAY_ID.fullmatch(replay_id):
            raise ValueError("Invalid replay ID")
        if not isinstance(input_source, str) or not input_source.strip() or len(input_source) > 256:
            raise ValueError("Invalid replay input source")
        if input_mode not in {"raw", "prepared"}:
            raise ValueError("Invalid replay input mode")
        if not isinstance(csv_sha256, str) or not _SHA256.fullmatch(csv_sha256):
            raise ValueError("Invalid CSV checksum")
        if type(total_rows) is not int or not 1 <= total_rows <= 10_000:
            raise ValueError("Invalid replay row count")
        if not isinstance(provenance, Mapping):
            raise ValueError("Replay provenance must be an object")
        if type(csv_payload) is not bytes or not 1 <= len(csv_payload) <= _MAX_PAYLOAD_BYTES:
            raise ValueError("Invalid replay payload")
        try:
            provenance_json = json.dumps(
                dict(provenance), ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
            provenance_json.encode("utf-8")
        except (TypeError, ValueError, UnicodeError) as error:
            raise ValueError("Invalid replay provenance") from error

        now = _utc_text(datetime.now(timezone.utc))
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM replay_runs WHERE replay_id = ?", (replay_id,)
            ).fetchone():
                raise ReplayConflict("Replay ID already exists")
            db.execute(
                """
                INSERT INTO replay_runs (
                    replay_id, input_source, input_mode, csv_sha256, total_rows,
                    committed_rows, status, provenance_json, csv_payload,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, 'VALIDATED', ?, ?, ?, ?)
                """,
                (
                    replay_id, input_source, input_mode, csv_sha256, total_rows,
                    provenance_json, sqlite3.Binary(csv_payload) if stage_payload else None, now, now,
                ),
            )
        result = self.get_replay(replay_id)
        if result is None:
            raise RuntimeError("Replay disappeared after creation")
        return result

    def get_replay(self, replay_id: str) -> dict[str, object] | None:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT replay_id, input_source, input_mode, csv_sha256, total_rows,
                       committed_rows, status, provenance_json, created_at, updated_at,
                       failed_start_row, last_error_code
                FROM replay_runs WHERE replay_id = ?
                """,
                (replay_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            provenance = json.loads(row["provenance_json"])
            if not isinstance(provenance, dict):
                raise ValueError("provenance must be an object")
        except (ValueError, TypeError) as error:
            from src.database.repository import EventIntegrityError
            raise EventIntegrityError("Invalid stored replay provenance") from error
        values = dict(row)
        values.pop("provenance_json")
        values["provenance"] = provenance
        values["next_row"] = values["committed_rows"]
        return values

    def get_payload(self, replay_id: str) -> bytes:
        with self._connect() as db:
            row = db.execute(
                "SELECT csv_payload FROM replay_runs WHERE replay_id = ?", (replay_id,)
            ).fetchone()
        if row is None:
            raise ReplayNotFound("Replay not found")
        payload = row["csv_payload"]
        if payload is None:
            raise ReplayPayloadUnavailable("Completed replay payload has been released")
        if type(payload) is not bytes:
            payload = bytes(payload)
        return payload

    def get_committed_batch_for_range(
        self, replay_id: str, start_row: int, row_count: int
    ) -> list[DetectionEvent] | None:
        if type(start_row) is not int or start_row < 0 or type(row_count) is not int:
            raise ValueError("Invalid replay batch range")
        if not 1 <= row_count <= _MAX_BATCH_ROWS:
            raise ValueError("Replay batch must contain 1 to 256 rows")
        stop_row = start_row + row_count
        with self._connect() as db:
            replay = db.execute(
                "SELECT total_rows FROM replay_runs WHERE replay_id = ?", (replay_id,)
            ).fetchone()
            if replay is None:
                raise ReplayNotFound("Replay not found")
            if stop_row > replay["total_rows"]:
                raise ReplayConflict("Replay batch exceeds the validated file")
            mappings = db.execute(
                """
                SELECT row_index, event_id, batch_start, batch_size
                FROM replay_event_rows
                WHERE replay_id = ? AND row_index >= ? AND row_index < ?
                ORDER BY row_index
                """,
                (replay_id, start_row, stop_row),
            ).fetchall()
            if not mappings:
                return None
            if len(mappings) != row_count or any(
                mapping["row_index"] != start_row + offset
                or mapping["batch_start"] != start_row
                or mapping["batch_size"] != row_count
                for offset, mapping in enumerate(mappings)
            ):
                raise ReplayConflict("Retry must match the original committed batch boundary")
            return self._load_events(db, mappings)

    @staticmethod
    def _load_events(db: sqlite3.Connection, mappings: Sequence[sqlite3.Row]) -> list[DetectionEvent]:
        events = []
        for mapping in mappings:
            row = db.execute(
                "SELECT * FROM detection_events WHERE event_id = ?", (mapping["event_id"],)
            ).fetchone()
            if row is None:
                from src.database.repository import EventIntegrityError
                raise EventIntegrityError("Replay mapping references a missing event")
            events.append(_decode(row))
        return events

    @staticmethod
    def _validate_batch_range(start_row: int, row_hashes: Sequence[str]) -> None:
        if type(start_row) is not int or start_row < 0:
            raise ValueError("Invalid replay batch start row")
        if not isinstance(row_hashes, (tuple, list)) or not 1 <= len(row_hashes) <= _MAX_BATCH_ROWS:
            raise ValueError("Replay batch must contain 1 to 256 row hashes")
        if any(not isinstance(value, str) or not _SHA256.fullmatch(value) for value in row_hashes):
            raise ValueError("Invalid replay row checksum")

    def get_committed_batch(
        self, replay_id: str, start_row: int, row_hashes: Sequence[str]
    ) -> list[DetectionEvent] | None:
        self._validate_batch_range(start_row, row_hashes)
        stop_row = start_row + len(row_hashes)
        with self._connect() as db:
            replay = db.execute(
                "SELECT total_rows FROM replay_runs WHERE replay_id = ?", (replay_id,)
            ).fetchone()
            if replay is None:
                raise ReplayNotFound("Replay not found")
            if stop_row > replay["total_rows"]:
                raise ReplayConflict("Replay batch exceeds the validated file")
            mappings = db.execute(
                """
                SELECT row_index, row_sha256, event_id, batch_start, batch_size
                FROM replay_event_rows
                WHERE replay_id = ? AND row_index >= ? AND row_index < ?
                ORDER BY row_index
                """,
                (replay_id, start_row, stop_row),
            ).fetchall()
            if not mappings:
                return None
            if len(mappings) != len(row_hashes):
                raise ReplayConflict("Replay batch partially overlaps committed rows")
            for offset, mapping in enumerate(mappings):
                if (
                    mapping["row_index"] != start_row + offset
                    or mapping["row_sha256"] != row_hashes[offset]
                    or mapping["batch_start"] != start_row
                    or mapping["batch_size"] != len(row_hashes)
                ):
                    raise ReplayConflict("Replay batch differs from committed rows")
            return self._load_events(db, mappings)

    def commit_batch(
        self,
        *,
        replay_id: str,
        start_row: int,
        row_hashes: Sequence[str],
        events: Sequence[DetectionEvent],
    ) -> tuple[list[DetectionEvent], dict[str, object]]:
        self._validate_batch_range(start_row, row_hashes)
        if not isinstance(events, (tuple, list)) or len(events) != len(row_hashes):
            raise ValueError("Replay batch requires one event per row")

        prepared: list[tuple[DetectionEvent, dict[str, object]]] = []
        for offset, event in enumerate(events):
            try:
                normalized = CreateDetectionEvent.model_validate(
                    event.model_dump() if isinstance(event, DetectionEvent) else event
                )
                expected_id = f"replay/{replay_id}/{start_row + offset}"
                if normalized.event_id != expected_id:
                    raise ValueError("Replay event ID does not match its row")
                values = normalized.model_dump()
                values["timestamp"] = _utc_text(normalized.timestamp)
                values["details"] = json.dumps(
                    normalized.details, ensure_ascii=False, allow_nan=False
                )
                for value in values.values():
                    if isinstance(value, str):
                        value.encode("utf-8")
            except (ValueError, TypeError, OverflowError) as error:
                from src.database.repository import InvalidEventError
                raise InvalidEventError("Replay event cannot be stored") from error
            prepared.append((normalized, values))

        stop_row = start_row + len(row_hashes)
        now = _utc_text(datetime.now(timezone.utc))
        saved: list[DetectionEvent] = []
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            replay = db.execute(
                """
                SELECT total_rows, committed_rows, status
                FROM replay_runs WHERE replay_id = ?
                """,
                (replay_id,),
            ).fetchone()
            if replay is None:
                raise ReplayNotFound("Replay not found")
            if stop_row > replay["total_rows"]:
                raise ReplayConflict("Replay batch exceeds the validated file")

            existing = db.execute(
                """
                SELECT row_index, row_sha256, event_id, batch_start, batch_size
                FROM replay_event_rows
                WHERE replay_id = ? AND row_index >= ? AND row_index < ?
                ORDER BY row_index
                """,
                (replay_id, start_row, stop_row),
            ).fetchall()
            if existing:
                if len(existing) != len(row_hashes):
                    raise ReplayConflict("Replay batch partially overlaps committed rows")
                for offset, mapping in enumerate(existing):
                    if (
                        mapping["row_index"] != start_row + offset
                        or mapping["row_sha256"] != row_hashes[offset]
                        or mapping["batch_start"] != start_row
                        or mapping["batch_size"] != len(row_hashes)
                    ):
                        raise ReplayConflict("Replay batch differs from committed rows")
                saved = self._load_events(db, existing)
                run = self._replay_row(db, replay_id)
                return saved, run

            if start_row != replay["committed_rows"]:
                raise ReplayConflict("Replay batch must start at the next uncommitted row")
            if replay["status"] not in {"VALIDATED", "RUNNING", "PARTIAL"}:
                raise ReplayConflict("Replay is not accepting new batches")

            for offset, (event, values) in enumerate(prepared):
                row = db.execute(
                    """
                    INSERT INTO detection_events (
                        event_id, timestamp, source, predicted_label, confidence,
                        model_name, model_version, alert, details
                    ) VALUES (
                        :event_id, :timestamp, :source, :predicted_label, :confidence,
                        :model_name, :model_version, :alert, :details
                    ) RETURNING *
                    """,
                    values,
                ).fetchone()
                if row is None:
                    from src.database.repository import EventIntegrityError
                    raise EventIntegrityError("SQLite did not return the replay event")
                db.execute(
                    """
                    INSERT INTO replay_event_rows (
                        replay_id, row_index, row_sha256, event_id, batch_start, batch_size
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        replay_id, start_row + offset, row_hashes[offset],
                        event.event_id, start_row, len(row_hashes),
                    ),
                )
                saved.append(_decode(row))

            committed = replay["committed_rows"] + len(row_hashes)
            status = "COMPLETED" if committed == replay["total_rows"] else "RUNNING"
            db.execute(
                """
                UPDATE replay_runs
                SET committed_rows = ?, status = ?, updated_at = ?,
                    csv_payload = CASE WHEN ? = 'COMPLETED' THEN NULL ELSE csv_payload END,
                    failed_start_row = NULL, last_error_code = NULL
                WHERE replay_id = ?
                """,
                (committed, status, now, status, replay_id),
            )
            run = self._replay_row(db, replay_id)
        return saved, run

    @staticmethod
    def _replay_row(db: sqlite3.Connection, replay_id: str) -> dict[str, object]:
        row = db.execute(
            """
            SELECT replay_id, input_source, input_mode, csv_sha256, total_rows,
                   committed_rows, status, provenance_json, created_at, updated_at,
                   failed_start_row, last_error_code
            FROM replay_runs WHERE replay_id = ?
            """,
            (replay_id,),
        ).fetchone()
        if row is None:
            raise ReplayNotFound("Replay not found")
        try:
            provenance = json.loads(row["provenance_json"])
            if not isinstance(provenance, dict):
                raise ValueError("provenance must be an object")
        except (ValueError, TypeError) as error:
            from src.database.repository import EventIntegrityError
            raise EventIntegrityError("Invalid stored replay provenance") from error
        values = dict(row)
        values.pop("provenance_json")
        values["provenance"] = provenance
        values["next_row"] = values["committed_rows"]
        return values

    def mark_batch_failure(self, replay_id: str, start_row: int, error_code: str) -> dict[str, object]:
        if type(start_row) is not int or start_row < 0:
            raise ValueError("Invalid replay batch start row")
        if not isinstance(error_code, str) or not re.fullmatch(r"[A-Z0-9_]{1,64}", error_code):
            raise ValueError("Invalid replay error code")
        now = _utc_text(datetime.now(timezone.utc))
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            replay = db.execute(
                "SELECT committed_rows, status FROM replay_runs WHERE replay_id = ?",
                (replay_id,),
            ).fetchone()
            if replay is None:
                raise ReplayNotFound("Replay not found")
            if replay["status"] == "COMPLETED":
                raise ReplayConflict("Completed replay cannot be failed")
            status = "PARTIAL" if replay["committed_rows"] else "FAILED"
            db.execute(
                """
                UPDATE replay_runs
                SET status = ?, updated_at = ?, failed_start_row = ?, last_error_code = ?
                WHERE replay_id = ?
                """,
                (status, now, start_row, error_code, replay_id),
            )
            return self._replay_row(db, replay_id)
