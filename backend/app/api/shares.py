from datetime import datetime

from flask import Blueprint, g, jsonify
from pydantic import BaseModel, EmailStr
from sqlalchemy import or_, select

from app.api.deps import login_required, read_body
from app.api.schemas import ApiModel
from app.core.cache import check_rate_limit
from app.core.errors import AppError, NotFound
from app.db.models import Share, User
from app.db.session import get_db
from app.services.audit import add_audit_log
from app.services.notifications import notify

bp = Blueprint("shares", __name__, url_prefix="/shares")


class PersonOut(ApiModel):
    id: object
    full_name: str


class ShareOut(ApiModel):
    id: int
    owner: PersonOut
    viewer: PersonOut
    created_at: datetime


class ShareIn(BaseModel):
    email: EmailStr


@bp.get("")
@login_required
def list_shares():
    mine = or_(Share.owner_id == g.user.id, Share.viewer_id == g.user.id)
    shares = list(get_db().scalars(select(Share).where(mine).order_by(Share.id)))
    return jsonify(
        given=[ShareOut.model_validate(s) for s in shares if s.owner_id == g.user.id],
        received=[
            ShareOut.model_validate(s)
            for s in shares
            if s.viewer_id == g.user.id and s.owner.is_active
        ],
    )


@bp.post("")
@login_required
def add_share():
    """Only the owner can do this. Nobody can ask to see the days of somebody else."""
    check_rate_limit(f"share:{g.user.id}", 10, 60)
    db, email = get_db(), read_body(ShareIn).email.lower()
    viewer = db.scalar(select(User).where(User.email == email, User.is_active))
    if viewer is None:
        raise NotFound("Nobody has an account with this email address.")
    if viewer.id == g.user.id:
        raise AppError("This is your own email address.")
    share = db.scalar(
        select(Share).where(Share.owner_id == g.user.id, Share.viewer_id == viewer.id)
    )
    if share is None:
        share = Share(owner_id=g.user.id, viewer_id=viewer.id)
        db.add(share)
        db.flush()
        add_audit_log(db, g.user, "share.added", viewer.email)
        notify(db, viewer, f"{g.user.full_name} shares the days with you", "You can see activities and unusual days.",
               f"/app?person={g.user.id}")  # fmt: skip
        db.commit()
    return jsonify(ShareOut.model_validate(share)), 201


@bp.delete("/<int:number>")
@login_required
def remove_share(number: int):
    """Both people can end it."""
    db = get_db()
    share = db.get(Share, number)
    if share is None or g.user.id not in (share.owner_id, share.viewer_id):
        raise NotFound("Not found.")
    add_audit_log(db, g.user, "share.removed", share.viewer.email)
    db.delete(share)
    db.commit()
    return "", 204
