import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import available_timezones

from flask import Blueprint, Response, g, jsonify, request
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import select

from app.api.deps import login_required, read_body, read_query
from app.core.cache import cache
from app.core.errors import AppError, NotFound
from app.db.models import Recording, Segment
from app.db.session import get_db
from app.ml.signal import RATE, SAMPLE_BYTES
from app.services.behaviour import report_unusual
from app.services.stream import receive

bp = Blueprint("recordings", __name__, url_prefix="/recordings")
EXAMPLE = Path(__file__).parents[1] / "data/example.bin"
CHECK_EVERY = 300  # seconds between two searches for unusual behaviour


class RecordingIn(BaseModel):
    started_at: AwareDatetime
    zone: str = "Asia/Kolkata"
    is_example: bool = False

    @field_validator("zone")
    @classmethod
    def known_zone(cls, zone: str) -> str:
        if zone not in list_zones():
            raise ValueError("Unknown time zone.")
        return zone


class PacketQuery(BaseModel):
    first: int = Field(ge=0)
    waited: float = Field(0, ge=0, le=86_400)  # seconds since the last sample in this packet


@lru_cache
def list_zones() -> set[str]:
    return available_timezones()


@bp.post("")
@login_required
def start_recording():
    body, now = read_body(RecordingIn), datetime.now(UTC)
    if not now - timedelta(days=1) < body.started_at < now + timedelta(minutes=5):
        raise AppError("The clock of your phone is wrong.")
    recording = Recording(
        user_id=g.user.id, started_at=body.started_at, is_example=body.is_example, chances=[]
    )
    if not body.is_example:
        g.user.zone = body.zone
    get_db().add(recording)
    get_db().commit()
    return jsonify(id=recording.id, rate=RATE), 201


@bp.post("/<uuid:number>/packets")
@login_required
def add_packet(number: uuid.UUID):
    """The body has only numbers, no JSON: six values with one byte for each sample."""
    query, data = read_query(PacketQuery), request.get_data()
    if not data or len(data) % SAMPLE_BYTES:
        raise AppError("A packet needs 6 bytes for every sample.")
    db = get_db()
    # The lock stops two packets that arrive at the same time
    recording = db.get(Recording, number, with_for_update=True)
    if recording is None or recording.user_id != g.user.id:
        raise NotFound("Recording not found.")
    now = datetime.now(UTC)
    end = recording.started_at + timedelta(seconds=(query.first + len(data) / SAMPLE_BYTES) / RATE)
    if end > now + timedelta(minutes=5):
        raise AppError("These samples are from the future.")
    is_complete = receive(db, recording, query.first, data)
    recording.delay = query.waited
    if (
        is_complete
        and not recording.is_example
        and cache.count(f"unusual:{g.user.id}", CHECK_EVERY) == 1
    ):
        report_unusual(db, g.user, now)
    db.commit()
    # When samples are missing, this number is smaller than the phone expects, and it sends them again
    return jsonify(received=recording.samples, chances=recording.chances)


@bp.get("/<uuid:number>")
@login_required
def read_recording(number: uuid.UUID):
    """What the server knows about one measurement. Times are in seconds after the start."""
    db = get_db()
    recording = db.get(Recording, number)
    if recording is None or recording.user_id != g.user.id:
        raise NotFound("Recording not found.")
    segments = db.scalars(
        select(Segment).where(Segment.recording_id == number).order_by(Segment.id)
    )
    return jsonify(
        seconds=recording.samples / RATE,
        packets=recording.packets,
        repeated=recording.repeated,
        bytes=recording.received_bytes,
        parts=[
            [
                s.activity,
                *[
                    round((time - recording.started_at).total_seconds(), 1)
                    for time in (s.started_at, s.ended_at)
                ],
            ]
            for s in segments
        ],
    )


@bp.get("/example")
@login_required
def example():
    """Three minutes of a real person from the test data, for a computer without motion sensors."""
    return Response(EXAMPLE.read_bytes(), mimetype="application/octet-stream")
