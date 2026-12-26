"""Did the person fall? First a simple rule finds hits, then a small network looks at the seconds around the hit.

The application does this on the phone (frontend/src/lib/falls.ts), because an alarm must also work without a connection.
This file has the same rules for the training and the tests.
"""

import json
from pathlib import Path

import numpy as np

HIT = 1.6  # g. Weaker hits are quiet steps or sitting down. 1 g is only the gravity
BEFORE, AFTER = 36, 64  # samples: 1.4 seconds before and 2.6 seconds after the hit
NEAR = 25  # samples. Only the strongest hit within one second counts
CARD = Path(__file__).parent / "artifacts/falls_card.json"


def load_card() -> dict:
    """How good the network is, measured with people that it did not know."""
    return json.loads(CARD.read_text())


def find_hits(samples: np.ndarray) -> list[int]:
    """The numbers of all samples with a hit that have enough samples around them."""
    strength = np.linalg.norm(samples[:, :3], axis=1)
    hits = []
    for i in range(BEFORE, len(samples) - AFTER + 1):
        if (
            strength[i] >= HIT
            and strength[i] > strength[i - NEAR : i].max()
            and strength[i] >= strength[i : i + NEAR + 1].max()
        ):
            hits.append(i)
    return hits


def cut_hits(samples: np.ndarray, hits: list[int]) -> np.ndarray:
    """One window for every hit: count x 100 x 6."""
    windows = [samples[i - BEFORE : i + AFTER] for i in hits]
    return np.stack(windows) if windows else np.zeros((0, BEFORE + AFTER, 6), np.float32)
