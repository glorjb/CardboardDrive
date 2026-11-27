"""Extract timestamped review frames from a user-supplied local recording."""
import argparse
from pathlib import Path
import json

import cv2
from PIL import Image, ImageDraw

parser = argparse.ArgumentParser()
parser.add_argument("video")
parser.add_argument("--out", default="tmp/flicker-review")
args = parser.parse_args()
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
cap = cv2.VideoCapture(args.video)
fps = cap.get(cv2.CAP_PROP_FPS)
count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
duration = count / fps
print(json.dumps(dict(fps=fps, frames=count, width=width, height=height, duration=duration)))
times = [duration * i / 11 for i in range(12)]
thumb_w = 640
thumb_h = round(height / width * thumb_w)
sheet = Image.new("RGB", (thumb_w * 3, (thumb_h + 28) * 4), "#151a1d")
draw = ImageDraw.Draw(sheet)
for i, seconds in enumerate(times):
    cap.set(cv2.CAP_PROP_POS_MSEC, min(seconds, duration - 1 / fps) * 1000)
    ok, frame = cap.read()
    if not ok:
        continue
    path = out / f"frame-{i:02d}.png"
    cv2.imwrite(str(path), frame)
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).resize((thumb_w, thumb_h))
    x, y = (i % 3) * thumb_w, (i // 3) * (thumb_h + 28)
    sheet.paste(img, (x, y + 28))
    draw.text((x + 10, y + 6), f"{seconds:.2f} s", fill="white")
cap.release()
sheet.save(out / "contact-sheet.jpg")
