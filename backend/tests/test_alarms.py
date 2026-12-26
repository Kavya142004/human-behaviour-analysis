import json
import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import onnxruntime
import pytest

from app.ml.activity import FOLDER
from app.ml.falls import AFTER, BEFORE, cut_hits, find_hits, load_card
from app.ml.signal import RATE, pack, unpack
from tests.test_behaviour import EXAMPLE


def make_fall(hit: float = 2.8) -> np.ndarray:
    """Calculated motion: standing, almost no weight in the air, a hit, then lying with another angle."""
    random = np.random.default_rng(1)
    samples = random.normal(0, 0.02, (8 * RATE, 6)).astype(np.float32)
    samples[: 3 * RATE, 1] -= 1
    falling = slice(3 * RATE, 3 * RATE + 12)
    samples[falling, 1] -= np.linspace(1, 0.3, 12)
    samples[falling, 3] += np.linspace(0, 4, 12)
    at = falling.stop
    samples[at, :3] = [0.4, -0.6, hit]
    samples[at + 1 : at + 6, 2] += [1.5, 0.6, 1.3, 0.8, 1.1]
    samples[at + 6 :, 2] += 1
    return unpack(pack(samples).tobytes())


@pytest.fixture(scope="module")
def ask():
    network = onnxruntime.InferenceSession(
        FOLDER / "falls.onnx", providers=["CPUExecutionProvider"]
    )
    return lambda windows: network.run(None, {"motion": windows.astype(np.float32)})[0][:, 0]


# ---------- the network ----------


def test_a_fall_has_one_hit_and_is_found(ask):
    samples = make_fall()
    hits = find_hits(samples)
    assert hits == [3 * RATE + 12]
    windows = cut_hits(samples, hits)
    assert windows.shape == (1, BEFORE + AFTER, 6)
    assert ask(windows)[0] > load_card()["limit"]


def test_a_real_walk_and_a_real_run_are_no_falls(ask):
    samples = unpack(EXAMPLE)
    hits = find_hits(samples)
    assert len(hits) > 10  # every fast step of the run is a hit
    assert (ask(cut_hits(samples, hits)) < load_card()["limit"]).all()


def test_a_weak_hit_does_not_ask_the_network():
    assert find_hits(make_fall(hit=1.2)) == []
    assert cut_hits(make_fall(), []).shape == (0, BEFORE + AFTER, 6)


def test_the_card_has_measured_numbers(user):
    card = user.get("/model-card").json["falls"]
    assert card == json.loads((FOLDER / "falls_card.json").read_text())
    assert card["network"]["falls"] == 288 and card["network"]["found"] > 0.95


# ---------- the alarm ----------


@pytest.fixture
def family(user, make_account):
    account = make_account("family@example.com")
    assert user.post("/shares", json={"email": "family@example.com"}).status_code == 201
    return account


def send(client, number=None, reason="no_answer", ago=5):
    time = datetime.now(UTC) - timedelta(seconds=ago)
    return client.put(
        f"/alarms/{number or uuid.uuid4()}",
        json={"reason": reason, "happened_at": time.isoformat()},
    )


def titles(client) -> list[str]:
    return [n["title"] for n in client.get("/notifications").json["items"]]


def test_alarm_reaches_the_family_only_once(user, family, make_account):
    number = uuid.uuid4()
    family.patch("/me", json={"notifications_enabled": False})  # an alarm still has to arrive
    for _ in range(3):  # the answer got lost, so the phone sends it again
        answer = send(user, number)
        assert answer.status_code == 200 and len(answer.json["told"]) == 1
    assert len([t for t in titles(family) if "may have fallen" in t]) == 1
    assert [a["id"] for a in family.get("/alarms").json] == [str(number)]
    stranger = make_account("stranger@example.com")
    assert stranger.get("/alarms").json == []
    assert send(stranger, number).status_code == 404


def test_only_one_person_takes_the_alarm(user, family, make_account):
    second = make_account("second@example.com")
    user.post("/shares", json={"email": "second@example.com"})
    number = uuid.uuid4()
    send(user, number, "help")
    assert user.post(f"/alarms/{number}/take").status_code == 404
    assert family.post(f"/alarms/{number}/take").status_code == 204
    answer = second.post(f"/alarms/{number}/take")
    assert answer.status_code == 409 and "already" in answer.json["error"]["message"]
    assert second.get("/alarms").json == []
    assert "Help is on the way" in titles(user) and "Help is on the way" in titles(second)


def test_a_test_is_no_open_alarm(user, family):
    assert send(user, reason="test").status_code == 200
    assert family.get("/alarms").json == []
    assert any("tested the fall alarm" in title for title in titles(family))


def test_wrong_alarms(user):
    assert send(user).json["told"] == []  # nobody sees the days yet
    assert send(user, reason="party").status_code == 422
    assert send(user, ago=200_000).status_code == 400
    assert user.put(f"/alarms/{uuid.uuid4()}", json={}).status_code == 422
