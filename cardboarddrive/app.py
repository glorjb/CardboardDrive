from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import platform
import sys
import time

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSpinBox,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from . import __version__
from .controllers import ControllerError, OutputPump, SimulatedController, VJoyController, vjoy_paths
from .markers import export_markers
from .runtime import Runtime
from .settings import BoardConfig, Profile, Tuning, data_dir, profile_path
from .vision import LensCalibration
from .widgets import AxisMeter, CameraView, ResponseGraph, WheelGauge

STYLE = """
QWidget { background: #191f23; color: #dbe2e5; font-family: 'Segoe UI'; font-size: 10pt; }
QMainWindow { background: #191f23; }
QFrame#sidebar { background: #111719; border-right: 1px solid #30383d; }
QLabel#brand { font-size: 13pt; font-weight: 700; letter-spacing: 2px; color: #e9eeef; }
QLabel#eyebrow { font-family: Consolas; font-size: 8pt; color: #95a2a8; letter-spacing: 1px; }
QLabel#title { font-size: 23pt; font-weight: 600; }
QLabel#subtitle { color: #92a0a7; font-size: 10pt; }
QLabel#section { font-family: Consolas; color: #a6b4bc; font-size: 9pt; letter-spacing: 1px; }
QLabel#metric { font-family: Consolas; font-size: 23pt; color: #e4ecee; }
QLabel#status { color: #b6d77a; font-family: Consolas; font-size: 9pt; }
QLabel#warning { background: #2b2920; color: #dec58c; padding: 10px; border-left: 2px solid #bfa46c; }
QListWidget#nav { background: #111719; border: none; outline: none; }
QListWidget#nav::item { padding: 13px 12px; color: #97a5ac; border-left: 2px solid transparent; }
QListWidget#nav::item:selected { color: #dce8ce; background: #222c28; border-left: 2px solid #b6d77a; }
QPushButton { background: #283238; border: 1px solid #424e55; border-radius: 3px; padding: 8px 13px; }
QPushButton:hover { background: #344148; border-color: #78888f; }
QPushButton:pressed { background: #171d20; }
QPushButton:disabled { color: #5c676d; background: #20272b; border-color: #30383d; }
QPushButton#primary { background: #b6d77a; color: #182017; border-color: #b6d77a; font-weight: 600; }
QPushButton#primary:hover { background: #c9e699; }
QPushButton#stop { color: #e4b097; border-color: #775a4e; }
QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit { background: #111719; border: 1px solid #46535b; border-radius: 2px; padding: 6px; min-height: 20px; }
QComboBox::drop-down { width: 22px; border-left: 1px solid #46535b; }
QComboBox QAbstractItemView { background: #20282d; selection-background-color: #3e5042; }
QSlider::groove:horizontal { height: 3px; background: #455158; }
QSlider::handle:horizontal { width: 12px; margin: -6px 0; background: #b6d77a; border-radius: 1px; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #68767c; background: #111719; }
QCheckBox::indicator:checked { background: #b6d77a; border: 2px solid #687e4b; }
QPlainTextEdit { background: #101618; color: #aab9bf; border: 1px solid #343f45; font-family: Consolas; font-size: 9pt; }
QScrollArea { border: none; }
QScrollBar:vertical { width: 10px; background: #151b1e; }
QScrollBar::handle:vertical { background: #46535b; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #303d43; color: #eef2f3; border: 1px solid #78858b; padding: 5px; }
"""


def label(text, kind=None, wrap=False):
    widget = QLabel(text)
    if kind:
        widget.setObjectName(kind)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, primary=False):
    widget = QPushButton(text)
    widget.clicked.connect(callback)
    if primary:
        widget.setObjectName("primary")
    return widget


def panel(title):
    widget = QFrame()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(12)
    layout.addWidget(label(title, "section"))
    return widget, layout


class MainWindow(QMainWindow):
    def __init__(self, demo=False):
        super().__init__()
        self.setWindowTitle("CardboardDrive | Optical steering")
        self.resize(1280, 850)
        self.setMinimumSize(1000, 710)
        self.profile = Profile()
        session_path = data_dir() / "last-session.json"
        if session_path.exists():
            try:
                self.profile = Profile.load(session_path)
            except Exception:
                logging.exception("Saved settings could not be loaded")
        self.pump = OutputPump(timeout=self.profile.tuning.loss_timeout_ms / 1000)
        self.runtime = Runtime(self.profile, self.pump)
        self.lens = LensCalibration()
        self.wizard_step = 0
        self.stability = []
        self.stability_start = None
        self._last_stamp = -1
        self._building = True
        self._build()
        self._building = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(33)
        QShortcut(QKeySequence("Space"), self, activated=self.center)
        QShortcut(QKeySequence("Escape"), self, activated=self.disarm)
        if demo:
            QTimer.singleShot(150, lambda: self.start_source("demo"))

    def _build(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(204)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 28, 14, 18)
        side.addWidget(label("CARDBOARD\nDRIVE", "brand"))
        side.addWidget(label("OPTICAL STEERING SYSTEM", "eyebrow"))
        side.addSpacing(30)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.addItems(["01   Dashboard", "02   Calibration", "03   Tuning", "04   Marker Studio", "05   Game Profiles", "06   Diagnostics"])
        side.addWidget(self.nav, 1)
        side.addWidget(label("LOCAL VISION / ANALOG AXIS", "eyebrow"))
        side.addWidget(label(f"ENGINE {__version__}   /   WIN64", "eyebrow"))
        outer.addWidget(sidebar)
        body = QVBoxLayout()
        body.setContentsMargins(26, 22, 26, 16)
        body.setSpacing(14)
        top = QHBoxLayout()
        self.page_title = label("Dashboard", "title")
        top.addWidget(self.page_title)
        top.addStretch()
        self.connection = label("●  SIMULATED", "status")
        top.addWidget(self.connection)
        self.arm_button = button("Enable output", self.toggle_arm, True)
        top.addWidget(self.arm_button)
        stop = button("STOP  /  Esc", self.disarm)
        stop.setObjectName("stop")
        top.addWidget(stop)
        body.addLayout(top)
        self.banner = label("Print four markers, open a camera, then calibrate center.", "warning", True)
        body.addWidget(self.banner)
        self.pages = QStackedWidget()
        body.addWidget(self.pages, 1)
        self.pages.addWidget(self.dashboard_page())
        self.pages.addWidget(self.calibration_page())
        self.pages.addWidget(self.tuning_page())
        self.pages.addWidget(self.marker_page())
        self.pages.addWidget(self.profiles_page())
        self.pages.addWidget(self.diagnostics_page())
        footer = QHBoxLayout()
        self.footer_status = label("DISARMED  /  NO SOURCE", "eyebrow")
        footer.addWidget(self.footer_status)
        footer.addStretch()
        footer.addWidget(label("SPACE  Center     ESC  Disarm", "eyebrow"))
        body.addLayout(footer)
        outer.addLayout(body, 1)
        self.nav.currentRowChanged.connect(self.navigate)
        self.nav.setCurrentRow(0)

    def dashboard_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        source_row = QHBoxLayout()
        self.camera_combo = QComboBox()
        self.camera_combo.addItem("Automatic webcam", "auto")
        for i in range(8):
            self.camera_combo.addItem(f"Camera index {i}", i)
        source_row.addWidget(self.camera_combo, 1)
        source_row.addWidget(button("Open camera", lambda: self.start_source(self.camera_combo.currentData())))
        source_row.addWidget(button("Optical demo", lambda: self.start_source("demo")))
        source_row.addWidget(button("Stop camera", self.stop_source))
        self.mirror_check = QCheckBox("Mirror preview")
        self.mirror_check.setChecked(self.profile.mirror)
        self.mirror_check.toggled.connect(self.set_mirror)
        source_row.addWidget(self.mirror_check)
        layout.addLayout(source_row)
        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 14, 0)
        feed_header = QHBoxLayout()
        feed_header.addWidget(label("CAMERA / LIVE DETECTION", "section"))
        feed_header.addStretch()
        self.source_label = label("OFFLINE", "eyebrow")
        feed_header.addWidget(self.source_label)
        ll.addLayout(feed_header)
        self.camera_view = CameraView()
        self.camera_view.mirror = self.profile.mirror
        ll.addWidget(self.camera_view, 1)
        self.demo_controls = QWidget()
        dl = QVBoxLayout(self.demo_controls)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(label("OPTICAL DEMO / drag slowly; angles pass through real detection", "eyebrow"))
        self.demo_slider = QSlider(Qt.Horizontal)
        self.demo_slider.setRange(-900, 900)
        self.demo_slider.valueChanged.connect(lambda value: setattr(self.runtime, "demo_angle", value))
        dl.addWidget(self.demo_slider)
        row = QHBoxLayout()
        sweep = QCheckBox("Automatic sweep")
        sweep.toggled.connect(lambda value: setattr(self.runtime, "demo_sweep", value))
        row.addWidget(sweep)
        occlusion = QCheckBox("Hide 3 markers")
        occlusion.toggled.connect(lambda value: setattr(self.runtime, "demo_occluded", (1, 2, 3) if value else ()))
        row.addWidget(occlusion)
        dl.addLayout(row)
        self.demo_controls.hide()
        ll.addWidget(self.demo_controls)
        split.addWidget(left)
        right, rl = panel("STEERING / INSTRUMENTS")
        rl.setSpacing(6)
        self.wheel = WheelGauge()
        self.wheel.setMinimumHeight(170)
        rl.addWidget(self.wheel, 1)
        rl.addWidget(label("CALCULATED AXIS", "section"))
        self.axis = AxisMeter()
        rl.addWidget(self.axis)
        self.sent_label = label("SENT +0.000  /  OUTPUT DISARMED", "eyebrow")
        rl.addWidget(self.sent_label)
        self.pedal_label = label("GAS 0% / BRAKE 0%", "status")
        rl.addWidget(self.pedal_label)
        self.pedal_status = label("Pedals off - enable in Tuning", "subtitle", True)
        rl.addWidget(self.pedal_status)
        rl.addWidget(button("Set current position as center", self.center, True))
        center_row = QHBoxLayout()
        center_row.addWidget(button("Clear center", self.clear_center))
        self.resume_button = button("Confirm last turn", self.resume_turn)
        self.resume_button.setToolTip("Keeps your center. Use only when you know no complete turn occurred while markers were hidden; otherwise return to neutral and set center.")
        center_row.addWidget(self.resume_button)
        rl.addLayout(center_row)
        self.tracking_label = label("CENTER REQUIRED", "status")
        rl.addWidget(self.tracking_label)
        split.addWidget(right)
        split.setSizes([660, 300])
        layout.addWidget(split, 1)
        metrics = QGridLayout()
        self.metric_values = {}
        for i, name in enumerate(["CONFIDENCE", "MARKERS", "CAMERA FPS", "PROCESSING", "POSE ERROR"]):
            cell, cl = panel(name)
            value = label("—", "metric")
            self.metric_values[name] = value
            cl.addWidget(value)
            metrics.addWidget(cell, 0, i)
        layout.addLayout(metrics)
        return page

    def calibration_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("SETUP / MEASURE / VERIFY", "section"))
        layout.addWidget(label("Keep the camera-facing side flat and all four marker arrows upright at neutral.", "subtitle", True))
        self.wizard_title = label("01  Verify marker placement", "title")
        layout.addWidget(self.wizard_title)
        self.wizard_text = label("Open the camera on Dashboard. Show all four markers at once. Use the printed placement guide and a ruler before continuing.", "subtitle", True)
        layout.addWidget(self.wizard_text)
        self.cal_feedback = label("Waiting for all four unique markers.", "status", True)
        layout.addWidget(self.cal_feedback)
        self.cal_axis = AxisMeter()
        layout.addWidget(self.cal_axis)
        row = QHBoxLayout()
        row.addWidget(button("Restart wizard", self.restart_wizard))
        self.wizard_next = button("Verify placement and continue", self.advance_wizard, True)
        row.addWidget(self.wizard_next)
        layout.addLayout(row)
        layout.addWidget(label("OPTICAL GEOMETRY", "section"))
        layout.addWidget(label("Pose correction starts with estimated lens parameters. For stronger tilt accuracy, calibrate this camera with 12 or more varied views of a 10 × 7 square checkerboard (9 × 6 inner corners). Calibration is saved for the selected camera and backend.", "subtitle", True))
        lens_row = QHBoxLayout()
        lens_row.addWidget(button("Export checkerboard PNG", self.export_checkerboard))
        lens_row.addWidget(button("Capture lens sample", self.capture_lens))
        lens_row.addWidget(button("Solve and save lens model", self.solve_lens))
        lens_row.addWidget(button("Reset samples", self.reset_lens))
        layout.addLayout(lens_row)
        self.lens_label = label("0 samples / estimated intrinsics", "eyebrow")
        layout.addWidget(self.lens_label)
        layout.addStretch()
        return page

    def tuning_page(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        controls, layout = panel("STEERING TRANSFER")
        form = QFormLayout()
        form.setVerticalSpacing(14)
        self.range_combo = QComboBox()
        self.range_combo.addItems(["90", "180", "270", "360", "540", "720", "900", "Custom"])
        saved_range = str(int(self.profile.tuning.total_range))
        self.range_combo.setCurrentText(saved_range if self.range_combo.findText(saved_range) >= 0 else "Custom")
        self.range_combo.currentTextChanged.connect(self.range_changed)
        form.addRow("Total rotation (degrees)", self.range_combo)
        self.tuning_widgets = {}
        self.add_tuning(form, "total_range", "Custom rotation", 30, 2160, 10, 0)
        self.add_tuning(form, "deadzone", "Deadzone (0–0.30)", 0, 0.3, 0.005, 3)
        self.add_tuning(form, "sensitivity", "Sensitivity", 0.1, 3, 0.05, 2)
        self.add_tuning(form, "exponent", "Curve exponent / 1 = linear", 0.2, 3, 0.1, 2)
        self.add_tuning(form, "smoothing_ms", "Smoothing time (ms)", 0, 500, 5, 0)
        self.adaptive_check = QCheckBox("Adaptive anti-jitter smoothing")
        self.adaptive_check.setChecked(self.profile.tuning.adaptive_smoothing)
        self.adaptive_check.setToolTip("Smooths both angle and output strongly at rest, with faster response during deliberate turns. Zero milliseconds disables filtering.")
        self.adaptive_check.toggled.connect(self.tuning_changed)
        form.addRow(self.adaptive_check)
        self.auto_resume_check = QCheckBox("Auto-confirm nearest turn after tracking loss")
        self.auto_resume_check.setChecked(self.profile.tuning.auto_resume)
        self.auto_resume_check.setToolTip("Keeps center and assumes less than half a turn of hidden movement. Full unseen turns cannot be recovered; recenter if the turn count is wrong.")
        self.auto_resume_check.toggled.connect(self.tuning_changed)
        form.addRow(self.auto_resume_check)
        self.palm_check = QCheckBox("Enable camera gas / brake")
        self.palm_check.setChecked(self.profile.tuning.palm_pedals)
        self.palm_check.toggled.connect(self.tuning_changed)
        form.addRow(self.palm_check)
        self.pedal_mode_combo = QComboBox()
        self.pedal_mode_combo.addItem("Wheel tilt (continuous)", "tilt")
        self.pedal_mode_combo.addItem("Open palms (both pedals possible)", "palms")
        self.pedal_mode_combo.setCurrentIndex(0 if self.profile.tuning.pedal_mode == "tilt" else 1)
        self.pedal_mode_combo.currentIndexChanged.connect(self.tuning_changed)
        form.addRow("Pedal control", self.pedal_mode_combo)
        self.swap_pedals_check = QCheckBox("Reverse tilt direction / swap palm sides")
        self.swap_pedals_check.setChecked(self.profile.tuning.swap_pedals)
        self.swap_pedals_check.toggled.connect(self.tuning_changed)
        form.addRow(self.swap_pedals_check)
        self.add_tuning(form, "gas_limit", "Gas maximum (0.1–1)", 0.1, 1, 0.05, 2)
        self.add_tuning(form, "brake_limit", "Brake maximum (0.1–1)", 0.1, 1, 0.05, 2)
        self.add_tuning(form, "tilt_deadzone", "Tilt neutral zone (+/- degrees)", 2, 15, 1, 0)
        self.add_tuning(form, "tilt_full", "Tilt for full pedal (degrees)", 10, 45, 1, 0)
        form.addRow(label("Tilt: set center at a comfortable upright hold. Tip the top away from you for gas, toward you for brake; more tilt = more pedal. Keep at least two markers visible. Palms: right-side open = gas, left-side = brake, both = both, grip/hidden = release. With mirror preview on, gas is on screen-right. Keep hands on their own sides.", "subtitle", True))
        self.add_tuning(form, "max_output", "Maximum axis output", 0.1, 1, 0.05, 2)
        self.add_tuning(form, "loss_timeout_ms", "Loss timeout (ms)", 50, 2000, 50, 0)
        self.add_tuning(form, "max_speed_dps", "Maximum turn speed (deg/s)", 180, 3000, 50, 0)
        self.invert_check = QCheckBox("Invert steering axis")
        self.invert_check.setChecked(self.profile.tuning.invert)
        self.invert_check.toggled.connect(self.tuning_changed)
        form.addRow(self.invert_check)
        self.loss_combo = QComboBox()
        self.loss_combo.addItems(["Neutral immediately", "Hold briefly, then neutral"])
        self.loss_combo.setCurrentIndex(1 if self.profile.tuning.loss_mode == "hold" else 0)
        self.loss_combo.currentIndexChanged.connect(self.tuning_changed)
        form.addRow("Tracking loss", self.loss_combo)
        layout.addLayout(form)
        layout.addWidget(label("Center stays saved through tracking loss. Auto-confirm assumes the nearest turn; disable it for manual confirmation. Adaptive smoothing: start at 80 ms; increase toward 120 ms for a steadier wheel.", "subtitle", True))
        layout.addWidget(button("Clear measured left/right locks", self.clear_locks))
        self.locks_label = label("Locks: using half of total range", "eyebrow")
        layout.addWidget(self.locks_label)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(controls)
        row.addWidget(scroll, 1)
        graph_panel, gl = panel("LIVE RESPONSE / INPUT → OUTPUT")
        self.graph = ResponseGraph(self.profile.tuning)
        gl.addWidget(self.graph, 1)
        gl.addWidget(label("Exponent above 1 softens the center. Below 1 makes the center more sensitive. Measured left/right locks override the range on each side.", "subtitle", True))
        gl.addWidget(button("Save tuning as a profile", lambda: self.nav.setCurrentRow(4), True))
        row.addWidget(graph_panel, 1)
        return page

    def add_tuning(self, form, key, title, low, high, step, decimals):
        spin = QDoubleSpinBox()
        spin.setRange(low, high)
        spin.setSingleStep(step)
        spin.setDecimals(decimals)
        spin.setValue(getattr(self.profile.tuning, key))
        self.tuning_widgets[key] = spin
        spin.valueChanged.connect(self.tuning_changed)
        form.addRow(title, spin)

    def marker_page(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        controls, layout = panel("THERMAL PRINT / DICT_4X4_50")
        form = QFormLayout()
        self.board_widgets = {}
        for key, title, lo, hi in [("paper_mm", "Paper width (57 / 58 mm)", 40, 120), ("marker_mm", "Black square size (mm)", 15, 100),
                                    ("diameter_mm", "Cardboard diameter (mm)", 100, 1000), ("radius_mm", "Marker center radius (mm)", 20, 450),
                                    ("dpi", "Printer resolution (dpi)", 150, 600)]:
            spin = QDoubleSpinBox()
            spin.setDecimals(1 if key != "dpi" else 0)
            spin.setRange(lo, hi)
            spin.setValue(getattr(self.profile.board, key))
            form.addRow(title, spin)
            self.board_widgets[key] = spin
        layout.addLayout(form)
        layout.addWidget(button("Apply measured layout", self.apply_layout))
        layout.addWidget(button("Export four markers + PDF guide", self.export_prints, True))
        self.export_label = label("203 dpi / 4 mm white quiet zones / four unique IDs", "subtitle", True)
        layout.addWidget(self.export_label)
        layout.addStretch()
        row.addWidget(controls, 1)
        guide, gl = panel("ATTACHMENT / CAMERA-FACING SIDE")
        diagram = label("                 ↑ UP\n\n               [0 TOP]\n\n [3 LEFT]        +        [1 RIGHT]\n\n             [2 BOTTOM]", "status")
        diagram.setFont(QFont("Consolas", 13))
        gl.addWidget(diagram)
        gl.addWidget(label("1. Measure the usable cardboard width. An uneven outline is fine; tracking uses the markers.\n\n2. Keep the codes inward so your fingers can grip the rim. The default is 55 mm from center for your roughly 250 mm wheel.\n\n3. Keep all four printed UP arrows pointing toward the top of the wheel at neutral.\n\n4. Keep the full white border. Flatten the paper underneath and avoid reflective tape over the code.\n\n5. Print at actual size and measure the black square, especially when using a phone printer app.\n\n6. Keep at least one full marker visible; two or more is better. Open the camera and run Calibration.", "subtitle", True))
        gl.addStretch()
        row.addWidget(guide, 1)
        return page

    def profiles_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("GAME SETTINGS / LOCAL PROFILES", "section"))
        layout.addWidget(label("Profiles store tuning, measured steering locks, board geometry, and preview preference. Center is always recalibrated for a new session.", "subtitle", True))
        form = QFormLayout()
        self.profile_name = QLineEdit(self.profile.name)
        form.addRow("Profile name", self.profile_name)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(button("Save profile", self.save_profile, True))
        row.addWidget(button("Load selected", self.load_selected_profile))
        row.addWidget(button("Import JSON", self.import_profile))
        row.addWidget(button("BeamNG preset / 540°", self.beamng_preset))
        layout.addLayout(row)
        self.profile_list = QListWidget()
        self.profile_list.setMaximumHeight(150)
        layout.addWidget(self.profile_list)
        self.update_profile_list()
        layout.addWidget(label("BEAMNG.DRIVE / MANUAL AXIS BINDING", "section"))
        layout.addWidget(label("Install signed vJoy, enable device 1 / X, Y, Z axes, then select vJoy in Diagnostics. Calibrate center on Dashboard and enable output. In BeamNG: Options → Controls → Bindings → Vehicle → Steering, add a binding and turn the wheel slowly. Select the vJoy X axis. Start with a Direct filter, linearity 1, and minimal extra deadzone. Match the rotation range to this app. Disable force feedback for this device.\n\nEnable camera gas/brake in Tuning and choose wheel tilt or open palms. Set center at a comfortable upright hold. In tilt mode, top away from you applies gas; toward you applies brake. Configure vJoy Y and Z axes, then bind Throttle to Y and Brake to Z separately. Palm mode allows both pedals together. Per-game use has not been validated on this machine.", "subtitle", True))
        layout.addWidget(button("Open BeamNG controller documentation", lambda: QDesktopServices.openUrl(QUrl("https://docs.beamng.com/support/hardware/steering_wheel_setup/"))))
        layout.addStretch()
        return page

    def diagnostics_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("OUTPUT BACKEND / DEVICE HEALTH", "section"))
        row = QHBoxLayout()
        self.backend_combo = QComboBox()
        self.backend_combo.addItems(["Simulated (no driver)", "vJoy / DirectInput"])
        row.addWidget(self.backend_combo, 1)
        self.device_id = QSpinBox()
        self.device_id.setRange(1, 16)
        self.device_id.setPrefix("Device ")
        row.addWidget(self.device_id)
        row.addWidget(button("Connect backend", self.connect_backend, True))
        layout.addLayout(row)
        layout.addWidget(label("vJoy sends analog X steering, Y gas, and Z brake. The simulation backend sends no game input. Xbox/XInput output is deferred because ViGEmBus is retired. Drivers are never installed by this application.", "subtitle", True))
        row = QHBoxLayout()
        row.addWidget(button("Refresh diagnostics", self.show_diagnostics))
        row.addWidget(button("Export local report", self.export_report))
        row.addWidget(button("Open local logs", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir())))))
        row.addWidget(button("Windows game controllers", self.open_joy))
        layout.addLayout(row)
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        layout.addWidget(self.diagnostics, 1)
        layout.addWidget(label("Test the live X axis in Windows Game Controllers after centering and enabling output. Escape disarms while this app has focus. Camera opening and processing run off the UI thread; a separate watchdog neutralizes stale output.", "subtitle", True))
        return page

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        self.page_title.setText(["Dashboard", "Calibration", "Tuning", "Marker Studio", "Game Profiles", "Diagnostics"][index])
        if index == 5:
            self.show_diagnostics()

    def notify(self, title, text):
        QMessageBox.information(self, title, str(text))

    def start_source(self, source):
        try:
            self.runtime.start(source)
            self.demo_controls.setVisible(source == "demo")
            self.lens = LensCalibration()
        except Exception as exc:
            self.notify("Camera", exc)

    def stop_source(self):
        try:
            self.runtime.stop()
        except Exception as exc:
            self.notify("Camera", exc)

    def set_mirror(self, value):
        self.profile.mirror = value
        self.camera_view.mirror = value
        self.camera_view.update()
        self.save_session()

    def center(self):
        try:
            self.runtime.center()
        except Exception as exc:
            self.notify("Center calibration", exc)

    def resume_turn(self):
        try:
            self.runtime.resume_turn()
        except Exception as exc:
            self.notify("Resume turn tracking", exc)

    def clear_center(self):
        self.runtime.clear_center()

    def save_session(self):
        if getattr(self, "_building", True):
            return
        try:
            self.profile.save(data_dir() / "last-session.json")
        except Exception:
            logging.exception("Settings could not be saved")

    def disarm(self):
        try:
            self.pump.set_armed(False)
        except Exception as exc:
            self.notify("Controller", exc)

    def toggle_arm(self):
        if self.pump.armed:
            self.disarm()
            return
        snap = self.runtime.snapshot()
        if snap.steering.needs_recovery:
            self.notify("Output", "Center is saved but the turn count is uncertain. Confirm last turn only if no unseen complete turn occurred, or return to neutral and set center.")
            return
        if snap.steering.needs_center or not snap.steering.tracking or time.monotonic() - snap.stamp > 0.15:
            self.notify("Output", "A fresh tracked pose and center calibration are required.")
            return
        if isinstance(self.pump.controller, VJoyController) and self.runtime.source == "demo":
            self.notify("Output", "Use a real webcam source before enabling vJoy output. The optical demo is limited to simulated output.")
            return
        if self.pump.error:
            self.notify("Output", "Reconnect the backend in Diagnostics first. " + self.pump.error)
            return
        if self.profile.tuning.palm_pedals and not self.pump.controller.pedals_available:
            self.notify("Camera pedals", "Enable Y and Z axes for this device in Configure vJoy, then reconnect in Diagnostics. Steering = X, gas = Y, brake = Z.")
            return
        self.pump.set_armed(True)

    def range_changed(self, text):
        if text != "Custom" and "total_range" in self.tuning_widgets:
            self.tuning_widgets["total_range"].setValue(float(text))

    def tuning_changed(self, *_):
        if not hasattr(self, "invert_check") or not hasattr(self, "loss_combo") or not hasattr(self, "adaptive_check"):
            return
        with self.runtime.lock:
            pedal_changed = (self.profile.tuning.palm_pedals != self.palm_check.isChecked() or self.profile.tuning.swap_pedals != self.swap_pedals_check.isChecked() or self.profile.tuning.pedal_mode != self.pedal_mode_combo.currentData())
            if pedal_changed:
                self.pump.set_armed(False)
                self.runtime.tilt_pedals.release()
            self.tuning_widgets["tilt_full"].setMinimum(max(10, self.tuning_widgets["tilt_deadzone"].value() + 1))
            for key, widget in self.tuning_widgets.items():
                setattr(self.profile.tuning, key, widget.value())
            self.profile.tuning.invert = self.invert_check.isChecked()
            self.profile.tuning.adaptive_smoothing = self.adaptive_check.isChecked()
            self.profile.tuning.auto_resume = self.auto_resume_check.isChecked()
            self.profile.tuning.palm_pedals = self.palm_check.isChecked()
            self.profile.tuning.pedal_mode = self.pedal_mode_combo.currentData()
            self.profile.tuning.swap_pedals = self.swap_pedals_check.isChecked()
            self.profile.tuning.loss_mode = "hold" if self.loss_combo.currentIndex() else "neutral"
            self.pump.timeout = self.profile.tuning.loss_timeout_ms / 1000
        if hasattr(self, "graph"):
            self.graph.update()
        if self.range_combo.currentText() != str(int(self.profile.tuning.total_range)):
            self.range_combo.blockSignals(True)
            self.range_combo.setCurrentText("Custom")
            self.range_combo.blockSignals(False)
        self.save_session()

    def clear_locks(self):
        with self.runtime.lock:
            self.profile.tuning.left_lock = self.profile.tuning.right_lock = None
        self.graph.update()
        self.save_session()

    def apply_layout(self):
        try:
            config = BoardConfig(**{key: (int(w.value()) if key == "dpi" else w.value()) for key, w in self.board_widgets.items()})
            config.validate()
            self.profile.board = config
            self.runtime.apply_profile(self.profile)
            self.graph.tuning = self.profile.tuning
            self.export_label.setText("Layout applied. Reprint or verify placement, then recalibrate center.")
            self.save_session()
            return True
        except Exception as exc:
            self.notify("Marker layout", exc)
            return False

    def export_prints(self):
        if not self.apply_layout():
            return
        folder = QFileDialog.getExistingDirectory(self, "Export markers and placement guide")
        if folder:
            try:
                paths = export_markers(Path(folder), self.profile.board)
                self.export_label.setText(f"Exported {len(paths)} files and layout.json to {folder}. Print at actual size.")
            except Exception as exc:
                self.notify("Marker export", exc)

    def restart_wizard(self):
        self.wizard_step = 0
        self.disarm()
        self.clear_locks()
        self.stability_start = None
        self.update_wizard()

    def update_wizard(self):
        titles = ["01  Verify marker placement", "02  Set neutral center", "03  Measure left steering lock", "04  Measure right steering lock", "05  Verify steering direction", "06  Test tracking stability", "Calibration complete"]
        texts = ["Show all four markers at once. Check their positions against the printed guide with a ruler.",
                 "Hold the cardboard at its neutral driving position. Press Set center below.",
                 "Turn slowly counterclockwise to your comfortable maximum left position. Keep the markers visible throughout the turn.",
                 "Turn slowly through center to your comfortable maximum right position. Keep the markers visible.",
                 "Return near center, then turn RIGHT at least 10°. The physical angle and axis must both increase. Use inversion in Tuning if needed.",
                 "Return near center and hold still. Start the 3-second test. Keep markers clearly visible.",
                 "Settings are ready. Return to Dashboard to center again if needed and enable output. Save a profile to preserve measured locks."]
        buttons = ["Verify placement and continue", "Set center and continue", "Record left lock", "Record right lock", "Confirm right turn", "Start stability test", "Return to Dashboard"]
        self.wizard_title.setText(titles[self.wizard_step])
        self.wizard_text.setText(texts[self.wizard_step])
        self.wizard_next.setText(buttons[self.wizard_step])
        self.cal_feedback.setText("")

    def advance_wizard(self):
        snap = self.runtime.snapshot()
        try:
            if self.wizard_step == 6:
                self.nav.setCurrentRow(0)
                return
            if not snap.steering.tracking or time.monotonic() - snap.stamp > 0.15:
                raise ValueError("A fresh tracked pose is required.")
            if self.wizard_step == 0:
                if len(snap.pose.marker_ids) != 4 or snap.pose.error_px > 2:
                    raise ValueError("Show all four markers with reprojection error below 2 px. Check positions and orientation.")
            elif self.wizard_step == 1:
                self.runtime.center()
            elif self.wizard_step == 2:
                if snap.steering.needs_center or snap.steering.needs_recovery or snap.steering.raw_angle > -10:
                    raise ValueError("Calibrate center, then turn LEFT at least 10 degrees.")
                self.profile.tuning.left_lock = min(1080, abs(snap.steering.raw_angle))
            elif self.wizard_step == 3:
                if snap.steering.needs_center or snap.steering.needs_recovery or snap.steering.raw_angle < 10:
                    raise ValueError("Turn RIGHT at least 10 degrees. Recenter if tracking was interrupted.")
                self.profile.tuning.right_lock = min(1080, snap.steering.raw_angle)
            elif self.wizard_step == 4:
                if snap.steering.needs_center or snap.steering.angle < 10 or snap.steering.output <= 0:
                    raise ValueError("Turn right with positive physical angle and positive output. Check inversion in Tuning.")
            elif self.wizard_step == 5:
                self.stability = []
                self.stability_start = time.monotonic()
                self.wizard_next.setEnabled(False)
                return
            self.wizard_step += 1
            self.save_session()
            self.update_wizard()
        except Exception as exc:
            self.cal_feedback.setText(str(exc))

    def capture_lens(self):
        snap = self.runtime.snapshot()
        try:
            if self.runtime.source in (None, "demo") or snap.frame is None or time.monotonic() - snap.stamp > 0.2:
                raise ValueError("Open a real camera first.")
            count = self.lens.capture(snap.frame)
            self.lens_label.setText(f"{count} varied views captured. Minimum 12.")
        except Exception as exc:
            self.notify("Lens calibration", exc)

    def solve_lens(self):
        try:
            if self.runtime.source in (None, "demo"):
                raise ValueError("Open a real camera first.")
            model, rms = self.lens.solve()
            self.runtime.set_camera_model(model)
            self.lens_label.setText(f"Saved lens model. RMS {rms:.3f}px. Recalibrate steering center.")
        except Exception as exc:
            self.notify("Lens calibration", exc)

    def reset_lens(self):
        self.lens = LensCalibration()
        self.lens_label.setText("0 samples / current lens model unchanged")

    def export_checkerboard(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export 10 x 7 checkerboard", "lens-checkerboard.png", "PNG (*.png)")
        if path:
            from PIL import Image
            board = np.full((900, 1200), 255, np.uint8)
            for y in range(7):
                for x in range(10):
                    if (x + y) % 2 == 0:
                        board[100 + y * 100:200 + y * 100, 100 + x * 100:200 + x * 100] = 0
            Image.fromarray(board).save(path, dpi=(127, 127))
            self.notify("Checkerboard", "Exported. Print flat without stretching; 10 × 7 squares, 9 × 6 inner corners. Use A4 at 100% or a flat screen visible to the camera.")

    def update_profile_list(self):
        self.profile_list.clear()
        for path in sorted((data_dir() / "profiles").glob("*.json")):
            self.profile_list.addItem(path.stem)

    def save_profile(self):
        try:
            self.profile.name = self.profile_name.text().strip()
            self.profile.save(profile_path(self.profile.name))
            self.update_profile_list()
        except Exception as exc:
            self.notify("Profile", exc)

    def load_profile(self, path):
        try:
            self.profile = Profile.load(path)
            self.runtime.apply_profile(self.profile)
            self.sync_settings()
            self.save_session()
        except Exception as exc:
            self.notify("Profile", exc)

    def load_selected_profile(self):
        item = self.profile_list.currentItem()
        if item:
            self.load_profile(profile_path(item.text()))

    def import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load profile", "", "JSON (*.json)")
        if path:
            self.load_profile(Path(path))

    def beamng_preset(self):
        self.profile = Profile(board=self.profile.board, mirror=self.profile.mirror)
        self.runtime.apply_profile(self.profile)
        self.sync_settings()
        self.save_session()

    def sync_settings(self):
        self.profile_name.setText(self.profile.name)
        self.tuning_widgets["tilt_full"].blockSignals(True)
        self.tuning_widgets["tilt_full"].setMinimum(max(10, self.profile.tuning.tilt_deadzone + 1))
        self.tuning_widgets["tilt_full"].blockSignals(False)
        for key, widget in self.tuning_widgets.items():
            widget.blockSignals(True)
            widget.setValue(getattr(self.profile.tuning, key))
            widget.blockSignals(False)
        self.range_combo.blockSignals(True)
        total = str(int(self.profile.tuning.total_range))
        self.range_combo.setCurrentText(total if self.range_combo.findText(total) >= 0 else "Custom")
        self.range_combo.blockSignals(False)
        self.invert_check.blockSignals(True)
        self.invert_check.setChecked(self.profile.tuning.invert)
        self.invert_check.blockSignals(False)
        self.adaptive_check.blockSignals(True)
        self.adaptive_check.setChecked(self.profile.tuning.adaptive_smoothing)
        self.adaptive_check.blockSignals(False)
        self.pedal_mode_combo.blockSignals(True)
        self.pedal_mode_combo.setCurrentIndex(0 if self.profile.tuning.pedal_mode == "tilt" else 1)
        self.pedal_mode_combo.blockSignals(False)
        for widget, key in ((self.auto_resume_check, "auto_resume"), (self.palm_check, "palm_pedals"), (self.swap_pedals_check, "swap_pedals")):
            widget.blockSignals(True)
            widget.setChecked(getattr(self.profile.tuning, key))
            widget.blockSignals(False)
        self.loss_combo.blockSignals(True)
        self.loss_combo.setCurrentIndex(1 if self.profile.tuning.loss_mode == "hold" else 0)
        self.loss_combo.blockSignals(False)
        for key, widget in self.board_widgets.items():
            widget.setValue(getattr(self.profile.board, key))
        self.mirror_check.setChecked(self.profile.mirror)
        self.graph.tuning = self.profile.tuning
        self.graph.update()
        self.wizard_step = 0
        self.update_wizard()

    def connect_backend(self):
        self.disarm()
        try:
            # Release any previous acquisition before reconnecting the same vJoy ID.
            self.pump.replace(SimulatedController())
            controller = VJoyController(self.device_id.value()) if self.backend_combo.currentIndex() else SimulatedController()
            self.pump.replace(controller)
            self.show_diagnostics()
        except Exception as exc:
            self.notify("Controller connection", exc)
            self.show_diagnostics()

    def diagnostic_text(self):
        snap = self.runtime.snapshot()
        paths = "\n".join(f"  {'FOUND' if p.is_file() else 'missing'}  {p}" for p in vjoy_paths())
        log_path = data_dir() / "cardboarddrive.log"
        logs = log_path.read_text(encoding="utf-8", errors="replace")[-6000:] if log_path.exists() else "No log entries."
        return (f"CardboardDrive {__version__}\n{platform.platform()}\nPython {platform.python_version()} / OpenCV {cv2.__version__}\n\n"
                f"Backend: {self.pump.controller.name}\nArmed: {self.pump.armed}\nAxis sent: {self.pump.sent:+.4f}\nBackend error: {self.pump.error or 'none'}\n"
                f"Watchdog timeout: {self.pump.timeout * 1000:.0f} ms\nRecovery: unique rotation candidates within maximum turn speed; center retained\n\n"
                f"Camera: {snap.camera_name}\nSource: {self.runtime.source}\nCamera status: {snap.message or 'OK'}\n"
                f"Lens: {'CALIBRATED' if self.runtime.camera_model else 'ESTIMATED'}\nCapture: {snap.frame.shape[1::-1] if snap.frame is not None else 'offline'}\nFPS: {snap.fps:.1f} / processing: {snap.pose.latency_ms:.2f} ms\n"
                f"Decoded IDs: {snap.pose.detected_ids} / pose-used IDs: {snap.pose.marker_ids}\nPose error: {snap.pose.error_px:.3f} px / tilt: {snap.pose.tilt_deg:.1f} deg\n"
                f"Raw angle: {snap.steering.raw_angle:+.3f} / stabilized angle: {snap.steering.angle:+.3f} deg\nAdaptive smoothing: {self.profile.tuning.adaptive_smoothing}, {self.profile.tuning.smoothing_ms:.0f} ms\n"
                f"Auto-confirm nearest turn: {self.profile.tuning.auto_resume}\nCamera pedals: {self.profile.tuning.palm_pedals} / {self.profile.tuning.pedal_mode} / {snap.pedals.status}\nPedal axes available: {self.pump.controller.pedals_available}\nSent gas Y: {self.pump.sent_gas:.3f} / brake Z: {self.pump.sent_brake:.3f}\n"
                f"Tracking: {snap.steering.status}\n\nvJoy DLL search:\n{paths}\n\n"
                "Driver reference: https://github.com/BrunnerInnovation/vJoy/releases/tag/v2.2.2.0\n"
                "Per-game compatibility is untested locally. No force feedback. No keyboard steering.\n\nLOG TAIL\n" + logs)

    def show_diagnostics(self):
        self.diagnostics.setPlainText(self.diagnostic_text())

    def export_report(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export local diagnostics", "cardboarddrive-diagnostics.txt", "Text (*.txt)")
        if path:
            Path(path).write_text(self.diagnostic_text(), encoding="utf-8")

    def open_joy(self):
        import subprocess
        subprocess.Popen(["control.exe", "joy.cpl"])

    def refresh(self):
        snap = self.runtime.snapshot()
        stale = time.monotonic() - snap.stamp > 0.3
        self.camera_view.frame = snap.frame
        self.camera_view.pose = snap.pose
        self.camera_view.tracking = snap.steering.tracking and not stale
        self.camera_view.message = snap.message
        if snap.stamp != self._last_stamp:
            self.camera_view.update()
            self._last_stamp = snap.stamp
        self.wheel.angle = snap.steering.angle
        self.wheel.update()
        self.axis.value = self.cal_axis.value = snap.steering.output if not stale else 0
        self.axis.update()
        self.cal_axis.update()
        self.graph.angle = snap.steering.angle
        self.graph.update()
        self.source_label.setText(snap.camera_name)
        self.tracking_label.setText("SOURCE STALE" if stale and self.runtime.source is not None else snap.steering.status.upper())
        self.connection.setText("●  " + ("SIMULATED" if isinstance(self.pump.controller, SimulatedController) else "vJoy CONNECTED"))
        self.sent_label.setText(f"SENT {self.pump.sent:+.3f}  /  {'ENABLED' if self.pump.armed else 'DISARMED'}")
        self.pedal_label.setText(f"GAS {snap.pedals.gas * 100 if not stale else 0:.0f}% / BRAKE {snap.pedals.brake * 100 if not stale else 0:.0f}%")
        self.pedal_status.setText(snap.pedals.status)
        self.pedal_label.setToolTip(f"Sent to controller: gas {self.pump.sent_gas * 100:.0f}% / brake {self.pump.sent_brake * 100:.0f}%")
        self.camera_view.hands = snap.pedals.hands if not stale else ()
        self.arm_button.setText("Disable output" if self.pump.armed else "Enable output")
        self.resume_button.setEnabled(snap.steering.needs_recovery and snap.pose.angle is not None and not stale)
        self.footer_status.setText(f"{'OUTPUT ENABLED' if self.pump.armed else 'DISARMED'}  /  {snap.camera_name}")
        values = [f"{snap.pose.confidence * 100:.0f}%", f"{len(set(snap.pose.detected_ids))} / 4", f"{snap.fps:.1f}", f"{snap.pose.latency_ms:.1f} ms", f"{snap.pose.error_px:.2f} px"]
        for metric, value in zip(self.metric_values.values(), values):
            metric.setText(value if not stale else "—")
        message = self.pump.error or snap.message
        if self.runtime.source == "demo":
            message = "OPTICAL DEMO / synthetic camera frames / simulated controller only. Center the wheel to begin."
        elif snap.steering.needs_center and snap.frame is not None:
            message = (snap.message + ". " if snap.message else "") + "Center not set: hold at neutral, show a clear marker, then press Space."
        elif snap.steering.needs_recovery:
            message = "Center saved. Reacquiring nearest turn automatically." if self.profile.tuning.auto_resume else "Center saved. Turn count is uncertain: confirm last turn only if no unseen full turn occurred, or return to neutral and set center."
        elif not snap.steering.tracking and not snap.steering.needs_center:
            message = (snap.message + ". " if snap.message else "") + snap.steering.status
        elif not message:
            message = "Tracking active. Enable output when ready." if not self.pump.armed else "Analog output enabled. Keep markers visible."
        self.banner.setText(message or "Print four markers, open a camera, then calibrate center.")
        tuning = self.profile.tuning
        self.locks_label.setText(f"Measured locks: L {tuning.left_lock or tuning.total_range / 2:.1f}° / R {tuning.right_lock or tuning.total_range / 2:.1f}°")
        if self.wizard_step == 0:
            self.cal_feedback.setText(f"Decoded {snap.pose.detected_ids} / pose uses {snap.pose.marker_ids} / error {snap.pose.error_px:.2f} px")
        if self.stability_start is not None:
            if stale or not snap.steering.tracking or snap.steering.needs_center or snap.steering.needs_recovery:
                self.finish_stability(False, "Tracking interrupted. Center the wheel and retry.")
            else:
                self.stability.append(snap.steering.raw_angle)
                elapsed = time.monotonic() - self.stability_start
                self.cal_feedback.setText(f"Hold still... {elapsed:.1f} / 3.0 s")
                if elapsed >= 3:
                    deviation = float(np.std(self.stability))
                    self.finish_stability(deviation < 1.5, f"Angle standard deviation: {deviation:.2f}°. Target below 1.5°.")

    def finish_stability(self, passed, text):
        self.stability_start = None
        self.wizard_next.setEnabled(True)
        if passed:
            self.wizard_step = 6
            self.update_wizard()
        self.cal_feedback.setText(("PASS / " if passed else "RETRY / ") + text)

    def closeEvent(self, event):
        self.timer.stop()
        self.save_session()
        try:
            self.runtime.stop()
        except Exception:
            logging.exception("Camera shutdown")
        try:
            self.pump.close()
        except Exception:
            logging.exception("Controller shutdown")
        event.accept()


def configure_logging():
    handler = RotatingFileHandler(data_dir() / "cardboarddrive.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().setLevel(logging.INFO)
    logging.getLogger().addHandler(handler)


def main():
    parser = argparse.ArgumentParser(description="CardboardDrive optical steering")
    parser.add_argument("--demo", action="store_true", help="Start with synthetic ArUco camera frames and simulated controller")
    parser.add_argument("--check-hand-model", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.check_hand_model:
        # Packaging check: no camera, UI, or controller is opened.
        from .gestures import HandDetector
        detector = HandDetector()
        try:
            assert not detector.detect(np.zeros((360, 640, 3), np.uint8), 1.0)
            args.check_hand_model.write_text("PASS: bundled hand model loaded; blank frame releases pedals.", encoding="utf-8")
        finally:
            detector.close()
        return
    configure_logging()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("CardboardDrive")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow(demo=args.demo)
    window.show()
    result = app.exec()
    # Destroy signal-connected widget cycles before QApplication tears down.
    import shiboken6
    shiboken6.delete(window)
    sys.exit(result)


if __name__ == "__main__":
    main()

