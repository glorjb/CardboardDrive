"""Render final PDFs and decode every thermal page, independently of PNG export."""
from pathlib import Path
import sys

import cv2
import pymupdf as fitz
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardboarddrive.markers import dictionary

root = Path(__file__).resolve().parents[1]
target = root / "tmp" / "pdfs"
target.mkdir(parents=True, exist_ok=True)
detector = cv2.aruco.ArucoDetector(dictionary())
for width in (57, 58):
    folder = root / "output" / "markers" / f"{width}mm"
    with fitz.open(folder / "thermal-markers.pdf") as doc:
        assert len(doc) == 4
        for i, page in enumerate(doc):
            assert abs(page.rect.width / (72 / 25.4) - width) < 0.01
            pix = page.get_pixmap(dpi=203, alpha=False)
            image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
            _, ids, _ = detector.detectMarkers(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY))
            assert ids is not None and ids.ravel().tolist() == [i], (width, i, ids)
            pix.save(target / f"thermal-{width}mm-{i}.png")
    with fitz.open(folder / "placement-guide.pdf") as doc:
        page = doc[0]
        assert "55 mm" in page.get_text()
        page.get_pixmap(dpi=120).save(target / f"placement-{width}mm.png")
print("8 thermal PDF pages rendered and decoded; 2 placement guides rendered.")

