from __future__ import annotations

from dataclasses import dataclass
import json
from itertools import combinations
import math
from pathlib import Path
import time

import cv2
import numpy as np

from .markers import board_points, dictionary
from .settings import BoardConfig


@dataclass
class CameraModel:
    matrix: np.ndarray
    distortion: np.ndarray
    size: tuple[int, int]
    calibrated: bool = False

    @classmethod
    def approximate(cls, width: int, height: int):
        f = width * 0.9
        return cls(np.array([[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]], np.float64),
                   np.zeros(5), (width, height))

    def scaled(self, width: int, height: int):
        if abs(width / height - self.size[0] / self.size[1]) > 0.02:
            raise ValueError("Camera calibration aspect ratio differs. Recalibrate at this resolution.")
        k = self.matrix.copy()
        k[0] *= width / self.size[0]
        k[1] *= height / self.size[1]
        return CameraModel(k, self.distortion, (width, height), self.calibrated)

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"matrix": self.matrix.tolist(), "distortion": self.distortion.tolist(),
                                    "size": self.size, "calibrated": self.calibrated}, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        k = np.array(raw["matrix"], np.float64)
        d = np.array(raw["distortion"], np.float64)
        size = tuple(raw["size"])
        if k.shape != (3, 3) or not np.isfinite(k).all() or k[0, 0] <= 0 or k[1, 1] <= 0:
            raise ValueError("Invalid camera matrix.")
        if d.size not in (4, 5, 8, 12, 14) or not np.isfinite(d).all() or len(size) != 2 or min(size) <= 0:
            raise ValueError("Invalid distortion or image size.")
        return cls(k, d, size, bool(raw.get("calibrated", True)))


@dataclass
class Pose:
    angle: float | None
    confidence: float
    marker_ids: tuple[int, ...]
    error_px: float = 0.0
    tilt_deg: float = 0.0
    latency_ms: float = 0.0
    corners: tuple = ()
    centers: np.ndarray | None = None
    message: str = ""
    detected_ids: tuple[int, ...] = ()
    layout_error_px: float | None = None
    pitch_deg: float | None = None


def rotation_angle(rotation: np.ndarray) -> float:
    """Z-axis twist / closest in-plane rotation, correcting foreshortening.

    This is the polar rotation of the upper 2x2 block, not a mean of projected
    marker edge angles. For R = tilt_xy @ Rz(theta), it recovers theta.
    """
    return math.degrees(math.atan2(rotation[1, 0] - rotation[0, 1], rotation[0, 0] + rotation[1, 1]))


def pedal_pitch(rotation: np.ndarray) -> float:
    """Camera-vertical tilt of plane normal; independent of in-plane steering.

    Positive: top edge moves toward the camera (away from a facing driver).
    Using the normal instead of local board Y avoids coupling pedal direction
    to the wheel's steering rotation.
    """
    return math.degrees(math.atan2(-rotation[1, 2], rotation[2, 2]))


class WheelTracker:
    def __init__(self, config: BoardConfig | None = None, camera: CameraModel | None = None):
        self.config = config or BoardConfig()
        self.points = board_points(self.config)
        params = cv2.aruco.DetectorParameters()
        params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        params.adaptiveThreshWinSizeMin = 3
        params.adaptiveThreshWinSizeMax = 33
        params.adaptiveThreshWinSizeStep = 10
        params.minMarkerPerimeterRate = 0.025
        self.detector = cv2.aruco.ArucoDetector(dictionary(), params)
        recovery_params = cv2.aruco.DetectorParameters()
        recovery_params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        recovery_params.adaptiveThreshWinSizeMax = 63
        recovery_params.adaptiveThreshWinSizeStep = 4
        recovery_params.minMarkerPerimeterRate = 0.025
        self.recovery_detector = cv2.aruco.ArucoDetector(dictionary(), recovery_params)
        self.local_contrast = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        self.camera = camera
        self.min_confidence = 0.30

    def detect_markers(self, gray):
        corners, ids, _ = self.detector.detectMarkers(gray)
        present = set(int(i) for i in ids.ravel()) if ids is not None else set()
        if len(present.intersection(self.points)) == 4:
            return corners, ids
        recovered, recovered_ids, _ = self.recovery_detector.detectMarkers(self.local_contrast.apply(gray))
        if recovered_ids is None:
            return corners, ids
        merged = list(corners)
        merged_ids = list(ids.ravel()) if ids is not None else []
        for corner, marker_id in zip(recovered, recovered_ids.ravel()):
            marker_id = int(marker_id)
            if marker_id in self.points and marker_id not in present:
                merged.append(corner)
                merged_ids.append(marker_id)
                present.add(marker_id)
        return merged, np.asarray(merged_ids, np.int32).reshape(-1, 1) if merged_ids else None

    def estimate(self, corners, ids, camera: CameraModel) -> Pose:
        if ids is None:
            return Pose(None, 0, (), message="No markers detected")
        selected = [(int(i), np.asarray(c, np.float64).reshape(4, 2)) for c, i in zip(corners, np.asarray(ids).flatten()) if int(i) in self.points]
        if not selected:
            return Pose(None, 0, (), message="Expected IDs 0, 1, 2, 3")
        if len({i for i, _ in selected}) != len(selected):
            return Pose(None, 0, (), corners=tuple(c for _, c in selected),
                        detected_ids=tuple(i for i, _ in selected), message="Duplicate marker IDs - use one of each")
        obj = np.concatenate([self.points[i] for i, _ in selected])
        img = np.concatenate([c for _, c in selected])
        undistorted = cv2.undistortPoints(img.reshape(-1, 1, 2), camera.matrix, camera.distortion, P=camera.matrix).reshape(-1, 2)
        layout_error = None
        if len(selected) > 1:
            all_h, _ = cv2.findHomography(obj[:, :2], undistorted, 0)
            if all_h is not None:
                predicted = cv2.perspectiveTransform(obj[:, :2].reshape(-1, 1, 2), all_h).reshape(-1, 2)
                layout_error = float(np.sqrt(np.mean(np.sum((predicted - undistorted) ** 2, axis=1))))

        def annotate(pose):
            # Decoding and pose acceptance are different. Never hide readable codes
            # merely because their shared board geometry failed verification.
            pose.corners = tuple(c for _, c in selected)
            pose.detected_ids = tuple(i for i, _ in selected)
            pose.layout_error_px = layout_error
            return pose

        # Fit every decoded marker first. A corner RANSAC mask can mark one corner
        # per marker as an outlier even when the complete board is a good pose.
        # The old all-four-mask-bits requirement then discarded every marker.
        full = self._fit_group(selected, camera)
        if full.angle is not None and full.confidence >= self.min_confidence:
            return annotate(full)
        if len(selected) == 1:
            return annotate(full)

        best_weak = full
        tried = {tuple(i for i, _ in selected)}
        homography, _ = cv2.findHomography(obj[:, :2], undistorted, cv2.RANSAC, 3.0)
        if homography is not None:
            predicted = cv2.perspectiveTransform(obj[:, :2].reshape(-1, 1, 2), homography).reshape(-1, 2)
            # Select complete squares by their aggregate reprojection error, not
            # a brittle AND of four independently classified corner mask bits.
            residuals = np.sqrt(np.mean(np.sum((predicted - undistorted).reshape(-1, 4, 2) ** 2, axis=2), axis=1))
            consistent = [entry for entry, error in zip(selected, residuals) if error <= 4.0]
            if consistent and len(consistent) < len(selected):
                tried.add(tuple(i for i, _ in consistent))
                partial = self._fit_group(consistent, camera)
                if partial.angle is not None and partial.confidence >= self.min_confidence:
                    return annotate(partial)
                if partial.confidence > best_weak.confidence:
                    best_weak = partial
        # There are at most four codes: whole-marker consensus is bounded to 15
        # groups and avoids mixing three unrelated inlier corners from each code.
        for count in range(len(selected) - 1, 0, -1):
            candidates = []
            for group in combinations(selected, count):
                key = tuple(i for i, _ in group)
                if key in tried:
                    continue
                candidate = self._fit_group(group, camera)
                if candidate.angle is not None and candidate.confidence >= self.min_confidence:
                    candidates.append(candidate)
                elif candidate.confidence > best_weak.confidence:
                    best_weak = candidate
            if candidates:
                return annotate(max(candidates, key=lambda p: p.confidence))
        if best_weak.angle is not None:
            return annotate(best_weak)
        if full.message == "Marker geometry does not fit":
            full.message = "Codes readable; check black-square size and distances to marker CENTERS"
        return annotate(full)

    def _fit_group(self, selected, camera: CameraModel) -> Pose:
        used = tuple(i for i, _ in selected)
        obj = np.concatenate([self.points[i] for i, _ in selected if i in used])
        img = np.concatenate([c for i, c in selected if i in used])
        ok, rvecs, tvecs, _ = cv2.solvePnPGeneric(obj, img, camera.matrix, camera.distortion, flags=cv2.SOLVEPNP_IPPE)
        candidates = []
        if ok:
            for rv, tv in zip(rvecs, tvecs):
                rotation = cv2.Rodrigues(rv)[0]
                if tv[2, 0] <= 0 or rotation[2, 2] < math.cos(math.radians(75)):
                    continue
                projected = cv2.projectPoints(obj, rv, tv, camera.matrix, camera.distortion)[0].reshape(-1, 2)
                error = float(np.sqrt(np.mean(np.sum((projected - img) ** 2, axis=1))))
                if math.isfinite(error):
                    candidates.append((error, rv, tv))
        if not candidates:
            return Pose(None, 0, used, message="Excessive tilt or invalid pose")
        _, rv, tv = min(candidates, key=lambda x: x[0])
        rv, tv = cv2.solvePnPRefineLM(obj, img, camera.matrix, camera.distortion, rv, tv)
        rotation = cv2.Rodrigues(rv)[0]
        projected = cv2.projectPoints(obj, rv, tv, camera.matrix, camera.distortion)[0].reshape(-1, 2)
        error = float(np.sqrt(np.mean(np.sum((projected - img) ** 2, axis=1))))
        marker_errors = np.sqrt(np.mean(np.sum((projected - img).reshape(-1, 4, 2) ** 2, axis=2), axis=1))
        tilt = math.degrees(math.acos(float(np.clip(rotation[2, 2], -1, 1))))
        min_side = min(float(np.linalg.norm(np.roll(c, -1, axis=0) - c, axis=1).min()) for i, c in selected if i in used)
        if not math.isfinite(error) or error > 4.0 or float(marker_errors.max()) > 4.0:
            return Pose(None, 0, used, error, tilt, message="Marker geometry does not fit")
        depths = (rotation @ obj.T + tv).T[:, 2]
        if np.any(depths <= 0) or tilt > 75 or min_side < 12:
            return Pose(None, 0, used, error, tilt, message="Move closer, reduce tilt, or check placement")
        confidence = (0.55 + 0.15 * (len(used) - 1)) * math.exp(-error / 3) * min(1, min_side / 28)
        confidence *= min(1.0, max(0.3, (80 - tilt) / 25))
        board_center = cv2.projectPoints(np.zeros((1, 3)), rv, tv, camera.matrix, camera.distortion)[0].reshape(2)
        return Pose(rotation_angle(rotation), min(1.0, confidence), used, error, tilt,
                    corners=tuple(c for _, c in selected), centers=board_center, pitch_deg=pedal_pitch(rotation))

    def process(self, frame: np.ndarray) -> Pose:
        start = time.perf_counter()
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        h, w = gray.shape
        camera = (self.camera.scaled(w, h) if self.camera else CameraModel.approximate(w, h))
        corners, ids = self.detect_markers(gray)
        pose = self.estimate(corners, ids, camera)
        pose.latency_ms = (time.perf_counter() - start) * 1000
        return pose


class LensCalibration:
    """Optional 9x6 inner-corner checkerboard calibration. No external service."""
    pattern = (9, 6)

    def __init__(self):
        self.images: list[np.ndarray] = []
        self.size: tuple[int, int] | None = None
        self.descriptors: list[np.ndarray] = []

    def capture(self, frame: np.ndarray):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        size = gray.shape[::-1]
        if self.size and self.size != size:
            raise ValueError("Resolution changed; restart lens calibration.")
        found, corners = cv2.findChessboardCornersSB(gray, self.pattern, cv2.CALIB_CB_NORMALIZE_IMAGE)
        if not found:
            raise ValueError("9 x 6 inner corners not found. Show the full 10 x 7 checkerboard.")
        pts = corners.reshape(-1, 2)
        descriptor = np.concatenate([pts.mean(axis=0) / size, np.ptp(pts, axis=0) / size,
                                      [(pts[-1, 1] - pts[0, 1]) / max(np.linalg.norm(pts[-1] - pts[0]), 1)]])
        if any(np.linalg.norm(descriptor - d) < 0.07 for d in self.descriptors):
            raise ValueError("View too similar. Move, tilt, or change checkerboard distance.")
        self.size = size
        self.descriptors.append(descriptor)
        self.images.append(corners.astype(np.float32))
        return len(self.images)

    def solve(self) -> tuple[CameraModel, float]:
        if len(self.images) < 12:
            raise ValueError("Capture at least 12 varied checkerboard views.")
        obj = np.zeros((54, 3), np.float32)
        obj[:, :2] = np.mgrid[0:9, 0:6].T.reshape(-1, 2)
        rms, k, d, _, _ = cv2.calibrateCamera([obj] * len(self.images), self.images, self.size, None, None)
        if not math.isfinite(rms) or rms > 1.5 or not np.isfinite(k).all():
            raise ValueError(f"Calibration error {rms:.2f}px is too high. Start again with sharper, varied views.")
        return CameraModel(k, d, self.size, True), rms

