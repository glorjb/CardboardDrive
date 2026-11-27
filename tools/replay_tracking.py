"""Compare tracking on local recordings; never publishes controller output."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardboarddrive.settings import BoardConfig
from cardboarddrive.vision import WheelTracker

parser = argparse.ArgumentParser()
parser.add_argument("video")
parser.add_argument("--mirrored", action="store_true")
parser.add_argument("--width", type=int, default=0)
parser.add_argument("--marker-mm", type=float, default=32)
parser.add_argument("--radius-mm", type=float, default=71)
parser.add_argument("--report", default="tmp/flicker-review/replay-current.json")
args = parser.parse_args()
tracker = WheelTracker(BoardConfig(marker_mm=args.marker_mm, radius_mm=args.radius_mm))
cap = cv2.VideoCapture(args.video)
fps = cap.get(cv2.CAP_PROP_FPS)
rows = []
while True:
    ok, frame = cap.read()
    if not ok:
        break
    if args.mirrored:
        frame = cv2.flip(frame, 1)
    if args.width:
        frame = cv2.resize(frame, (args.width, round(frame.shape[0] * args.width / frame.shape[1])))
    corners, ids = tracker.detect_markers(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    from cardboarddrive.vision import CameraModel
    pose = tracker.estimate(corners, ids, CameraModel.approximate(frame.shape[1], frame.shape[0]))
    count = len(ids) if ids is not None else 0
    rows.append(dict(seconds=len(rows) / fps, decoded=count, used=len(pose.marker_ids),
                     valid=pose.angle is not None and pose.confidence >= 0.3, angle=pose.angle,
                     confidence=pose.confidence, error=pose.error_px, message=pose.message))
cap.release()
decoded = [r for r in rows if r['decoded']]
summary = dict(frames=len(rows), frames_with_codes=len(decoded), valid_when_codes_decoded=sum(r['valid'] for r in decoded),
               messages=dict(Counter(r['message'] or ('accepted' if r['valid'] else 'low confidence') for r in rows)))
path = Path(args.report)
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(dict(summary=summary, frames=rows), indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
