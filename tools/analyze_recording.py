"""Local replay diagnostics; a mirrored screen recording is not a raw camera."""
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardboarddrive.settings import BoardConfig
from cardboarddrive.vision import CameraModel, WheelTracker

video = sys.argv[1]
cap = cv2.VideoCapture(video)
fps = cap.get(cv2.CAP_PROP_FPS)
trackers = {size: WheelTracker(BoardConfig(marker_mm=size)) for size in (32, 38)}
raw_counts = Counter()
messages = {s: Counter() for s in trackers}
rows = []
index = 0
while True:
    ok, frame = cap.read()
    if not ok:
        break
    # The app correctly mirrors only the displayed preview. Undo it for replay.
    frame = cv2.flip(frame, 1)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    corners, ids, rejected = trackers[32].detector.detectMarkers(gray)
    count = len(ids) if ids is not None else 0
    raw_counts[count] += 1
    model = CameraModel.approximate(frame.shape[1], frame.shape[0])
    row = dict(frame=index, seconds=index / fps, decoded=count)
    for size, tracker in trackers.items():
        pose = tracker.estimate(corners, ids, model)
        good = pose.angle is not None and pose.confidence >= 0.30
        messages[size][pose.message or ("accepted" if good else "low confidence")] += 1
        row[str(size)] = dict(accepted=good, angle=pose.angle, confidence=pose.confidence,
                              used=list(pose.marker_ids), error=pose.error_px, tilt=pose.tilt_deg, message=pose.message)
    rows.append(row)
    index += 1
cap.release()
out = Path("tmp/flicker-review/replay.json")
out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
print(json.dumps(dict(frames=index, decoded=dict(raw_counts), results={s: dict(v) for s,v in messages.items()}), indent=2))
for row in rows:
    if row['decoded'] == 4 and not row['32']['accepted']:
        print("decoded all four but rejected:", json.dumps(row))
        if row['seconds'] > 4:
            break
