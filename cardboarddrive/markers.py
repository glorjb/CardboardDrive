from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .settings import BoardConfig

IDS = (0, 1, 2, 3)
POSITIONS = ("TOP", "RIGHT", "BOTTOM", "LEFT")


def dictionary():
    return cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def board_points(config: BoardConfig) -> dict[int, np.ndarray]:
    """All printed markers upright; origin at wheel center; x right, y down, z away."""
    config.validate()
    r, s = config.radius_mm, config.marker_mm / 2
    corners = np.array([[-s, -s, 0], [s, -s, 0], [s, s, 0], [-s, s, 0]], np.float64)
    centers = [(0, -r, 0), (r, 0, 0), (0, r, 0), (-r, 0, 0)]
    return {i: corners + np.array(c) for i, c in zip(IDS, centers)}


def marker_image(marker_id: int, pixels: int = 300, margin: int = 32) -> np.ndarray:
    if marker_id not in IDS:
        raise ValueError("Use marker IDs 0, 1, 2, 3 from DICT_4X4_50.")
    marker = cv2.aruco.generateImageMarker(dictionary(), marker_id, pixels, borderBits=1)
    return cv2.copyMakeBorder(marker, margin, margin, margin, margin, cv2.BORDER_CONSTANT, value=255)


def export_markers(folder: Path, config: BoardConfig) -> list[Path]:
    config.validate()
    folder.mkdir(parents=True, exist_ok=True)
    # Six ArUco cells per edge: use an integer number of thermal printer dots per cell.
    px = max(60, round(config.marker_mm * config.dpi / 25.4 / 6) * 6)
    margin = round(4 * config.dpi / 25.4)
    actual_mm = px * 25.4 / config.dpi
    paths = []
    pdf_path = folder / "thermal-markers.pdf"
    page_h = actual_mm + 27
    pdf = canvas.Canvas(str(pdf_path), pagesize=(config.paper_mm * mm, page_h * mm))
    pdf.setTitle("CardboardDrive - four thermal markers - print at actual size")
    for marker_id, position in zip(IDS, POSITIONS):
        img = Image.fromarray(marker_image(marker_id, px, margin))
        png = folder / f"marker-{marker_id}-{position.lower()}.png"
        img.save(png, dpi=(config.dpi, config.dpi))
        paths.append(png)
        full_mm = img.width * 25.4 / config.dpi
        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawCentredString(config.paper_mm * mm / 2, (page_h - 5) * mm, f"{marker_id} / {position}   ^ UP")
        pdf.drawImage(ImageReader(img), (config.paper_mm - full_mm) / 2 * mm, 13 * mm,
                      full_mm * mm, full_mm * mm, mask=None)
        pdf.setFont("Helvetica", 6)
        pdf.drawCentredString(config.paper_mm * mm / 2, 8 * mm, f"Black square {actual_mm:.2f} mm. Keep white margin.")
        pdf.drawCentredString(config.paper_mm * mm / 2, 4 * mm, "Print 100% / actual size. No fit-to-page.")
        pdf.showPage()
    pdf.save()
    paths.append(pdf_path)
    guide = folder / "placement-guide.pdf"
    export_guide(guide, config, actual_mm)
    paths.append(guide)
    (folder / "layout.json").write_text(json.dumps({"dictionary": "DICT_4X4_50", "ids": IDS,
        "diameter_mm": config.diameter_mm, "marker_mm_requested": config.marker_mm,
        "marker_mm_printed": actual_mm, "radius_mm": config.radius_mm,
        "orientation": "All UP arrows point to TOP of wheel when neutral"}, indent=2), encoding="utf-8")
    return paths


def export_guide(path: Path, config: BoardConfig, actual_mm: float):
    from reportlab.lib.pagesizes import A4
    pdf = canvas.Canvas(str(path), pagesize=A4)
    pdf.setTitle("CardboardDrive marker placement guide")
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(18 * mm, 276 * mm, "CARDBOARDDRIVE")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(18 * mm, 267 * mm, "Marker placement / camera-facing side / schematic")
    cx, cy, scale = 105 * mm, 162 * mm, min(165 / config.diameter_mm, 0.65) * mm
    pdf.setLineWidth(1)
    pdf.circle(cx, cy, config.diameter_mm / 2 * scale)
    pdf.line(cx - 5 * mm, cy, cx + 5 * mm, cy)
    pdf.line(cx, cy - 5 * mm, cx, cy + 5 * mm)
    for marker_id, points in board_points(config).items():
        center = points.mean(axis=0)
        s = config.marker_mm * scale
        x, y = cx + center[0] * scale - s / 2, cy - center[1] * scale - s / 2
        pdf.drawImage(ImageReader(Image.fromarray(marker_image(marker_id, 300, 0))), x, y, s, s)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawCentredString(x + s / 2, y + s + 3 * mm, f"{marker_id} {POSITIONS[marker_id]}   ^")
    lines = [f"Cardboard diameter: {config.diameter_mm:g} mm. Mark its exact center.",
             f"Each marker CENTER is {config.radius_mm:g} mm from the cardboard center.",
             "0 = top, 1 = right, 2 = bottom, 3 = left (camera-facing side).",
             "All four UP arrows point toward the TOP of the wheel at neutral.",
             "Do not rotate individual markers to point outward. Keep them upright.",
             f"Black square: approx. {actual_mm:.2f} mm at {config.dpi} dpi; measure after printing.",
             "Keep at least 4 mm white border. Cut outside the white border.",
             "Attach flat. Avoid shiny tape over markers; use tape on the back.",
             "Grip the outer rim. Keep at least one full marker visible; two or more is better.",
             "Flatten paper under each sticker. Do not bridge raised folds with a code.",
             "Uneven cardboard edges are fine. Measure marker positions from the chosen center.",
             "Use a ruler for placement. This drawing is NOT a full-size template.",
             "Thermal app: choose monochrome, no dithering, no image enhancement.",
             "If a phone printer app rescales PNGs, measure and adjust before attaching."]
    pdf.setFont("Helvetica", 9)
    for i, line in enumerate(lines):
        pdf.drawString(18 * mm, (67 - i * 4.2) * mm, line)
    pdf.save()

