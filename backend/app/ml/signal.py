"""The motion of a phone as numbers. The phone, the training and the application use the same rules."""

import numpy as np

RATE = 25  # samples per second. Fewer cost accuracy, more only cost data (bench/link.py)
WINDOW = 64  # samples, 2.56 seconds
STEP = 32  # a new window starts every 1.28 seconds
# A sample is six numbers with one byte each: acceleration in steps of 0.05 g, rotation in steps of 0.1 rad/s
STEPS = np.array([0.05, 0.05, 0.05, 0.1, 0.1, 0.1], np.float32)
SAMPLE_BYTES = 6


def pack(samples: np.ndarray) -> np.ndarray:
    """From g and rad/s to small whole numbers."""
    return np.clip(np.round(samples / STEPS), -128, 127).astype(np.int8)


def unpack(data: bytes) -> np.ndarray:
    return np.frombuffer(data, np.int8).reshape(-1, 6) * STEPS


def cut_windows(samples: np.ndarray) -> np.ndarray:
    """Windows that overlap by half: count x WINDOW x 6."""
    count = max((len(samples) - WINDOW) // STEP + 1, 0)
    return np.stack([samples[i * STEP : i * STEP + WINDOW] for i in range(count)]) if count else np.zeros((0, WINDOW, 6), np.float32)
