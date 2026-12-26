"""Two questions about the wireless link, answered with the five people of the test.

    python -m bench.link <folder "motion-sense-master/data">

1. How much data does the phone have to send? Fewer samples and smaller numbers save data, but the network
   knows less. The server fills the gaps between samples with straight lines.
2. What arrives over a bad mobile network? The same protocol as in the app (all samples without confirmation
   are sent again) and a phone that sends every packet only once use the same bad link.
"""

import json
import random
import sys
from pathlib import Path

import numpy as np

from app.ml.activity import recognize
from app.ml.signal import RATE, STEPS, cut_windows
from ml.motion import FOLDERS, TEST, read_recording

OUT = Path("app/data/link.json")
PACKET = 2  # seconds
LARGEST = 20 * RATE  # samples in one packet


def read_tests(folder: Path, rate: float) -> list[tuple[int, np.ndarray]]:
    files = sorted((folder / "A_DeviceMotion_data").glob("*/sub_*.csv"))
    return [(FOLDERS[f.parent.name[:3]], read_recording(f, rate)) for f in files if int(f.stem[4:]) in TEST]


def make_smaller(samples: np.ndarray, size: int) -> np.ndarray:
    """What is left after the way over the network with one or two bytes for each number."""
    steps, most = (STEPS, 127) if size == 1 else (STEPS / 10, 32_767)
    return np.clip(np.round(samples / steps), -most, most) * steps


def accuracy(folder: Path, rate: float, size: int) -> float:
    right = total = 0
    for activity, samples in read_tests(folder, rate):
        sent = make_smaller(samples, size)
        times = np.arange(0, len(sent) - 1, rate / RATE)
        full = np.stack([np.interp(times, np.arange(len(sent)), column) for column in sent.T], 1)
        answers = recognize(cut_windows(full)).argmax(1)
        right, total = right + (answers == activity).sum(), total + len(answers)
    return round(float(right / total), 4)


def drive(loss: float, tunnel: int, seconds: int = 1800, seed: int = 1) -> dict:
    """Half an hour with a bad link. A request or its answer can get lost, in the tunnel nothing works."""
    luck = random.Random(seed)
    made = confirmed = received = sent = once = 0
    for now in range(0, seconds, PACKET):
        made += PACKET * RATE
        if 600 <= now < 600 + tunnel:
            continue
        once += PACKET * RATE if luck.random() >= loss else 0
        while confirmed < made:
            count = min(made - confirmed, LARGEST)
            sent += count
            if luck.random() < loss:
                break  # the request is lost, try again two seconds later
            received = max(received, confirmed + count)
            if luck.random() < loss:
                break  # the answer is lost
            confirmed += count
    return {
        "loss": loss,
        "tunnel": tunnel,
        "arrived": round(received / made, 4),
        "sent_once": round(once / made, 4),
        "extra_data": round(sent / made - 1, 4),
    }


def main() -> None:
    folder = Path(sys.argv[1])
    choices = [(50, 2), (25, 2), (25, 1), (12.5, 1), (6.25, 1), (3.125, 1)]
    rates = []
    for rate, size in choices:
        per_hour = rate * 6 * size * 3600 / 1e6
        rates.append({"rate": rate, "bytes": size, "mb_per_hour": round(per_hour, 2), "accuracy": accuracy(folder, rate, size)})
        print(rates[-1])
    links = [drive(loss, tunnel) for loss, tunnel in ((0, 0), (0.1, 0), (0.3, 0), (0.5, 0), (0.1, 300))]
    print(*links, sep="\n")
    OUT.write_text(json.dumps({"rates": rates, "links": links}, indent=1) + "\n")


if __name__ == "__main__":
    main()
