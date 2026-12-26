"""From single activities to behaviour: how does this day compare with the usual days of the same person?"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from statistics import mean, stdev
from zoneinfo import ZoneInfo

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.db.models import Finding, Recording, Segment, Share, User
from app.services.notifications import notify

HISTORY = 28  # days that make the usual behaviour
ENOUGH_DAYS = 5
LONG_STILL = 2.5  # hours
DAYTIME, NIGHT = (8, 21), range(1, 5)


class Day:
    """The segments of one day in the time zone of the person."""

    def __init__(self, day: date, zone: ZoneInfo, segments: Iterable[Segment]):
        self.date, self.zone = day, zone
        self.start = datetime.combine(day, time(), zone).astimezone(UTC)
        end = datetime.combine(day + timedelta(days=1), time(), zone).astimezone(UTC)
        cut = [(s.activity, max(s.started_at, self.start), min(s.ended_at, end)) for s in segments]
        self.parts = sorted([part for part in cut if part[1] < part[2]], key=lambda part: part[1])

    def minutes(self, activities: Iterable[str]) -> float:
        return sum((end - start).total_seconds() for a, start, end in self.parts if a in activities) / 60

    def active_hours(self) -> list[float]:
        """Minutes in motion for each of the 24 hours."""
        hours = [0.0] * 24
        for activity, start, end in self.parts:
            while activity != "still" and start < end:
                # The hour ends by the clock of the person: India is 5 hours and 30 minutes away from UTC
                clock = start.astimezone(self.zone)
                rest = timedelta(minutes=60 - clock.minute) - timedelta(seconds=clock.second, microseconds=clock.microsecond)
                until = min(end, start + rest)
                hours[clock.hour] += (until - start).total_seconds() / 60
                start = until
        return hours

    def longest_still(self) -> tuple[datetime, float] | None:
        """Start and hours of the longest time without motion in the daytime. A gap in the measurement ends it."""
        first, last_moment = (self.start + timedelta(hours=hour) for hour in DAYTIME)
        best, start, last = None, None, None
        for activity, begin, end in self.parts:
            begin, end = max(begin, first), min(end, last_moment)
            if begin >= end or activity != "still" and end - begin > timedelta(seconds=20):
                start = None
                continue
            if start is None or begin - last > timedelta(minutes=5):
                start = begin
            last = end
            hours = (end - start).total_seconds() / 3600
            if best is None or hours > best[1]:
                best = (start, hours)
        return best


def own_segments(user: User) -> Select:
    query = select(Segment).outerjoin(Recording, Recording.id == Segment.recording_id)
    # The example is the motion of another person
    return query.where(Segment.user_id == user.id, or_(Segment.recording_id.is_(None), Recording.is_example.is_(False)))


def load_days(db: Session, user: User, last: date, count: int) -> list[Day]:
    """The newest day is at the end."""
    zone = ZoneInfo(user.zone)
    begin = datetime.combine(last - timedelta(days=count - 1), time(), zone).astimezone(UTC)
    end = datetime.combine(last + timedelta(days=1), time(), zone).astimezone(UTC)
    query = own_segments(user).where(Segment.ended_at > begin, Segment.started_at < end)
    segments = list(db.scalars(query.order_by(Segment.started_at)))
    return [Day(last - timedelta(days=n), zone, segments) for n in reversed(range(count))]


def last_measured_day(db: Session, user: User) -> date | None:
    last = db.scalar(own_segments(user).order_by(Segment.started_at.desc()).limit(1))
    return last.started_at.astimezone(ZoneInfo(user.zone)).date() if last else None


def usual_hours(history: list[Day]) -> tuple[list[float], list[list[float]]] | None:
    """The average minutes in motion for each hour, from the days with a measurement."""
    measured = [day.active_hours() for day in history if day.parts]
    if len(measured) < ENOUGH_DAYS:
        return None
    return [mean(values) for values in zip(*measured, strict=True)], measured


def find_unusual(day: Day, history: list[Day], now: datetime) -> list[tuple[str, str]]:
    """Kind and text of everything that is different from the usual days."""
    found = []
    still = day.longest_still()
    longest = [other.longest_still()[1] for other in history if other.longest_still()]
    limit = LONG_STILL
    if len(longest) >= ENOUGH_DAYS:  # somebody who works at a desk sits longer than others
        limit = max(limit, mean(longest) + 2 * stdev(longest))
    if still and still[1] >= limit:
        begin = still[0].astimezone(day.zone)
        found.append(("still", f"No movement for {still[1]:.1f} hours, from {begin:%H:%M}"))

    usual = usual_hours(history)
    if usual is None or not day.parts:
        return found
    average, measured = usual
    hours = day.active_hours()
    night = sum(hours[h] for h in NIGHT)
    if night >= 10 and night > 3 * sum(average[h] for h in NIGHT) + 5:
        found.append(("night", f"{night:.0f} minutes in motion between 1 and 5 at night"))

    # Compare only the hours that are over
    is_today = now < day.start + timedelta(days=1)
    until = now.astimezone(day.zone).hour if is_today else 24
    if until >= 12:
        so_far = sum(hours[:until])
        others = [sum(values[:until]) for values in measured]
        middle, spread = mean(others), max(stdev(others), 5)
        if abs(so_far - middle) > 2 * spread:
            word = "less" if so_far < middle else "more"
            found.append((word, f"Much {word} motion than usual: {so_far:.0f} minutes, on other days {middle:.0f}"))
    return found


def report_unusual(db: Session, user: User, now: datetime) -> list[Finding]:
    """Saves new findings of today and tells the person and everybody who may see the days."""
    today = now.astimezone(ZoneInfo(user.zone)).date()
    *history, day = load_days(db, user, today, HISTORY + 1)
    known = set(db.scalars(select(Finding.kind).where(Finding.user_id == user.id, Finding.day == today)))
    new = [
        Finding(user_id=user.id, day=today, kind=kind, text=text)
        for kind, text in find_unusual(day, history, now)
        if kind not in known
    ]
    viewers = list(db.scalars(select(User).join(Share, Share.viewer_id == User.id).where(Share.owner_id == user.id)))
    for finding in new:
        db.add(finding)
        notify(db, user, "Something is different today", finding.text, "/app")
        for viewer in viewers:
            notify(db, viewer, f"{user.full_name}: something is different", finding.text, f"/app?person={user.id}")
    return new
