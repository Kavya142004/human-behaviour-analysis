"""Receives the motion of a phone over a wireless link that can break at any time.

Every sample has a number. The phone sends all samples that are not confirmed yet, and the server answers how many
it has without a gap. This is the idea of the acknowledgement number in TCP, but it also works when the page
was without network for some minutes.
"""

from datetime import timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Recording, Segment
from app.ml.activity import load_model_card, recognize
from app.ml.signal import RATE, STEP, WINDOW, cut_windows, pack, unpack

SHORT = 5  # seconds. A shorter change between two equal activities is a mistake of the network


def receive(db: Session, recording: Recording, first: int, data: bytes) -> bool:
    """Adds new samples. The answer is False when samples before them are missing."""
    recording.packets += 1
    recording.received_bytes += len(data)
    if first > recording.samples:
        return False
    samples = unpack(data)
    if first < recording.samples:  # the answer got lost, so the phone sent these samples again
        recording.repeated += 1
        samples = samples[recording.samples - first :]
    if len(samples) == 0:
        return True

    waiting = np.vstack([unpack(recording.rest), samples])
    start = recording.samples - len(waiting) + len(samples)  # number of the first waiting sample
    windows = cut_windows(waiting)
    for i, chances in enumerate(recognize(windows)):
        # The mean with the last answer makes the result calmer
        smooth = (chances + (recording.chances or chances)) / 2
        recording.chances = [round(float(c), 4) for c in chances]
        add_window(db, recording, start + i * STEP, load_model_card()["activities"][smooth.argmax()])
    recording.samples += len(samples)
    recording.rest = pack(waiting[len(windows) * STEP :]).tobytes()
    return True


def add_window(db: Session, recording: Recording, start: int, activity: str) -> None:
    """Makes the last segment longer or starts a new one."""
    begin = recording.started_at + timedelta(seconds=start / RATE)
    end = begin + timedelta(seconds=WINDOW / RATE)
    query = select(Segment).where(Segment.recording_id == recording.id).order_by(Segment.id.desc())
    last, before = [*db.scalars(query.limit(2)), None, None][:2]
    if last is None or last.activity != activity:
        is_mistake = before and before.activity == activity and last.ended_at - last.started_at < timedelta(seconds=SHORT)
        if not is_mistake:
            middle = begin if last is None else last.ended_at
            db.add(Segment(user_id=recording.user_id, recording_id=recording.id, activity=activity,
                           started_at=middle, ended_at=end))  # fmt: skip
            db.flush()
            return
        db.delete(last)
        last = before
    last.ended_at = end
    db.flush()
