import sqlite3
from contextlib import closing

import pytest

from src.api.schemas import DetectionEvent
from src.database.replay_repository import (
    ReplayConflict,
    ReplayPayloadUnavailable,
    ReplayRepository,
)
from src.database.repository import EventIntegrityError


REPLAY_ID = "a" * 32
PAYLOAD = b"feature_00\n1.0\n2.0\n"


@pytest.fixture
def repository(tmp_path):
    result = ReplayRepository(tmp_path / "replays.sqlite3")
    result.initialize_database()
    result.create_replay(
        replay_id=REPLAY_ID,
        input_source="synthetic_fixture",
        input_mode="raw",
        csv_sha256="b" * 64,
        total_rows=2,
        provenance={"mode": "EXPERIMENTAL"},
        csv_payload=PAYLOAD,
    )
    return result


def event(row_index):
    return DetectionEvent(
        event_id=f"replay/{REPLAY_ID}/{row_index}",
        timestamp="2026-12-10T00:00:00Z",
        source="synthetic_fixture",
        predicted_label="BENIGN_FIXTURE",
        model_name="fixture_model",
        model_version="0.1",
        alert=False,
        details={"fixture": True},
    )


def test_batch_commit_is_atomic_and_retry_is_idempotent(repository):
    hashes = ["1" * 64, "2" * 64]
    events = [event(0), event(1)]

    saved, run = repository.commit_batch(
        replay_id=REPLAY_ID, start_row=0, row_hashes=hashes, events=events
    )
    assert [item.event_id for item in saved] == [item.event_id for item in events]
    assert run["status"] == "COMPLETED"
    assert run["committed_rows"] == 2

    existing = repository.get_committed_batch(REPLAY_ID, 0, hashes)
    assert existing == saved
    retried, unchanged = repository.commit_batch(
        replay_id=REPLAY_ID, start_row=0, row_hashes=hashes, events=events
    )
    assert retried == saved
    assert unchanged["committed_rows"] == 2
    assert {item.event_id for item in repository.list_events()} == {
        "replay/" + REPLAY_ID + "/0",
        "replay/" + REPLAY_ID + "/1",
    }
    with pytest.raises(ReplayPayloadUnavailable):
        repository.get_payload(REPLAY_ID)
    assert repository.get_committed_batch_for_range(REPLAY_ID, 0, 2) == saved


def test_changed_hash_and_partial_overlap_are_conflicts(repository):
    hashes = ["1" * 64, "2" * 64]
    repository.commit_batch(
        replay_id=REPLAY_ID, start_row=0, row_hashes=hashes, events=[event(0), event(1)]
    )
    with pytest.raises(ReplayConflict):
        repository.get_committed_batch(REPLAY_ID, 0, ["9" * 64, hashes[1]])
    with pytest.raises(ReplayConflict):
        repository.get_committed_batch(REPLAY_ID, 1, [hashes[1]])


def test_trigger_failure_rolls_back_events_mappings_and_progress(repository):
    with closing(sqlite3.connect(repository.path)) as db, db:
        db.executescript(
            """
            CREATE TRIGGER fail_second_replay_event
            BEFORE INSERT ON detection_events
            WHEN NEW.event_id = 'replay/""" + REPLAY_ID + """/1'
            BEGIN
                SELECT RAISE(FAIL, 'private trigger detail');
            END;
            """
        )

    with pytest.raises(EventIntegrityError):
        repository.commit_batch(
            replay_id=REPLAY_ID,
            start_row=0,
            row_hashes=["1" * 64, "2" * 64],
            events=[event(0), event(1)],
        )

    run = repository.get_replay(REPLAY_ID)
    assert run["committed_rows"] == 0
    assert run["status"] == "VALIDATED"
    assert repository.list_events() == []
    with closing(sqlite3.connect(repository.path)) as db, db:
        assert db.execute("SELECT COUNT(*) FROM replay_event_rows").fetchone() == (0,)
    repository.path.unlink()


def test_partial_failure_preserves_committed_prefix(repository):
    repository.commit_batch(
        replay_id=REPLAY_ID,
        start_row=0,
        row_hashes=["1" * 64],
        events=[event(0)],
    )
    run = repository.mark_batch_failure(REPLAY_ID, 1, "PREDICTOR_FAILED")
    assert run["status"] == "PARTIAL"
    assert run["committed_rows"] == 1
    assert run["next_row"] == 1
    assert len(repository.list_events()) == 1
