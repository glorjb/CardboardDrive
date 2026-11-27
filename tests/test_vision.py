import math

import cv2
import numpy as np
import pytest

from cardboarddrive.markers import board_points, dictionary, export_markers, marker_image
from cardboarddrive.runtime import render_board
from cardboarddrive.settings import BoardConfig
from cardboarddrive.vision import CameraModel, LensCalibration, WheelTracker, rotation_angle


@pytest.mark.parametrize("angle", [-179, -125, -40, 0, 40, 125, 179])
@pytest.mark.parametrize("tilt", [0, 0.45, 0.9])
@pytest.mark.parametrize("visible", [(0, 1, 2, 3), (0, 2), (3,)])
def test_known_pose_with_tilt_and_occlusion(angle, tilt, visible):
    config = BoardConfig()
    model = CameraModel.approximate(960, 600)
    rz = cv2.Rodrigues(np.array([0, 0, math.radians(angle)], np.float64))[0]
    swing = cv2.Rodrigues(np.array([tilt, -0.2, 0], np.float64))[0]
    rv = cv2.Rodrigues(swing @ rz)[0]
    tv = np.array([10.0, -15.0, 650.0])
    points = board_points(config)
    corners = [cv2.projectPoints(points[i], rv, tv, model.matrix, model.distortion)[0].reshape(1, 4, 2) for i in visible]
    pose = WheelTracker(config).estimate(corners, np.array(visible).reshape(-1, 1), model)
    assert pose.angle == pytest.approx(angle, abs=0.001)
    assert pose.confidence > 0.3
    assert pose.error_px < 0.001


@pytest.mark.parametrize("angle", [-160, -80, 0, 65, 150])
@pytest.mark.parametrize("occluded", [(), (1, 2, 3)])
def test_rendered_images_use_real_detector(angle, occluded):
    pose = WheelTracker().process(render_board(BoardConfig(), angle, occluded=occluded))
    assert pose.angle == pytest.approx(angle, abs=1.5)
    assert pose.confidence > 0.3
    assert len(pose.marker_ids) == (1 if occluded else 4)


def test_detector_lighting_blur_and_empty_frame():
    tracker = WheelTracker()
    frame = render_board(BoardConfig(), 33)
    frame = cv2.GaussianBlur(frame, (3, 3), 0.5)
    frame = (frame.astype(np.float32) * 0.6 + 12).astype(np.uint8)
    assert tracker.process(frame).angle == pytest.approx(33, abs=1.5)
    assert tracker.process(np.zeros((480, 640, 3), np.uint8)).angle is None


def test_duplicate_ids_are_rejected():
    config = BoardConfig()
    model = CameraModel.approximate(960, 600)
    corners = [np.array([[[10, 10], [80, 10], [80, 80], [10, 80]]], np.float32)] * 2
    pose = WheelTracker(config).estimate(corners, np.array([[0], [0]]), model)
    assert pose.angle is None
    assert "Duplicate" in pose.message


def test_printed_pngs_are_machine_readable(tmp_path):
    paths = export_markers(tmp_path, BoardConfig(paper_mm=57))
    detector = cv2.aruco.ArucoDetector(dictionary())
    for i, path in enumerate(paths[:4]):
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        _, ids, _ = detector.detectMarkers(image)
        assert ids.ravel().tolist() == [i]
        assert image[0].min() == 255
    assert paths[4].read_bytes().startswith(b"%PDF")
    assert paths[5].read_bytes().startswith(b"%PDF")


def test_camera_model_scaling_and_roundtrip(tmp_path):
    model = CameraModel.approximate(960, 600)
    model.calibrated = True
    path = tmp_path / "camera.json"
    model.save(path)
    loaded = CameraModel.load(path)
    scaled = loaded.scaled(480, 300)
    assert np.allclose(scaled.matrix[:2], model.matrix[:2] / 2)
    assert scaled.calibrated
    with pytest.raises(ValueError):
        loaded.scaled(640, 480)


def test_lens_requires_varied_views():
    with pytest.raises(ValueError, match="12"):
        LensCalibration().solve()


def projected_markers():
    tracker = WheelTracker(BoardConfig(marker_mm=32, radius_mm=71))
    model = CameraModel.approximate(640, 480)
    rv = np.array([0.1, -0.15, 0.2], np.float64)
    tv = np.array([0.0, 0.0, 550.0])
    corners = [cv2.projectPoints(tracker.points[i], rv, tv, model.matrix, model.distortion)[0].reshape(1, 4, 2).astype(np.float32) for i in range(4)]
    return tracker, model, corners, np.arange(4, dtype=np.int32).reshape(-1, 1)


def test_good_board_is_not_discarded_by_partial_corner_masks(monkeypatch):
    tracker, model, corners, ids = projected_markers()
    original = cv2.findHomography
    def partial_mask(*args, **kwargs):
        h, mask = original(*args, **kwargs)
        if mask is not None and args[2] == cv2.RANSAC:
            mask[3::4] = 0
        return h, mask
    monkeypatch.setattr(cv2, "findHomography", partial_mask)
    pose = tracker.estimate(corners, ids, model)
    assert len(pose.marker_ids) == len(pose.detected_ids) == 4
    assert pose.angle is not None and pose.confidence > 0.3


def test_corrupted_marker_is_excluded_while_clear_markers_remain():
    tracker, model, corners, ids = projected_markers()
    corners[3] = corners[3] + np.array([[[70, 30]]], np.float32)
    pose = tracker.estimate(corners, ids, model)
    assert pose.angle is not None
    assert pose.marker_ids == (0, 1, 2)
    assert pose.detected_ids == (0, 1, 2, 3)
    assert len(pose.corners) == 4


def test_readable_codes_remain_visible_when_pose_is_rejected(monkeypatch):
    tracker, model, corners, ids = projected_markers()
    monkeypatch.setattr(cv2, "solvePnPGeneric", lambda *a, **kw: (0, (), (), None))
    pose = tracker.estimate(corners, ids, model)
    assert pose.angle is None and pose.confidence == 0
    assert pose.detected_ids == (0, 1, 2, 3)
    assert len(pose.corners) == 4

