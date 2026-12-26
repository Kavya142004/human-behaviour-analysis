"""Three minutes for a computer without motion sensors, put together from recordings of one test person.
The same three minutes with the answers of the network are the picture on the start page.

    python -m ml.make_example <folder "motion-sense-master/data">
"""

import json
import sys
from pathlib import Path

import numpy as np

from app.ml.activity import load_model_card, recognize
from app.ml.signal import RATE, STEP, cut_windows, pack, unpack
from ml.motion import read_recording

PERSON = 14
PARTS = (("sit_5", 20), ("wlk_7", 45), ("ups_3", 25), ("wlk_8", 20), ("jog_9", 40), ("std_6", 30))


def main() -> None:
    folder = Path(sys.argv[1]) / "A_DeviceMotion_data"
    parts = [read_recording(folder / name / f"sub_{PERSON}.csv")[5 * RATE :][: s * RATE] for name, s in PARTS]
    samples = np.concatenate(parts)
    data = pack(samples).tobytes()
    Path("app/data/example.bin").write_bytes(data)

    samples = unpack(data)
    strength = np.linalg.norm(samples[:, :3], axis=1)
    columns = strength[: len(strength) // 10 * 10].reshape(-1, 10)  # 0.4 seconds each
    names = load_model_card()["activities"]
    picture = {
        "wave": [[round(float(c.min()), 2), round(float(c.max()), 2)] for c in columns],
        "answers": [names[row.argmax()] for row in recognize(cut_windows(samples))],
        "answer_seconds": STEP / RATE,
    }
    Path("../frontend/public/example.json").write_text(json.dumps(picture))
    print(len(samples) / RATE, "seconds")


if __name__ == "__main__":
    main()
