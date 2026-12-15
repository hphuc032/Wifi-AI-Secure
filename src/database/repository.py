"""SQLite persistence for validated application events."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

from src.api.event_summary import DailyEventCount, DistributionEntry, EventSummary
from src.api.schemas import CreateDetectionEvent, DetectionEvent

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
MAX_OFFSET = 2**63 - 1
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class DatabaseError(Exception):
    """SQLite operation failed."""


class DatabaseUnavailable(DatabaseError):
    """Storage is inaccessible or temporarily unable to service the operation."""


class EventIntegrityError(DatabaseError):
    """A persisted row or a write violated an integrity requirement."""


class DuplicateEventError(EventIntegrityError):
    """An event with this ID already exists."""


class InvalidEventError(ValueError):
    """The provided event cannot be represented in storage."""


def _utc_text(timestamp: datetime) -> str:
    if timestamp.utcoffset() is None:
        raise ValueError("Timestamp requires an explicit offset")
    return timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _decode(row: sqlite3.Row) -> DetectionEvent:
    values = dict(row)
    try:
        values["alert"] = bool(values["alert"])
        values["details"] = json.loads(values["details"])
        event = DetectionEvent.model_validate(values)
        return event.model_copy(update={"timestamp": event.timestamp.astimezone(timezone.utc)})
    except (ValueError, OverflowError) as error:
        raise EventIntegrityError("Invalid stored event") from error


class EventRepository:
    def __init__(self, path: Path) -> None:
        if not path.is_absolute():
            raise ValueError("SQLite path must be absolute")
        self.path = path

    @contextmanager
    def _connect(self, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        mode = "rwc" if create else "rw"
        try:
            with closing(sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                with db:
                    yield db
        except sqlite3.IntegrityError as error:
            raise EventIntegrityError("SQLite integrity check failed") from error
        except sqlite3.Error as error:
            if (getattr(error, "sqlite_errorcode", 0) & 0xFF) in {
                sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_CANTOPEN,
                sqlite3.SQLITE_IOERR, sqlite3.SQLITE_READONLY, sqlite3.SQLITE_FULL,
                sqlite3.SQLITE_PERM,
            }:
                raise DatabaseUnavailable("SQLite unavailable") from error
            raise DatabaseError("SQLite operation failed") from error

    def initialize_database(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            schema = SCHEMA_PATH.read_text(encoding="utf-8")
        except OSError as error:
            raise DatabaseUnavailable("Cannot prepare SQLite storage") from error
        with self._connect(create=True) as db:
            db.executescript("BEGIN IMMEDIATE;\n" + schema)
            # APP-01 allows mixed offsets. Normalize legacy rows atomically before listing.
            rows = db.execute(
                "SELECT rowid, timestamp FROM detection_events "
                "WHERE timestamp NOT GLOB '????-??-??T??:??:??.??????+00:00' ORDER BY rowid"
            )
            for row_id, timestamp in rows:
                try:
                    normalized = _utc_text(datetime.fromisoformat(timestamp))
                except (ValueError, OverflowError) as error:
                    raise EventIntegrityError("Invalid stored timestamp") from error
                db.execute(
                    "UPDATE detection_events SET timestamp = ? WHERE rowid = ?",
                    (normalized, row_id),
                )

    def insert_event(self, event: DetectionEvent) -> DetectionEvent:
        try:
            # Revalidate even constructed or mutated instances before opening SQLite.
            event = CreateDetectionEvent.model_validate(dict(event))
            values = event.model_dump()
            values["timestamp"] = _utc_text(event.timestamp)
            values["details"] = json.dumps(event.details, ensure_ascii=False, allow_nan=False)
            for value in values.values():
                if isinstance(value, str):
                    value.encode("utf-8")
        except (ValueError, OverflowError) as error:
            raise InvalidEventError("Event cannot be stored") from error

        with self._connect() as db:
            try:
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
            except sqlite3.IntegrityError as error:
                if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY:
                    raise DuplicateEventError("Event ID already exists") from error
                raise
            if row is None:
                raise EventIntegrityError("SQLite did not return the inserted event")
            return _decode(row)

    def get_event(self, event_id: str) -> DetectionEvent | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM detection_events WHERE event_id = ?", (event_id,)
            ).fetchone()
            return None if row is None else _decode(row)

    def summarize_events(self, *, source: str | None = None) -> EventSummary:
        where = "" if source is None else " WHERE source = ?"
        parameters = () if source is None else (source,)
        with self._connect() as db:
            # A connection context does not start a transaction for SELECTs.
            db.execute("BEGIN")
            totals = db.execute(
                "SELECT COUNT(*) AS events, COALESCE(SUM(alert), 0) AS alerts "
                f"FROM detection_events{where}",
                parameters,
            ).fetchone()
            labels = db.execute(
                "SELECT predicted_label AS category, COUNT(*) AS count "
                f"FROM detection_events{where} GROUP BY predicted_label "
                "ORDER BY count DESC, category ASC",
                parameters,
            ).fetchall()
            sources = db.execute(
                "SELECT source AS category, COUNT(*) AS count "
                f"FROM detection_events{where} GROUP BY source "
                "ORDER BY count DESC, category ASC",
                parameters,
            ).fetchall()
            # Writes and legacy normalization store UTC text. Taking the date
            # prefix keeps the last microsecond of a day in its original bucket.
            days = db.execute(
                "SELECT substr(timestamp, 1, 10) AS day, COUNT(*) AS events, SUM(alert) AS alerts "
                f"FROM detection_events{where} GROUP BY day ORDER BY day ASC",
                parameters,
            ).fetchall()

        timeline = []
        for row in days:
            try:
                day = date.fromisoformat(row["day"])
                if day.isoformat() != row["day"]:
                    raise ValueError("Noncanonical stored day")
            except ValueError as error:
                raise EventIntegrityError("Invalid stored event day") from error
            timeline.append(DailyEventCount(
                date=day, total_events=row["events"], total_alerts=row["alerts"]
            ))
        events, alerts = totals["events"], totals["alerts"]
        return EventSummary(
            total_events=events,
            total_alerts=alerts,
            non_alert_events=events - alerts,
            alert_rate=alerts / events if events else None,
            label_distribution=[DistributionEntry(**dict(row)) for row in labels],
            source_distribution=[DistributionEntry(**dict(row)) for row in sources],
            timeline=timeline,
        )

    def list_events(
        self,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
        *,
        predicted_label: str | None = None,
        alert: bool | None = None,
    ) -> list[DetectionEvent]:
        if not 1 <= limit <= MAX_LIMIT or not 0 <= offset <= MAX_OFFSET:
            raise ValueError("Invalid event page")

        conditions = []
        parameters: list[str | int] = []
        if predicted_label is not None:
            conditions.append("predicted_label = ?")
            parameters.append(predicted_label)
        if alert is not None:
            conditions.append("alert = ?")
            parameters.append(int(alert))
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        with self._connect() as db:
            rows = db.execute(
                f"""
                SELECT * FROM detection_events {where}
                ORDER BY timestamp DESC, event_id DESC LIMIT ? OFFSET ?
                """,
                (*parameters, limit, offset),
            )
            return [_decode(row) for row in rows]
