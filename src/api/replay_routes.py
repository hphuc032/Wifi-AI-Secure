"""Experimental CSV replay API. All writes are isolated from APP-11 inference."""

import hashlib
from collections.abc import Mapping, Sequence
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError, model_validator

from src.api.replay_runtime import IdentityMismatch, ReplayExecution
from src.api.schemas import CreateDetectionEvent, DetectionEvent, NonBlankString
from src.app.csv_replay import CsvLimits, CsvValidationError, iter_validated_csv_batches
from src.database.repository import DatabaseError, DatabaseUnavailable
from src.database.replay_repository import (
    ReplayConflict,
    ReplayNotFound,
    ReplayPayloadUnavailable,
    ReplayRepository,
)
from src.api.routes import ExperimentalInferenceRoute

_SHA256 = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
_FEATURE_NAMES = tuple(f"feature_{index:02d}" for index in range(16))
MAX_MANIFEST_HEADER_BYTES = 8192

replay_router = APIRouter(route_class=ExperimentalInferenceRoute)


class ReplayFeatureColumn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: NonBlankString
    dtype: Literal["float64"]


class ReplayManifest(BaseModel):
    """Caller declaration; all artifact identities must be independently verified."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    input_source: Annotated[NonBlankString, Field(max_length=256)]
    input_mode: Literal["raw", "prepared"]
    feature_schema_version: Annotated[NonBlankString, Field(max_length=128)]
    feature_columns: tuple[ReplayFeatureColumn, ...] = Field(min_length=1, max_length=32)
    feature_mapping_version: Annotated[NonBlankString, Field(max_length=64)]
    feature_mapping_sha256: _SHA256
    preprocessing_format_version: Annotated[StrictInt, Field(ge=1)]
    preprocessing_version: Annotated[NonBlankString, Field(max_length=128)]
    preprocessing_state_sha256: _SHA256
    fit_scope: Literal["EXPERIMENTAL"]
    model_name: Annotated[NonBlankString, Field(max_length=128)]
    model_version: Annotated[NonBlankString, Field(max_length=128)]
    model_artifact_sha256: _SHA256
    training_source_declared: Annotated[NonBlankString, Field(max_length=256)]
    caller_attestation: Annotated[str, Field(strict=True, max_length=1024)] | None = None

    @model_validator(mode="after")
    def validate_feature_contract(self) -> "ReplayManifest":
        actual = tuple((column.name, column.dtype) for column in self.feature_columns)
        expected = tuple((name, "float64") for name in _FEATURE_NAMES)
        if actual != expected:
            raise ValueError("Replay manifest must declare feature_00 through feature_15 as float64")
        if self.feature_mapping_version != "1.0" or self.feature_schema_version != "1.0":
            raise ValueError("Unsupported experimental Feature Mapping version")
        return self


class VerifiedReplayProvenance(BaseModel):
    """Values returned by a trusted verifier reading the actual loaded artifacts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    feature_mapping_version: NonBlankString
    feature_mapping_sha256: _SHA256
    preprocessing_format_version: StrictInt
    preprocessing_version: NonBlankString
    preprocessing_state_sha256: _SHA256
    fit_scope: Literal["EXPERIMENTAL"]
    model_artifact_sha256: _SHA256
    model_name: NonBlankString
    model_version: NonBlankString
    feature_schema_version: NonBlankString


def _execution(request: Request) -> ReplayExecution:
    execution = request.app.state.replay_execution
    if execution is None:
        raise HTTPException(503, "Experimental replay runtime unavailable")
    return execution


def _identity_error() -> HTTPException:
    return HTTPException(409, {"error_code": "BUNDLE_IDENTITY_MISMATCH",
                               "message": "Experimental replay identity mismatch"})


def _verified(projection, manifest: ReplayManifest) -> VerifiedReplayProvenance:
    verified = getattr(type(manifest), "provenance_type", VerifiedReplayProvenance).model_validate(projection)
    if any(getattr(manifest, key) != value for key, value in verified.model_dump().items()):
        raise ValueError("Manifest mismatch")
    return verified


class ReplayBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_row: Annotated[StrictInt, Field(ge=0)]
    row_count: Annotated[StrictInt, Field(ge=1, le=256)]


class ReplayCreated(BaseModel):
    replay_id: str
    csv_sha256: str
    total_rows: int
    input_mode: str
    status: str
    provenance: dict[str, object]


class ReplayBatchResponse(BaseModel):
    replay_id: str
    status: str
    committed_rows: int
    total_rows: int
    next_row: int
    events: list[DetectionEvent]


class ReplayStatusResponse(BaseModel):
    replay_id: str
    input_source: str
    input_mode: str
    csv_sha256: str
    total_rows: int
    committed_rows: int
    next_row: int
    status: str
    provenance: dict[str, object]
    created_at: str
    updated_at: str
    failed_start_row: int | None = None
    last_error_code: str | None = None


def _repository(request: Request) -> ReplayRepository:
    if error_type := getattr(request.app.state, "database_startup_error", None):
        raise error_type("Event storage initialization failed")
    return request.app.state.replay_repository


def _manifest_from_header(value: str, schema=ReplayManifest) -> ReplayManifest:
    if len(value.encode("utf-8")) > MAX_MANIFEST_HEADER_BYTES:
        raise HTTPException(413, "Replay manifest too large")
    try:
        return schema.model_validate_json(value)
    except (ValidationError, ValueError, UnicodeError):
        raise HTTPException(422, "Invalid replay manifest") from None


def _csv_schema(manifest: ReplayManifest) -> tuple[tuple[str, str], ...]:
    return tuple((column.name, "float") for column in manifest.feature_columns)


def _validate_complete_csv(payload: bytes, manifest: ReplayManifest) -> int:
    if type(payload) is not bytes:
        raise HTTPException(422, "Invalid CSV payload")
    if len(payload) > 1024 * 1024:
        raise HTTPException(413, "CSV payload too large")
    if not payload:
        raise HTTPException(422, "CSV payload is empty")
    rows = 0
    try:
        for batch in iter_validated_csv_batches(
            BytesIO(payload), _csv_schema(manifest), limits=getattr(type(manifest), "limits", CsvLimits())
        ):
            rows += len(batch)
    except CsvValidationError as error:
        raise HTTPException(422, str(error)) from None
    if not rows:
        raise HTTPException(422, "CSV has no data rows")
    return rows


def _row_hashes(payload: bytes, start_row: int, row_count: int) -> list[str]:
    stream = BytesIO(payload)
    if not stream.readline():
        raise HTTPException(422, "CSV header is missing")
    for _ in range(start_row):
        if not stream.readline():
            raise HTTPException(422, "CSV row range is invalid")
    hashes = []
    for _ in range(row_count):
        raw = stream.readline()
        if not raw:
            raise HTTPException(422, "CSV row range is invalid")
        hashes.append(hashlib.sha256(raw).hexdigest())
    return hashes


def _extract_rows(
    payload: bytes, manifest: ReplayManifest, start_row: int, row_count: int
) -> tuple[tuple[tuple[int | float, ...], ...], list[str]]:
    stop_row = start_row + row_count
    selected: list[tuple[int | float, ...]] = []
    row_index = 0
    try:
        for batch in iter_validated_csv_batches(
            BytesIO(payload), _csv_schema(manifest), limits=getattr(type(manifest), "limits", CsvLimits())
        ):
            for row in batch:
                if start_row <= row_index < stop_row:
                    selected.append(row)
                row_index += 1
    except CsvValidationError:
        raise HTTPException(409, "Staged replay CSV no longer matches its validated form") from None
    if len(selected) != row_count:
        raise HTTPException(422, "CSV row range is invalid")
    return tuple(selected), _row_hashes(payload, start_row, row_count)


def _event_for_row(
    event: DetectionEvent | Mapping[str, object],
    *,
    replay_id: str,
    row_index: int,
    manifest: ReplayManifest,
) -> DetectionEvent:
    values = event.model_dump() if isinstance(event, DetectionEvent) else dict(event)
    details = values.get("details")
    if not isinstance(details, dict):
        raise ValueError("Prediction event details must be an object")
    values["event_id"] = f"replay/{replay_id}/{row_index}"
    values["source"] = manifest.input_source
    values["details"] = dict(details) | {
        "replay": {
            "replay_id": replay_id,
            "row_index": row_index,
            "input_mode": manifest.input_mode,
            "execution_mode": "EXPERIMENTAL",
        }
    }
    if type(manifest) is not ReplayManifest and manifest.feature_schema_version == "m2-xgb/v1":
        values["details"]["model_artifact_sha256"] = manifest.model_artifact_sha256
        values["details"]["preprocessing_state_sha256"] = manifest.preprocessing_state_sha256
    normalized = CreateDetectionEvent.model_validate(values)
    if (normalized.model_name, normalized.model_version) != (
        manifest.model_name, manifest.model_version
    ):
        raise ValueError("Prediction model identity does not match replay manifest")
    return DetectionEvent.model_validate(normalized.model_dump())


@replay_router.post(
    "/experimental/replays", status_code=201, response_model=ReplayCreated
)
def create_experimental_replay(
    request: Request,
    csv_payload: Annotated[bytes, Body(media_type="text/csv")],
    manifest_header: Annotated[str, Header(alias="X-Replay-Manifest")],
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", pattern=r"^[0-9a-f]{32}$")
    ],
) -> ReplayCreated:
    execution = _execution(request)
    manifest = _manifest_from_header(manifest_header, getattr(execution, "manifest_type", ReplayManifest))
    total_rows = _validate_complete_csv(csv_payload, manifest)

    try:
        pin, projection = execution.pin()
        if pin["execution_mode"] != "EXPERIMENTAL":
            raise IdentityMismatch
        verified = _verified(projection, manifest)
        if hasattr(execution, "verify_csv"):
            execution.verify_csv(manifest, csv_payload, total_rows)
    except IdentityMismatch:
        raise _identity_error() from None
    except Exception:
        raise HTTPException(422, "Replay manifest verification failed") from None

    checksum = hashlib.sha256(csv_payload).hexdigest()
    replay_id = idempotency_key
    provenance = {
        "execution_mode": "EXPERIMENTAL",
        "transform_policy": (
            "TRANSFORM_ONCE_PER_RAW_BATCH"
            if manifest.input_mode == "raw" else "NO_TRANSFORM_FOR_PREPARED"
        ),
        "manifest": manifest.model_dump(mode="json"),
        "verified": verified.model_dump(mode="json"),
        "caller_attestation": {
            "value": manifest.caller_attestation,
            "trust": "CALLER_DECLARED_ONLY",
        },
    }
    repository = _repository(request)
    try:
        run = repository.create_replay(
            replay_id=replay_id,
            input_source=manifest.input_source,
            input_mode=manifest.input_mode,
            csv_sha256=checksum,
            total_rows=total_rows,
            provenance=provenance | {"bundle_identity": pin},
            csv_payload=csv_payload,
            stage_payload=not hasattr(execution, "reference_payload"),
        )
    except ReplayConflict:
        existing = repository.get_replay(replay_id)
        if (
            existing is None
            or existing["csv_sha256"] != checksum
            or existing["total_rows"] != total_rows
            or existing["input_mode"] != manifest.input_mode
            or existing["input_source"] != manifest.input_source
            or existing["provenance"] != (provenance | {"bundle_identity": pin})
        ):
            raise HTTPException(409, "Idempotency key conflicts with another replay") from None
        run = existing
    return ReplayCreated(
        replay_id=replay_id,
        csv_sha256=checksum,
        total_rows=total_rows,
        input_mode=manifest.input_mode,
        status=str(run["status"]),
        provenance=provenance,
    )


@replay_router.post(
    "/experimental/replays/{replay_id}/batches", response_model=ReplayBatchResponse
)
def replay_experimental_batch(
    replay_id: str, payload: ReplayBatchRequest, request: Request
) -> ReplayBatchResponse:
    repository = _repository(request)
    run = repository.get_replay(replay_id)
    if run is None:
        raise HTTPException(404, "Replay not found")
    if payload.start_row + payload.row_count > int(run["total_rows"]):
        raise HTTPException(422, "Replay batch exceeds the validated file")
    execution = _execution(request)
    try:
        provenance = run["provenance"]
        pin = provenance["bundle_identity"]
        expected = execution.restore(pin)
        manifest = getattr(execution, "manifest_type", ReplayManifest).model_validate(provenance["manifest"])
        verified = _verified(expected.app_provenance(), manifest)
        if (provenance["verified"] != verified.model_dump()
                or provenance["execution_mode"] != pin["execution_mode"]
                or manifest.input_mode != run["input_mode"]
                or manifest.input_source != run["input_source"]):
            raise IdentityMismatch
    except Exception:
        raise _identity_error() from None
    if run["status"] == "FAILED":
        raise HTTPException(409, "Failed replay requires an explicit reset policy")

    try:
        if run["status"] == "COMPLETED":
            existing = repository.get_committed_batch_for_range(
                replay_id, payload.start_row, payload.row_count
            )
            if existing is None:
                raise ReplayConflict("Completed replay retry does not match a committed batch")
            current = repository.get_replay(replay_id)
            return ReplayBatchResponse(
                replay_id=replay_id,
                status=str(current["status"]),
                committed_rows=int(current["committed_rows"]),
                total_rows=int(current["total_rows"]),
                next_row=int(current["next_row"]),
                events=existing,
            )
        if hasattr(execution, "reference_payload"):
            csv_payload = execution.reference_payload(manifest.input_mode)
        else:
            csv_payload = repository.get_payload(replay_id)
        if hashlib.sha256(csv_payload).hexdigest() != run["csv_sha256"]:
            raise HTTPException(409, "Staged replay checksum mismatch")
        if hasattr(execution, "verify_csv"):
            try:
                execution.verify_csv(manifest, csv_payload, int(run["total_rows"]))
            except ValueError:
                raise _identity_error() from None
        rows, hashes = _extract_rows(
            csv_payload, manifest, payload.start_row, payload.row_count
        )
        existing = repository.get_committed_batch(replay_id, payload.start_row, hashes)
        if existing is not None:
            current = repository.get_replay(replay_id)
            return ReplayBatchResponse(
                replay_id=replay_id,
                status=str(current["status"]),
                committed_rows=int(current["committed_rows"]),
                total_rows=int(current["total_rows"]),
                next_row=int(current["next_row"]),
                events=existing,
            )
        if payload.start_row != run["committed_rows"]:
            raise ReplayConflict("Replay batch must start at the next uncommitted row")
    except ReplayNotFound:
        raise HTTPException(404, "Replay not found") from None
    except ReplayConflict as error:
        raise HTTPException(409, str(error)) from None
    except ReplayPayloadUnavailable:
        raise HTTPException(409, "Replay payload is unavailable for this status") from None

    try:
        with execution.verified_batch(expected):
            feature_batch = execution.prepare_batch(
                manifest=manifest,
                rows=rows,
                replay_id=replay_id,
                start_row=payload.start_row,
            )
            produced = execution.inference.prepare_replay_events(
                feature_batch,
                source=manifest.input_source,
                replay_id=replay_id,
                start_row=payload.start_row,
            )
            if not isinstance(produced, Sequence) or isinstance(produced, (str, bytes, bytearray)):
                raise ValueError("Replay inference must return an ordered event sequence")
            if len(produced) != payload.row_count:
                raise ValueError("Replay inference output count mismatch")
            events = [
                _event_for_row(
                    event,
                    replay_id=replay_id,
                    row_index=payload.start_row + offset,
                    manifest=manifest,
                )
                for offset, event in enumerate(produced)
            ]
            if hasattr(execution, "validate_history"):
                execution.validate_history(events, manifest, replay_id, payload.start_row)
    except IdentityMismatch:
        raise _identity_error() from None
    except Exception:
        try:
            failed = repository.mark_batch_failure(
                replay_id, payload.start_row, "PREDICTOR_FAILED"
            )
        except Exception:
            failed = None
        detail = {
            "message": "Experimental replay batch failed",
            "replay_id": replay_id,
            "failed_start_row": payload.start_row,
            "error_code": "PREDICTOR_FAILED",
        }
        if failed is not None:
            detail.update({
                "status": failed["status"],
                "committed_rows": failed["committed_rows"],
                "total_rows": failed["total_rows"],
            })
        raise HTTPException(500, detail) from None

    try:
        saved, current = repository.commit_batch(
            replay_id=replay_id,
            start_row=payload.start_row,
            row_hashes=hashes,
            events=events,
        )
    except ReplayNotFound:
        raise HTTPException(404, "Replay not found") from None
    except ReplayConflict as error:
        raise HTTPException(409, str(error)) from None
    except DatabaseError as error:
        try:
            failed = repository.mark_batch_failure(
                replay_id, payload.start_row, "SQLITE_WRITE_FAILED"
            )
        except Exception:
            failed = None
        if failed is None:
            raise
        status_code = 503 if isinstance(error, DatabaseUnavailable) else 500
        raise HTTPException(status_code, {
            "message": "Experimental replay batch write failed",
            "replay_id": replay_id,
            "status": failed["status"],
            "committed_rows": failed["committed_rows"],
            "total_rows": failed["total_rows"],
            "failed_start_row": payload.start_row,
            "error_code": "SQLITE_WRITE_FAILED",
        }) from None

    return ReplayBatchResponse(
        replay_id=replay_id,
        status=str(current["status"]),
        committed_rows=int(current["committed_rows"]),
        total_rows=int(current["total_rows"]),
        next_row=int(current["next_row"]),
        events=saved,
    )


@replay_router.get(
    "/experimental/replays/{replay_id}", response_model=ReplayStatusResponse
)
def get_experimental_replay(replay_id: str, request: Request) -> ReplayStatusResponse:
    run = _repository(request).get_replay(replay_id)
    if run is None:
        raise HTTPException(404, "Replay not found")
    run["provenance"].pop("bundle_identity", None)
    return ReplayStatusResponse(**run)
