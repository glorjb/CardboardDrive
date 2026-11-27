from __future__ import annotations

import math

import cv2
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .steering import steering_curve

GREEN = QColor("#b6d77a")
MUTED = QColor("#78858b")
LINE = QColor("#30383d")


class CameraView(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 240)
        self.frame = None
        self.message = "CAMERA OFFLINE"
        self.mirror = True
        self.pose = None
        self.tracking = False
        self.hands = ()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0e1214"))
        if self.frame is None:
            p.setPen(MUTED)
            p.setFont(QFont("Consolas", 11))
            p.drawText(self.rect().adjusted(35, 20, -35, -20), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        frame = self.frame.copy()
        if self.mirror:
            frame = cv2.flip(frame, 1)  # Pose always uses unmirrored pixels.
        if self.pose:
            for index, corner in enumerate(self.pose.corners):
                import numpy as np
                marker_id = self.pose.detected_ids[index] if index < len(self.pose.detected_ids) else None
                color = (122, 215, 182) if self.tracking and marker_id in self.pose.marker_ids else (110, 190, 225)
                display_corner = corner.copy()
                if self.mirror:
                    display_corner[:, 0] = frame.shape[1] - 1 - display_corner[:, 0]
                cv2.polylines(frame, [np.round(display_corner).astype(np.int32)], True, color, 2, cv2.LINE_AA)
                if marker_id is not None:
                    x, y = np.round(display_corner.min(axis=0)).astype(int)
                    cv2.putText(frame, str(marker_id), (x, max(12, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1, cv2.LINE_AA)
            if self.pose.centers is not None:
                x, y = map(int, self.pose.centers)
                if self.mirror:
                    x = frame.shape[1] - 1 - x
                cv2.drawMarker(frame, (x, y), (122, 215, 182), cv2.MARKER_CROSS, 20, 1)
        for hand in self.hands:
            color = (122, 215, 182) if hand.opened else (130, 140, 150)
            points = [(int(frame.shape[1] - 1 - x if self.mirror else x), int(y)) for x, y in hand.points]
            for point in points:
                cv2.circle(frame, point, 2, color, -1)
            x, y = points[0]
            cv2.putText(frame, hand.side + (" OPEN" if hand.opened else " GRIP"), (x - 30, y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        image = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888)
        target = QRectF(self.rect())
        ratio = min(target.width() / w, target.height() / h)
        target = QRectF((self.width() - w * ratio) / 2, (self.height() - h * ratio) / 2, w * ratio, h * ratio)
        p.drawImage(target, image)


class WheelGauge(QWidget):
    def __init__(self):
        super().__init__()
        self.angle = 0.0
        self.output = 0.0
        self.setMinimumSize(230, 200)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, min(self.height() * 0.45, self.height() - 60)
        radius = min(self.width() * 0.34, self.height() * 0.34)
        p.translate(cx, cy)
        p.setPen(QPen(LINE, 1))
        for i in range(60):
            p.save()
            p.rotate(i * 6)
            p.drawLine(QPointF(0, -radius - 10), QPointF(0, -radius - (18 if i % 5 == 0 else 14)))
            p.restore()
        p.rotate(self.angle)
        p.setPen(QPen(QColor("#536067"), 11))
        p.drawEllipse(QPointF(0, 0), radius, radius)
        p.setPen(QPen(QColor("#87949b"), 6))
        p.drawLine(QPointF(-radius + 4, -8), QPointF(0, 12))
        p.drawLine(QPointF(radius - 4, -8), QPointF(0, 12))
        p.drawLine(QPointF(0, 12), QPointF(0, radius - 4))
        p.setPen(QPen(GREEN, 8))
        p.drawLine(QPointF(0, -radius - 3), QPointF(0, -radius + 10))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#20292e"))
        p.drawEllipse(QPointF(0, 0), 21, 21)
        p.resetTransform()
        p.setFont(QFont("Consolas", 24))
        p.setPen(QColor("#e0e6e9"))
        p.drawText(QRectF(0, self.height() - 52, self.width(), 36), Qt.AlignCenter, f"{self.angle:+07.1f}°")
        p.setFont(QFont("Consolas", 8))
        p.setPen(MUTED)
        p.drawText(QRectF(0, self.height() - 20, self.width(), 18), Qt.AlignCenter, "STEERING ANGLE / CW +")


class AxisMeter(QWidget):
    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.setMinimumHeight(58)

    def paintEvent(self, event):
        p = QPainter(self)
        w = self.width() - 4
        mid = self.width() / 2
        p.fillRect(QRectF(2, 7, w, 17), QColor("#0e1214"))
        p.fillRect(QRectF(min(mid, mid + self.value * w / 2), 7, abs(self.value) * w / 2, 17), GREEN)
        p.setPen(QPen(QColor("#bdc7cb"), 1))
        p.drawLine(QPointF(mid, 3), QPointF(mid, 28))
        p.setPen(MUTED)
        p.setFont(QFont("Consolas", 9))
        p.drawText(2, 47, "L -1.000")
        p.drawText(QRectF(0, 32, self.width(), 22), Qt.AlignCenter, f"{self.value:+.3f}")
        p.drawText(QRectF(0, 32, self.width() - 2, 22), Qt.AlignRight, "+1.000 R")


class ResponseGraph(QWidget):
    def __init__(self, tuning):
        super().__init__()
        self.tuning = tuning
        self.angle = 0.0
        self.setMinimumSize(330, 280)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#111719"))
        r = QRectF(44, 30, self.width() - 70, self.height() - 72)
        p.setFont(QFont("Consolas", 8))
        for i in range(5):
            p.setPen(QPen(LINE, 1))
            x, y = r.left() + i * r.width() / 4, r.top() + i * r.height() / 4
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(MUTED)
        p.drawText(6, 22, "OUTPUT")
        p.drawText(QRectF(0, self.height() - 28, self.width(), 20), Qt.AlignCenter, "LEFT  /  PHYSICAL ROTATION  /  RIGHT")
        path = QPainterPath()
        for i in range(301):
            a = (i / 300 * 2 - 1) * self.tuning.total_range / 2
            v = steering_curve(a, self.tuning)
            pt = QPointF(r.left() + i / 300 * r.width(), r.center().y() - v * r.height() / 2)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        p.setPen(QPen(GREEN, 2))
        p.drawPath(path)
        x = max(-1, min(1, self.angle / (self.tuning.total_range / 2)))
        y = steering_curve(self.angle, self.tuning)
        p.setBrush(GREEN)
        p.drawEllipse(QPointF(r.center().x() + x * r.width() / 2, r.center().y() - y * r.height() / 2), 5, 5)

