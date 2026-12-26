"""What is the person doing? Four chances for every window of motion."""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime

FOLDER = Path(__file__).parent / "artifacts"


@lru_cache
def load_network() -> onnxruntime.InferenceSession:
    return onnxruntime.InferenceSession(FOLDER / "activity.onnx", providers=["CPUExecutionProvider"])


@lru_cache
def load_model_card() -> dict:
    return json.loads((FOLDER / "model_card.json").read_text())


def recognize(windows: np.ndarray) -> np.ndarray:
    """Chances for still, walking, stairs and running, one row for every window."""
    if len(windows) == 0:
        return np.zeros((0, 4), np.float32)
    return load_network().run(None, {"motion": windows.astype(np.float32)})[0]
