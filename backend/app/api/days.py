import json
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import login_required, read_query
from app.api.schemas import ApiModel
from app.core.errors import NotFound
from app.db.models import Finding, Recording, Share, User
from app.db.session import get_db
from app.ml.activity import load_model_card
from app.ml.falls import load_card
from app.ml.signal import RATE
from app.services.behaviour import (
    HISTORY,
    Day,
    find_unusual,
    last_measured_day,
    load_days,
    usual_hours,
)

bp = Blueprint("days", __name__)
LINK_RESULTS = Path(__file__).parents[1] / "data/link.json"


class DayQuery(BaseModel):
    person: uuid.UUID | None = None
    day: date | None = None


class DaysQuery(BaseModel):
    person: uuid.UUID | None = None
    count: int = Field(28, ge=1, le=90)


class FindingOut(ApiModel):
    id: int
    day: date
    kind: str
    text: str


def find_person(number: uuid.UUID | None) -> User:
    """The user, or somebody who shares the days with the user."""
    if number is None or number == g.user.id:
        return g.user
    query = select(User).join(Share, Share.owner_id == User.id)
    person = get_db().scalar(
        query.where(User.id == number, Share.viewer_id == g.user.id, User.is_active)
    )
    if person is None:
        raise NotFound("Person not found.")
    return person


def as_parts(day: Day) -> list[list]:
    """Activity, start and end in minutes after midnight. Lists instead of objects save data."""
    return [
        [
            activity,
            round((start - day.start).total_seconds() / 60, 1),
            round((end - day.start).total_seconds() / 60, 1),
        ]
        for activity, start, end in day.parts
    ]


def today_of(person: User) -> date:
    return datetime.now(ZoneInfo(person.zone)).date()


@bp.get("/day")
@login_required
def read_day():
    query = read_query(DayQuery)
    person = find_person(query.person)
    today = today_of(person)
    chosen = query.day or last_measured_day(get_db(), person) or today
    *history, day = load_days(get_db(), person, chosen, HISTORY + 1)
    usual = usual_hours(history)
    activities = load_model_card()["activities"]
    return jsonify(
        day=chosen,
        is_today=chosen == today,
        zone=person.zone,
        name=person.full_name,
        parts=as_parts(day),
        minutes={activity: round(day.minutes([activity]), 1) for activity in activities},
        hours=[round(value, 1) for value in day.active_hours()],
        usual=[round(value, 1) for value in usual[0]] if usual else None,
        unusual=[
            {"kind": kind, "text": text}
            for kind, text in find_unusual(day, history, datetime.now(UTC))
        ],
    )


@bp.get("/days")
@login_required
def read_days():
    """Many days as strips, the newest first."""
    query = read_query(DaysQuery)
    person = find_person(query.person)
    last = today_of(person)
    days = load_days(get_db(), person, last, query.count)
    first = last - timedelta(days=query.count)
    findings = get_db().scalars(
        select(Finding).where(Finding.user_id == person.id, Finding.day > first)
    )
    return jsonify(
        days=[
            {
                "day": day.date,
                "active": round(day.minutes(["walking", "stairs", "running"])),
                "parts": as_parts(day),
            }
            for day in reversed(days)
        ],
        findings=[FindingOut.model_validate(finding) for finding in findings],
    )


@bp.get("/link")
@login_required
def read_link():
    """The wireless link of the last recordings."""
    query = select(Recording).where(
        Recording.user_id == g.user.id, Recording.samples > 0, ~Recording.is_example
    )
    recordings = get_db().scalars(query.order_by(Recording.started_at.desc()).limit(10))
    return jsonify(
        [
            {"id": r.id, "started_at": r.started_at.isoformat(), "seconds": round(r.samples / RATE), "packets": r.packets,
             "repeated": r.repeated, "bytes": r.received_bytes}
            for r in recordings
        ]
    )  # fmt: skip


@bp.get("/model-card")
@login_required
def model_card():
    return jsonify(
        activity=load_model_card(), falls=load_card(), **json.loads(LINK_RESULTS.read_text())
    )
