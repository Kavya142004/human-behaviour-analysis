"""Trains the network that decides if a hit was a fall.

    python -m ml.train_falls <folder of MobiFall v2> <folder "motion-sense-master/data">

Data: MobiFall v2 by Vavoulas and others: 24 people fell on a mattress in four ways with a phone in the pocket, nine of them
also walked, ran, jumped and used stairs and a car. MotionSense gives more hours of normal days from other people.
Every person is tested by a network that has never seen this person (three rounds).
"""

import json
import sys
from collections import Counter
from pathlib import Path

import keras
import numpy as np
import tensorflow as tf
import tf2onnx
from keras import layers

from app.ml.falls import AFTER, BEFORE, cut_hits, find_hits
from app.ml.signal import RATE, pack, unpack
from ml.motion import read_recording
from ml.train_activity import turn

ARTIFACTS = Path("app/ml/artifacts")
KINDS = {
    "FOL": "forward",
    "FKL": "on the knees",
    "BSC": "backward from a chair",
    "SDL": "to the side",
}
# Actions that are a problem for many fall detectors, each done by nine people with the same phone
ACTIONS = {
    "sitting down on a chair": ["SCH"],
    "getting into or out of a car": ["CSI", "CSO"],
    "stairs": ["STU", "STN"],
    "running or jumping for 30 seconds": ["JOG", "JUM"],
}
ROUNDS = 3
LIMIT = 0.9  # a false alarm costs one touch, but with too many of them people stop using the app


def read_sensor(path: Path) -> np.ndarray:
    lines = path.read_text(errors="ignore").split("@DATA")[1].splitlines()
    rows = np.array([[float(v) for v in line.split(",")] for line in lines if line.count(",") == 3])
    return rows[np.argsort(rows[:, 0], kind="stable")]


def read_mobifall(path: Path) -> np.ndarray:
    """25 regular samples per second: the mean of all events in 40 ms, like in the browser."""
    motion, rotation = (
        read_sensor(path),
        read_sensor(path.with_name(path.name.replace("_acc_", "_gyro_"))),
    )
    start, end = max(motion[0, 0], rotation[0, 0]), min(motion[-1, 0], rotation[-1, 0])
    count = int((end - start) / 1e9 * RATE)
    columns = []
    for rows, unit in ((motion, 1 / 9.81), (rotation, 1)):
        slot = np.floor((rows[:, 0] - start) / 1e9 * RATE).astype(int)
        rows, slot = rows[(slot >= 0) & (slot < count)], slot[(slot >= 0) & (slot < count)]
        events = np.bincount(slot, minlength=count)
        for axis in (1, 2, 3):
            total = np.bincount(slot, rows[:, axis] * unit, count)
            full = np.flatnonzero(events)
            columns.append(np.interp(np.arange(count), full, total[full] / events[full]))
    return np.stack(columns, 1).astype(np.float32)


def as_sent(samples: np.ndarray) -> np.ndarray:
    return unpack(pack(samples).tobytes())


def read_all(falls: Path, days: Path) -> tuple[list[dict], dict, Counter]:
    """All hits of all recordings, the hours of MotionSense, and how often each action of MobiFall was done."""
    hits, hours, tries = [], {}, Counter()
    for path in sorted(falls.rglob("*_acc_*.txt")):
        kind, _, person, _ = path.stem.split("_")
        samples = as_sent(read_mobifall(path))
        tries[kind] += 1
        if kind in KINDS:
            # Some people fell after one second, so the first sample is repeated in front
            samples = np.vstack(
                [np.repeat(samples[:1], BEFORE, 0), samples, np.repeat(samples[-1:], AFTER, 0)]
            )
            found = find_hits(samples)
            strength = np.linalg.norm(samples[:, :3], axis=1)
            strongest = max(found, key=lambda i: strength[i], default=None)
            window = None if strongest is None else cut_hits(samples, [strongest])[0]
            hits.append(
                {
                    "kind": kind,
                    "person": int(person),
                    "window": window,
                    "fall": 1,
                    "source": "MobiFall",
                }
            )
        else:
            for window in cut_hits(samples, find_hits(samples)):
                hits.append(
                    {
                        "kind": kind,
                        "person": int(person),
                        "window": window,
                        "fall": 0,
                        "source": "MobiFall",
                    }
                )
    standing = {}
    for path in sorted((days / "A_DeviceMotion_data").glob("*/sub_*.csv")):
        samples, person = as_sent(read_recording(path)), int(path.stem[4:])
        hours[person] = hours.get(person, 0) + len(samples) / RATE / 3600
        if path.parent.name.startswith("std"):
            standing[person] = samples[10 * RATE : 40 * RATE]
        for window in cut_hits(samples, find_hits(samples)):
            hits.append(
                {
                    "kind": path.parent.name[:3],
                    "person": person,
                    "window": window,
                    "fall": 0,
                    "source": "MotionSense",
                }
            )
    return hits + make_stops(hits, standing), hours, tries


def make_stops(hits: list[dict], standing: dict[int, np.ndarray]) -> list[dict]:
    """No recording has the moment when somebody runs and then stands still. The first network called this a fall, so
    we put it together: the motion until the last step, then the same person standing. Only for the training."""
    random, stops = np.random.default_rng(2), []
    for hit in [h for h in hits if h["source"] == "MotionSense" and h["person"] in standing][::8]:
        window, stand = hit["window"].copy(), standing[hit["person"]]
        last = BEFORE + int(random.integers(1, 25))
        start = int(random.integers(0, len(stand) - AFTER))
        window[last:] = stand[start : start + len(window) - last]
        stops.append(
            {"kind": "stop", "person": hit["person"], "window": window, "fall": 0, "source": "made"}
        )
    return stops


class Turned(keras.utils.PyDataset):
    """Half of every batch are falls. The angle of the phone is always another one."""

    def __init__(self, x: np.ndarray, y: np.ndarray, steps: int = 60, batch: int = 64):
        super().__init__(workers=1)
        self.x, self.falls, self.others = x, np.flatnonzero(y == 1), np.flatnonzero(y == 0)
        self.steps, self.half = steps, batch // 2
        self.random = np.random.default_rng(1)

    def __len__(self):
        return self.steps

    def __getitem__(self, index: int):
        rows = np.concatenate(
            [self.random.choice(part, self.half) for part in (self.falls, self.others)]
        )
        windows = self.x[rows].copy()
        # The old phone of MobiFall cannot measure more than 2 g. Without this the network would learn
        # to see the difference between two phones and not between a fall and a step.
        old = self.random.random(len(rows)) < 0.6
        windows[old, :, :3] = np.clip(windows[old, :, :3], -2, 2)
        windows = turn(windows, self.random)
        windows *= self.random.uniform(0.9, 1.15, (len(rows), 1, 1))
        windows += self.random.normal(0, 0.03, windows.shape)
        move = self.random.integers(-3, 4, len(rows))
        windows = np.stack([np.roll(w, m, 0) for w, m in zip(windows, move, strict=True)])
        return windows.astype(np.float32), np.repeat([1.0, 0.0], self.half).astype(np.float32)


def build_model() -> keras.Model:
    motion = keras.Input((BEFORE + AFTER, 6))
    length = layers.Lambda(
        lambda m: tf.stack(
            [tf.norm(m[..., :3] + 1e-6, axis=-1) - 1, tf.norm(m[..., 3:] + 1e-6, axis=-1)], -1
        )
    )(motion)
    x = layers.Concatenate()([motion, length])
    for filters, size in ((24, 7), (32, 5), (48, 5)):
        x = layers.Conv1D(filters, size, padding="same", use_bias=False)(x)
        x = layers.ReLU()(layers.BatchNormalization()(x))
        x = layers.MaxPooling1D()(x)
    x = layers.Dense(32, activation="relu")(layers.Dropout(0.4)(layers.Flatten()(x)))
    return keras.Model(motion, layers.Dense(1, activation="sigmoid")(layers.Dropout(0.3)(x)))


def train(x: np.ndarray, y: np.ndarray, epochs: int = 25) -> keras.Model:
    keras.utils.set_random_seed(4)
    model, data = build_model(), Turned(x, y)
    schedule = keras.optimizers.schedules.CosineDecay(2e-3, epochs * len(data))
    model.compile(keras.optimizers.AdamW(schedule, 1e-3), "binary_crossentropy")
    model.fit(data, epochs=epochs, verbose=0)
    return model


def simple_rule(windows: np.ndarray) -> np.ndarray:
    """What many apps do: a hit, then no motion, and the phone has another angle than before."""
    before, after = windows[:, :15, :3].mean(1), windows[:, -30:, :3].mean(1)
    cosine = (before * after).sum(1) / (
        np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1) + 1e-6
    )
    is_quiet = np.linalg.norm(windows[:, -30:, :3], axis=2).std(1) < 0.15
    return is_quiet & (cosine < np.cos(np.pi / 4))


def measure(hits: list[dict], alarm: np.ndarray, hours: dict, tries: dict) -> dict:
    fall = np.array([h["fall"] for h in hits]) == 1
    source = np.array([h["source"] for h in hits])
    kind = np.array([h["kind"] for h in hits])
    normal_hours = sum(hours.values())
    normal = ~fall & (source == "MotionSense")
    return {
        "falls": int(fall.sum()),
        "found": round(float(alarm[fall].mean()), 4),
        "found_by_kind": {
            text: round(float(alarm[kind == k].mean()), 3) for k, text in KINDS.items()
        },
        "actions": [
            {
                "action": text,
                "times": sum(tries[k] for k in kinds),
                "alarms": int(alarm[np.isin(kind, kinds)].sum()),
            }
            for text, kinds in ACTIONS.items()
        ],
        "normal_hours": round(normal_hours, 1),
        "alarms_in_normal_hours": int(alarm[normal].sum()),
        "made_stops": round(float(alarm[kind == "stop"].mean()), 4),
    }


def main() -> None:
    hits, hours, tries = read_all(Path(sys.argv[1]), Path(sys.argv[2]))
    has_window = np.array([h["window"] is not None for h in hits])
    x = np.stack(
        [
            np.zeros((BEFORE + AFTER, 6), np.float32) if h["window"] is None else h["window"]
            for h in hits
        ]
    )
    y = np.array([h["fall"] for h in hits])
    people = np.array([h["person"] for h in hits])
    print(
        len(y), "hits,", y.sum(), "falls,", (~has_window).sum(), "falls without a hit", flush=True
    )
    chance = np.zeros(len(y))
    for part in range(ROUNDS):
        is_test = people % ROUNDS == part
        model = train(x[~is_test & has_window], y[~is_test & has_window])
        turned = turn(x[is_test], np.random.default_rng(7))
        chance[is_test] = model.predict(turned, 256, verbose=0)[:, 0]
    chance[~has_window] = 0
    np.save("/tmp/fall_chances.npy", chance)
    for limit in (0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 0.98):
        print(limit, measure(hits, chance >= limit, hours, tries), flush=True)
    model = train(x[has_window], y[has_window])
    card = {
        "limit": LIMIT,
        "weights": model.count_params(),
        "people": 24,
        "network": measure(hits, chance >= LIMIT, hours, tries),
        "simple_rule": measure(hits, simple_rule(x) & has_window, hours, tries),
    }
    signature = [tf.TensorSpec((None, BEFORE + AFTER, 6), tf.float32, name="motion")]
    tf2onnx.convert.from_function(tf.function(lambda motion: model(motion, training=False), signature),
                                  signature, opset=17, output_path=str(ARTIFACTS / "falls.onnx"))  # fmt: skip
    (ARTIFACTS / "falls_card.json").write_text(json.dumps(card, indent=1) + "\n")
    print(json.dumps(card))


if __name__ == "__main__":
    main()
