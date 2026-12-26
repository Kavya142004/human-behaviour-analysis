import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from flask import Blueprint, g, jsonify
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import login_required, read_body
from app.core.cache import check_rate_limit
from app.core.errors import AppError, Conflict, NotFound
from app.db.models import Alarm, Share, User
from app.db.session import get_db
from app.services.audit import add_audit_log
from app.services.notifications import notify

bp = Blueprint("alarms", __name__, url_prefix="/alarms")
TEXTS = {
    "no_answer": (
        "{name} may have fallen",
        "The phone felt a fall and nobody stopped the alarm. Call now.",
    ),
    "help": ("{name} fell and asks for help", "The phone felt a fall. Call now."),
    "test": ("{name} tested the fall alarm", "This was only a test. Everything works."),
}


class AlarmIn(BaseModel):
    happened_at: AwareDatetime
    reason: Literal["no_answer", "help", "test"]


def find_viewers(db: Session, owner: User) -> list[User]:
    query = select(User).join(Share, Share.viewer_id == User.id)
    return list(db.scalars(query.where(Share.owner_id == owner.id, User.is_active)))


@bp.put("/<uuid:number>")
@login_required
def send_alarm(number: uuid.UUID):
    """The phone chooses the number. After a lost answer it sends the same alarm again, and nothing happens twice."""
    db, body = get_db(), read_body(AlarmIn)
    viewers = find_viewers(db, g.user)
    alarm = db.get(Alarm, number)
    if alarm is not None and alarm.user_id != g.user.id:
        raise NotFound("Alarm not found.")
    if alarm is None:
        check_rate_limit(f"alarm:{g.user.id}", 10, 600)
        now = datetime.now(UTC)
        if not now - timedelta(days=1) < body.happened_at < now + timedelta(minutes=5):
            raise AppError("The clock of your phone is wrong.")
        db.add(
            Alarm(id=number, user_id=g.user.id, reason=body.reason, happened_at=body.happened_at)
        )
        title, text = TEXTS[body.reason]
        for viewer in viewers:
            # An alarm also reaches people who turned the normal notifications off
            notify(
                db,
                viewer,
                title.format(name=g.user.full_name),
                text,
                f"/app?person={g.user.id}",
                urgent=True,
            )
        add_audit_log(db, g.user, "alarm.sent", g.user.full_name, reason=body.reason)
        db.commit()
    return jsonify(told=[viewer.full_name for viewer in viewers])


def visible_alarms():
    """Alarms of the last day from people who share with the user."""
    owners = select(Share.owner_id).where(Share.viewer_id == g.user.id)
    recent = Alarm.happened_at > datetime.now(UTC) - timedelta(days=1)
    return select(Alarm).where(Alarm.user_id.in_(owners), recent, Alarm.reason != "test")


@bp.get("")
@login_required
def list_open_alarms():
    query = visible_alarms().where(Alarm.taken_at.is_(None)).order_by(Alarm.happened_at)
    return jsonify([
        {"id": a.id, "name": a.user.full_name, "person": a.user_id, "reason": a.reason, "happened_at": a.happened_at.isoformat()}
        for a in get_db().scalars(query)
    ])  # fmt: skip


@bp.post("/<uuid:number>/take")
@login_required
def take_alarm(number: uuid.UUID):
    """One person of the family says that they take care of it. The others see this."""
    db = get_db()
    alarm = db.scalar(visible_alarms().where(Alarm.id == number).with_for_update())
    if alarm is None:
        raise NotFound("Alarm not found.")
    if alarm.taken_at is not None:
        raise Conflict(
            f"{alarm.taken_by.full_name if alarm.taken_by else 'Somebody'} already takes care of it."
        )
    alarm.taken_at, alarm.taken_by = datetime.now(UTC), g.user
    others = [alarm.user, *(v for v in find_viewers(db, alarm.user) if v.id != g.user.id)]
    for person in others:
        notify(
            db,
            person,
            "Help is on the way",
            f"{g.user.full_name} takes care of the alarm of {alarm.user.full_name}.",
            urgent=True,
        )
    db.commit()
    return "", 204
