"""Demo data: 28 days of two invented people. The days are made with random numbers around a daily routine."""

import random
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import Segment, Share, User
from app.services.behaviour import report_unusual

ACCOUNTS = (
    ("user@example.com", "Kiran Rao", "user"),
    ("family@example.com", "Anil Rao", "user"),
    ("admin@example.com", "Dev Admin", "admin"),
)
ZONE = "Asia/Kolkata"
# Start in hours, activity, minutes, chance that it happens
YOUNG = (
    (7.2, "walking", 8, 0.9), (7.6, "running", 24, 0.45), (9.1, "walking", 17, 0.95), (9.4, "stairs", 2, 0.9),
    (11.1, "walking", 5, 0.7), (13.1, "walking", 14, 0.9), (13.4, "stairs", 2, 0.8), (15.6, "walking", 6, 0.7),
    (18.2, "walking", 19, 0.95), (18.6, "stairs", 2, 0.9), (20.6, "walking", 12, 0.5),
)  # fmt: skip
OLD = (
    (6.6, "walking", 25, 0.95), (8.5, "walking", 5, 0.9), (10.2, "walking", 14, 0.8), (12.2, "walking", 4, 0.9),
    (14.0, "walking", 3, 0.7), (16.8, "walking", 22, 0.9), (17.4, "stairs", 1.5, 0.6), (19.4, "walking", 6, 0.9),
)  # fmt: skip


def make_day(user: User, day: date, routine: tuple, luck: random.Random, until: datetime) -> list[Segment]:
    """The phone is in the pocket from about 6:30 to 22:30."""
    zone = ZoneInfo(ZONE)
    midnight = datetime.combine(day, time(), zone).astimezone(UTC)
    now = midnight + timedelta(hours=6.3 + luck.random() * 0.2)
    segments = []

    def add(activity: str, end: datetime):
        nonlocal now
        end = min(end, until)
        if end > now:
            segments.append(Segment(user_id=user.id, activity=activity, started_at=now, ended_at=end))
            now = end

    for hour, activity, minutes, probability in routine:
        if luck.random() < probability:
            add("still", midnight + timedelta(hours=hour + luck.gauss(0, 0.15)))
            add(activity, now + timedelta(minutes=minutes * luck.uniform(0.7, 1.3)))
    add("still", midnight + timedelta(hours=22.3 + luck.random() * 0.4))
    return segments


def run(db: Session, password: str) -> list[str]:
    users = [
        User(email=email, full_name=name, role=role, password_hash=hash_password(password), zone=ZONE)
        for email, name, role in ACCOUNTS
    ]
    db.add_all(users)
    db.flush()
    young, old = users[:2]
    db.add(Share(owner_id=old.id, viewer_id=young.id))
    luck, now = random.Random(7), datetime.now(UTC)
    today = now.astimezone(ZoneInfo(ZONE)).date()
    for n in range(28, -1, -1):
        day = today - timedelta(days=n)
        db.add_all(make_day(young, day, YOUNG, luck, now))
        # The older person hardly moves today and yesterday, and could not sleep last week
        routine = tuple(step for step in OLD if step[2] < 5) if n < 2 else OLD
        db.add_all(make_day(old, day, routine, luck, now))
        if n == 6:
            night = datetime.combine(day, time(2, 40), ZoneInfo(ZONE)).astimezone(UTC)
            db.add(Segment(user_id=old.id, activity="walking", started_at=night, ended_at=night + timedelta(minutes=21)))
        db.flush()
        if n < 7:
            evening = datetime.combine(day, time(22), ZoneInfo(ZONE)).astimezone(UTC)
            report_unusual(db, old, min(evening, now))
            db.flush()
    db.commit()
    return [email for email, _, _ in ACCOUNTS]
