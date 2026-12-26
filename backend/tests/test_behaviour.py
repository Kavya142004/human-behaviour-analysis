import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from sqlalchemy import select

from app.db.models import Finding, Recording, Segment, User
from app.ml.activity import load_model_card, recognize
from app.ml.signal import RATE, STEP, WINDOW, cut_windows, pack, unpack
from app.services.behaviour import Day, find_unusual, report_unusual

EXAMPLE = Path("app/data/example.bin").read_bytes()
SIZE = 6
ZONE = ZoneInfo("Asia/Kolkata")
DAY = date(2026, 3, 10)


def start(client, seconds_ago: int = 200, is_example: bool = False) -> str:
    begin = datetime.now(UTC) - timedelta(seconds=seconds_ago)
    body = {"started_at": begin.isoformat(), "zone": "Asia/Kolkata", "is_example": is_example}
    answer = client.post("/recordings", json=body)
    assert answer.status_code == 201 and answer.json["rate"] == RATE
    return answer.json["id"]


def send(client, number: str, first: int, count: int):
    data = EXAMPLE[first * SIZE : (first + count) * SIZE]
    return client.post(f"/recordings/{number}/packets?first={first}", data=data)


def names(db) -> list[str]:
    return list(db.scalars(select(Segment.activity).order_by(Segment.started_at)))


# ---------- numbers and network ----------


def test_samples_survive_the_packing():
    samples = np.array([[0.02, -1, 2.5, 3.14, -9.99, 0]], np.float32)
    assert np.allclose(unpack(pack(samples).tobytes()), samples, atol=0.051)


def test_windows_overlap_by_half():
    samples = np.arange(200 * 6).reshape(200, 6)
    windows = cut_windows(samples)
    assert windows.shape == (5, WINDOW, 6)
    assert (windows[1][0] == samples[STEP]).all()
    assert cut_windows(samples[:10]).shape == (0, WINDOW, 6)


def test_network_knows_the_activities_in_any_pocket():
    card = load_model_card()
    assert card["test_turned"]["accuracy"] > 0.9
    samples = unpack(EXAMPLE)
    walking, running = cut_windows(samples[22 * RATE : 60 * RATE]), cut_windows(samples[112 * RATE : 145 * RATE])
    upside_down = walking * np.array([-1, -1, 1, -1, -1, 1], np.float32)
    for windows, activity in ((walking, "walking"), (upside_down, "walking"), (running, "running")):
        answers = recognize(windows).argmax(1)
        assert (answers == card["activities"].index(activity)).mean() > 0.9


# ---------- the link ----------


def test_recording_becomes_segments(user, db):
    number = start(user)
    total = len(EXAMPLE) // SIZE
    for first in range(0, total, 50):
        answer = send(user, number, first, 50)
    assert answer.json["received"] == total
    assert names(db) == ["still", "walking", "stairs", "walking", "running", "still"]
    old_day = user.get("/day?day=2026-01-05").json
    assert old_day["parts"] == [] and not old_day["is_today"]
    minutes = user.get("/day").json["minutes"]
    assert 0.5 < minutes["running"] < 0.8 and sum(minutes.values()) == pytest.approx(3, abs=0.1)
    link = user.get("/link").json[0]
    assert (link["seconds"], link["packets"], link["repeated"]) == (180, 90, 0)


def test_same_result_over_a_bad_link(user, db):
    """Packets get lost, answers get lost, and packets come twice. The segments have to be the same."""
    good, bad, total = start(user), start(user), len(EXAMPLE) // SIZE
    for first in range(0, total, 50):
        send(user, good, first, 50)
    random, confirmed, made = np.random.default_rng(2), 0, 0
    while confirmed < total:
        made = min(made + 50, total)
        if random.random() < 0.4:
            continue  # the request got lost
        answer = send(user, bad, confirmed, made - confirmed)
        if random.random() > 0.3:  # otherwise the answer got lost
            confirmed = answer.json["received"]
    lists = [
        [(s.activity, s.ended_at - s.started_at) for s in
         db.scalars(select(Segment).where(Segment.recording_id == n).order_by(Segment.id))]
        for n in (uuid.UUID(good), uuid.UUID(bad))
    ]  # fmt: skip
    assert lists[0] == lists[1]
    assert db.get(Recording, uuid.UUID(bad)).repeated > 0


def test_missing_samples_are_asked_for_again(user):
    number = start(user)
    assert send(user, number, 0, 50).json["received"] == 50
    assert send(user, number, 100, 50).json["received"] == 50  # 50 to 99 are missing
    assert send(user, number, 50, 100).json["received"] == 150


def test_wrong_packets(user, make_account):
    number = start(user, seconds_ago=0)
    path = f"/recordings/{number}/packets"
    assert user.post(f"{path}?first=0", data=b"1234567").status_code == 400
    assert user.post(f"{path}?first=0", data=b"").status_code == 400
    assert user.post(f"{path}?first=-1", data=b"0" * 6).status_code == 422
    assert user.post(f"{path}?first=900000", data=b"0" * 6).status_code == 400  # from the future
    assert send(make_account("other@example.com"), number, 0, 50).status_code == 404
    for body in ({"started_at": "2020-01-01T00:00:00Z"}, {"started_at": "x"}, {}):
        assert user.post("/recordings", json=body).status_code in (400, 422)
    now = datetime.now(UTC).isoformat()
    assert user.post("/recordings", json={"started_at": now, "zone": "Moon"}).status_code == 422


# ---------- behaviour ----------


def at(hour: float, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=ZONE) + timedelta(hours=hour)


def make_day(day: date, *parts) -> Day:
    segments = [Segment(activity=a, started_at=at(b, day).astimezone(UTC), ended_at=at(e, day).astimezone(UTC))
                for a, b, e in parts]  # fmt: skip
    return Day(day, ZONE, segments)


def usual_days(count: int = 10) -> list[Day]:
    return [
        make_day(DAY - timedelta(days=n + 1), ("still", 7, 9), ("walking", 9, 9.8 + n % 3 / 20), ("still", 10, 12))
        for n in range(count)
    ]


def test_day_is_cut_at_midnight_and_by_hours():
    day = make_day(DAY, ("walking", -0.5, 0.25), ("walking", 8.75, 10.5), ("still", 23, 25))
    assert day.minutes(["walking"]) == 120
    hours = day.active_hours()
    assert (hours[0], hours[8], hours[9], hours[10], hours[11]) == (15, 15, 60, 30, 0)
    assert day.minutes(["still"]) == 60


def test_long_time_without_motion():
    day = make_day(DAY, ("still", 9, 10.5), ("walking", 10.5, 10.503), ("still", 10.503, 12), ("walking", 12, 12.2))
    begin, hours = day.longest_still()
    assert begin == at(9) and hours == pytest.approx(3, abs=0.01)  # ten seconds of motion are not a walk
    assert find_unusual(day, [], at(13))[0] == ("still", "No movement for 3.0 hours, from 09:00")
    with_gap = make_day(DAY, ("still", 9, 11), ("still", 13, 15))
    assert with_gap.longest_still()[1] == 2
    evening = make_day(DAY, ("still", 5, 10), ("walking", 10, 11), ("still", 18, 23))
    assert evening.longest_still() == (at(18), 3)  # only between 8 and 21 o'clock


def test_long_work_at_a_desk_is_usual():
    desk = [make_day(DAY - timedelta(days=n + 1), ("still", 9, 12.5 + n % 3 / 5)) for n in range(8)]
    today = make_day(DAY, ("still", 9, 12.8))
    assert "still" not in [kind for kind, _ in find_unusual(today, desk, at(13))]
    longer = make_day(DAY, ("still", 9, 15))
    assert "still" in [kind for kind, _ in find_unusual(longer, desk, at(16))]


def test_less_motion_than_usual():
    quiet = make_day(DAY, ("still", 7, 9), ("walking", 9, 9.1), ("still", 10, 12))
    assert [kind for kind, _ in find_unusual(quiet, usual_days(), at(20))] == ["less"]
    assert find_unusual(quiet, usual_days(), at(11)) == []  # too early to say it
    assert find_unusual(quiet, usual_days(3), at(20)) == []  # we do not know this person yet
    normal = make_day(DAY, ("walking", 9, 9.8))
    assert find_unusual(normal, usual_days(), at(20)) == []


def test_motion_at_night():
    day = make_day(DAY, ("walking", 2, 2.4), ("walking", 9, 9.8))
    assert ("night", "24 minutes in motion between 1 and 5 at night") in find_unusual(day, usual_days(), at(20))


def test_family_hears_about_it_once(user, make_account, db):
    family = make_account("family@example.com")
    assert user.post("/shares", json={"email": "family@example.com"}).status_code == 201
    person = db.scalar(select(User).where(User.email == user.email)) if hasattr(user, "email") else None
    person = person or db.scalar(select(User).where(User.email != "family@example.com"))
    now = at(15).astimezone(UTC)
    db.add(Segment(user_id=person.id, activity="still", started_at=at(9).astimezone(UTC), ended_at=now))
    db.commit()
    for _ in range(2):
        report_unusual(db, person, now)
        db.commit()
    assert len(list(db.scalars(select(Finding)))) == 1
    titles = [n["title"] for n in family.get("/notifications").json["items"]]
    assert len([t for t in titles if "something is different" in t]) == 1


def test_sharing(user, make_account):
    family, stranger = make_account("family@example.com"), make_account("stranger@example.com")
    share = user.post("/shares", json={"email": "FAMILY@example.com"}).json
    owner = share["owner"]["id"]
    assert user.post("/shares", json={"email": "nobody@example.com"}).status_code == 404
    assert family.get(f"/day?person={owner}").status_code == 200
    assert family.get(f"/days?person={owner}&count=3").json["days"][0]["parts"] == []
    assert stranger.get(f"/day?person={owner}").status_code == 404
    assert user.get(f"/day?person={share['viewer']['id']}").status_code == 404  # only in one direction
    assert stranger.delete(f"/shares/{share['id']}").status_code == 404
    assert family.delete(f"/shares/{share['id']}").status_code == 204
    assert family.get(f"/day?person={owner}").status_code == 404


def test_example_is_not_part_of_the_day(user, make_account):
    data = user.get("/recordings/example").data
    assert data == EXAMPLE
    number = start(user, is_example=True)
    for first in range(0, 1500, 500):
        send(user, number, first, 500)
    recording = user.get(f"/recordings/{number}").json
    assert (recording["seconds"], recording["packets"], recording["bytes"]) == (60, 3, 9000)
    assert [part[0] for part in recording["parts"]] == ["still", "walking"]
    assert user.get("/day").json["parts"] == [] and user.get("/link").json == []
    assert make_account("other@example.com").get(f"/recordings/{number}").status_code == 404

    body = {"started_at": datetime.now(UTC).isoformat(), "zone": "Europe/Paris", "is_example": True}
    user.post("/recordings", json=body)
    assert user.get("/day").json["zone"] == "Asia/Kolkata"  # an example does not move the days
    user.post("/recordings", json=body | {"is_example": False})
    assert user.get("/day").json["zone"] == "Europe/Paris"


def test_model_page_has_measured_numbers(user):
    card = user.get("/model-card").json
    assert card["activity"]["test"]["windows"] > 1000
    assert card["links"][0]["arrived"] == 1 and len(card["rates"]) >= 5
