"""Trains the network that knows what a person is doing from the motion of the phone.

    python -m ml.train_activity <folder "motion-sense-master/data">

Data: MotionSense by Mohammad Malekzadeh and others (MIT License): 24 people with an iPhone in the front
pocket, 50 samples per second. The test uses five people who are not in the training.
"""

import json
import sys
from pathlib import Path

import keras
import numpy as np
import tensorflow as tf
import tf2onnx
from keras import layers
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score

from app.ml.signal import RATE, WINDOW
from ml.motion import ACTIVITIES, TEST, VALIDATION, read_all

ARTIFACTS = Path("app/ml/artifacts")


def random_turns(count: int, random: np.random.Generator) -> np.ndarray:
    """Random rotations in space (QR decomposition), because everybody carries the phone differently."""
    q, r = np.linalg.qr(random.normal(size=(count, 3, 3)))
    q *= np.sign(np.einsum("nii->ni", r))[:, None]
    q[:, 0] *= np.sign(np.linalg.det(q))[:, None]
    return q.astype(np.float32)


def turn(windows: np.ndarray, random: np.random.Generator) -> np.ndarray:
    # Android and iPhone use opposite signs for the acceleration
    signs = random.choice([-1, 1], (len(windows), 1, 1)).astype(np.float32)
    motion = np.einsum("nti,nij->ntj", windows[..., :3], random_turns(len(windows), random)) * signs
    # Browsers do not agree on the order of the rotation axes, so the rotation gets its own turn
    rotation = np.einsum("nti,nij->ntj", windows[..., 3:], random_turns(len(windows), random))
    return np.concatenate([motion, rotation], -1)


class Turned(keras.utils.PyDataset):
    """All training windows, in every epoch with other angles and a little stronger or weaker."""

    def __init__(self, x: np.ndarray, y: np.ndarray, batch: int = 64):
        super().__init__(workers=1)
        self.x, self.y, self.batch = x, y, batch
        self.random = np.random.default_rng(1)
        self.order = self.random.permutation(len(x))

    def __len__(self):
        return len(self.x) // self.batch

    def __getitem__(self, index: int):
        rows = self.order[index * self.batch : (index + 1) * self.batch]
        windows = turn(self.x[rows], self.random)
        strength = self.random.uniform(0.9, 1.1, (len(rows), 1, 1)).astype(np.float32)
        noise = self.random.normal(0, 0.02, windows.shape).astype(np.float32)
        return windows * strength + noise, self.y[rows]

    def on_epoch_end(self):
        self.order = self.random.permutation(len(self.x))


def build_model() -> keras.Model:
    motion = keras.Input((WINDOW, 6))
    # The length of both vectors does not depend on the angle of the phone
    length = layers.Lambda(
        lambda m: tf.stack([tf.norm(m[..., :3] + 1e-6, axis=-1) - 1, tf.norm(m[..., 3:] + 1e-6, axis=-1)], -1)
    )(motion)
    x = layers.Concatenate()([motion, length])
    for filters, size in ((48, 7), (64, 5), (96, 5)):
        x = layers.Conv1D(filters, size, padding="same", use_bias=False)(x)
        x = layers.ReLU()(layers.BatchNormalization()(x))
        x = layers.MaxPooling1D()(x)
    x = layers.Bidirectional(layers.GRU(32))(layers.Dropout(0.3)(x))
    return keras.Model(motion, layers.Dense(len(ACTIVITIES), activation="softmax")(layers.Dropout(0.4)(x)))


def train(x, y, people, epochs: int = 15) -> keras.Model:
    keras.utils.set_random_seed(3)
    is_check, is_test = np.isin(people, list(VALIDATION)), np.isin(people, list(TEST))
    chosen = ~is_check & ~is_test
    weights = len(y[chosen]) / (len(ACTIVITIES) * np.bincount(y[chosen]))
    model = build_model()
    data = Turned(x[chosen], y[chosen])
    schedule = keras.optimizers.schedules.CosineDecay(2e-3, epochs * len(data))
    model.compile(keras.optimizers.AdamW(schedule, 1e-3), "sparse_categorical_crossentropy", metrics=["accuracy"])
    turned = turn(x[is_check], np.random.default_rng(5))
    model.fit(data, epochs=epochs, validation_data=(turned, y[is_check]),
              class_weight=dict(enumerate(np.sqrt(weights))), verbose=2)  # fmt: skip
    return model


def measure(truth: np.ndarray, answer: np.ndarray) -> dict:
    table = confusion_matrix(truth, answer, labels=range(len(ACTIVITIES)))
    return {
        "windows": len(truth),
        "accuracy": round(float((truth == answer).mean()), 4),
        "macro_f1": round(float(f1_score(truth, answer, average="macro")), 4),
        "table": table.tolist(),
    }


def simple_features(x: np.ndarray) -> np.ndarray:
    """What people used before neural networks: mean, spread and frequencies of the vector lengths."""
    lengths = np.stack([np.linalg.norm(x[..., :3], axis=-1), np.linalg.norm(x[..., 3:], axis=-1)], -1)
    waves = np.abs(np.fft.rfft(lengths - lengths.mean(1, keepdims=True), axis=1))[:, 1:20]
    return np.hstack([lengths.mean(1), lengths.std(1), lengths.max(1), lengths.min(1), waves.reshape(len(x), -1)])


def main() -> None:
    x, y, people = read_all(Path(sys.argv[1]))
    is_test = np.isin(people, list(TEST))
    model = train(x, y, people)
    turned = turn(x[is_test], np.random.default_rng(6))
    forest = RandomForestClassifier(300, class_weight="balanced", random_state=1, n_jobs=2)
    forest.fit(simple_features(x[~is_test]), y[~is_test])
    card = {
        "activities": ACTIVITIES,
        "rate": RATE,
        "weights": model.count_params(),
        "people": {"training": 24 - len(TEST) - len(VALIDATION), "test": len(TEST)},
        "training": int((~is_test & ~np.isin(people, list(VALIDATION))).sum()),
        "test": measure(y[is_test], model.predict(x[is_test], 256, verbose=0).argmax(1)),
        "test_turned": measure(y[is_test], model.predict(turned, 256, verbose=0).argmax(1)),
        "simple": measure(y[is_test], forest.predict(simple_features(x[is_test]))),
    }
    signature = [tf.TensorSpec((None, WINDOW, 6), tf.float32, name="motion")]
    tf2onnx.convert.from_function(tf.function(lambda motion: model(motion, training=False), signature),
                                  signature, opset=17, output_path=str(ARTIFACTS / "activity.onnx"))  # fmt: skip
    (ARTIFACTS / "model_card.json").write_text(json.dumps(card, indent=1) + "\n")
    print(json.dumps(card, indent=None))


if __name__ == "__main__":
    main()
