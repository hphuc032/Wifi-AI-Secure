from hmac import compare_digest
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt

from src.api.event_summary import EventSummary
from src.api.inference import InferenceFailed, InferenceWriteFailed
from src.api.predictor_integration import FeatureBatch, PredictorInputError
from src.api.schemas import CreateDetectionEvent, DetectionEvent, NonBlankString
from src.api.services import EventService
from src.database.repository import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MAX_OFFSET,
    EventRepository,
)


router = APIRouter()
MAX_INFERENCE_BODY_BYTES = 2 * 1024 * 1024
MAX_REPLAY_UPLOAD_BYTES = 1024 * 1024


class ExperimentalInferenceRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def guarded(request: Request):
            path = request.url.path.rstrip("/")
            body_limit = (
                MAX_REPLAY_UPLOAD_BYTES
                if path == "/experimental/replays"
                else MAX_INFERENCE_BODY_BYTES
            )
            lengths = request.headers.getlist("content-length")
            if lengths:
                length = lengths[0]
                if len(lengths) != 1 or not length.isascii() or not length.isdecimal():
                    raise HTTPException(400, "Invalid Content-Length")
                # Compare decimal strings to avoid converting an unbounded integer.
                digits = length.lstrip("0")
                limit = str(body_limit)
                if (len(digits), digits) > (len(limit), limit):
                    raise HTTPException(413, "Payload too large")

            token = request.app.state.experimental_inference_token
            if path.startswith("/experimental/replays") and token is None:
                raise HTTPException(503, "Experimental replay authentication unavailable")
            if token is not None:
                scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
                if scheme.lower() != "bearer" or not compare_digest(
                    supplied.encode("utf-8"), token
                ):
                    raise HTTPException(
                        401, "Experimental inference authentication required",
                        headers={"WWW-Authenticate": "Bearer"},
                    )

            received = 0

            async def limited_receive():
                nonlocal received
                message = await request.receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > body_limit:
                        raise HTTPException(413, "Payload too large")
                return message

            return await handle(Request(request.scope, receive=limited_receive))

        return guarded


experimental_router = APIRouter(route_class=ExperimentalInferenceRoute)


@router.get("/")
def root():
    return {
        "name": "Wifi-AI Secure",
        "version": "0.1.0",
        "status": "running",
        "mode": "development",
    }


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "wifi-ai-secure-api",
    }


def get_event_repository(request: Request) -> EventRepository:
    if error_type := getattr(request.app.state, "database_startup_error", None):
        raise error_type("Event storage initialization failed")
    return request.app.state.event_repository


def get_event_service(
    repository: Annotated[EventRepository, Depends(get_event_repository)],
) -> EventService:
    return EventService(repository)


Service = Annotated[EventService, Depends(get_event_service)]


class ExperimentalInferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    source: Annotated[NonBlankString, Field(max_length=256)]
    schema_version: Annotated[NonBlankString, Field(max_length=128)]
    preprocessing_version: Annotated[NonBlankString, Field(max_length=128)]
    feature_names: Annotated[list[NonBlankString], Field(min_length=1, max_length=16)]
    rows: Annotated[
        list[Annotated[list[StrictInt | StrictFloat], Field(max_length=16)]],
        Field(max_length=4096),
    ]


@experimental_router.post(
    "/experimental/inference", status_code=201, response_model=list[DetectionEvent]
)
def run_experimental_inference(
    payload: ExperimentalInferenceRequest, request: Request, service: Service
) -> list[DetectionEvent]:
    inference = request.app.state.experimental_inference
    if inference is None:
        raise HTTPException(503, "Experimental predictor unavailable")
    batch = FeatureBatch(
        payload.schema_version, payload.preprocessing_version, payload.feature_names, payload.rows
    )
    try:
        return inference.run(batch, source=payload.source, events=service)
    except PredictorInputError:
        raise HTTPException(422, "Invalid inference feature batch") from None
    except InferenceFailed:
        raise HTTPException(500, "Experimental inference failed") from None
    except InferenceWriteFailed as error:
        raise HTTPException(error.status_code, {
            "message": "Inference event write failed",
            "persisted_event_ids": list(error.persisted_event_ids),
        }) from None


@router.post("/events", status_code=201, responses={409: {"description": "Duplicate event ID"}})
def create_event(event: CreateDetectionEvent, service: Service) -> DetectionEvent:
    return service.create_event(DetectionEvent.model_validate(dict(event)))


@router.get("/events", response_model=list[DetectionEvent])
def list_events(
    service: Service,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
    predicted_label: Annotated[str | None, Query(pattern=r"\S")] = None,
    alert: bool | None = None,
) -> list[DetectionEvent]:
    return service.list_events(limit, offset, predicted_label=predicted_label, alert=alert)


@router.get("/events/{event_id:path}", responses={404: {"description": "Event not found"}})
def get_event(event_id: str, service: Service) -> DetectionEvent:
    return service.get_event(event_id)


@router.get(
    "/dashboard/event-summary",
    response_model=EventSummary,
    description="Counts of persisted events, including demo and experimental records.",
)
def get_event_summary(
    service: Service,
    source: Annotated[str | None, Query(pattern=r"\S")] = None,
) -> EventSummary:
    return service.summarize_events(source=source)
