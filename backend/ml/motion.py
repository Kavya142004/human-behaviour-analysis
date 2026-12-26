"""Reads the MotionSense recordings."""

from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.signal import RATE, cut_windows

# Sitting and standing differ only in the angle of the phone, and that depends on the trousers.
ACTIVITIES = ("still", "walking", "stairs", "running")
FOLDERS = {"sit": 0, "std": 0, "wlk": 1, "ups": 2, "dws": 2, "jog": 3}
COLUMNS = [f"{kind}.{axis}" for kind in ("gravity", "userAcceleration", "rotationRate") for axis in "xyz"]
TEST = {3, 8, 14, 19, 22}
VALIDATION = {6, 11, 20}


def read_recording(path: Path, rate: int = RATE) -> np.ndarray:
    """Acceleration with gravity in g, rotation in rad/s. The mean of neighbours reduces the rate."""
    table = pd.read_csv(path)[COLUMNS].to_numpy(np.float32)
    samples = np.hstack([table[:, :3] + table[:, 3:6], table[:, 6:]])
    times = np.arange(0, len(samples) - 1, 50 / rate)
    smooth = samples if rate == 50 else (samples + np.roll(samples, -1, 0)) / 2
    return np.stack([np.interp(times, np.arange(len(samples)), column) for column in smooth.T], 1)


def read_all(folder: Path, rate: int = RATE) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x, y, people = [], [], []
    for path in sorted((folder / "A_DeviceMotion_data").glob("*/sub_*.csv")):
        windows = cut_windows(read_recording(path, rate))
        x.append(windows)
        y += [FOLDERS[path.parent.name[:3]]] * len(windows)
        people += [int(path.stem[4:])] * len(windows)
    return np.concatenate(x).astype(np.float32), np.array(y), np.array(people)
