"""Exercise real Qt widgets offscreen; no hardware or kernel drivers required."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time

from PySide6.QtWidgets import QApplication

from cardboarddrive.app import MainWindow, STYLE

# Keep the Qt application alive for the full process. Destroying QApplication
# before Python collects signal-connected widgets can crash Qt during teardown.
_app = None


def test_six_pages_demo_center_and_output(tmp_path, monkeypatch):
    global _app
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    _app = QApplication.instance() or QApplication([])
    app = _app
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    try:
        assert window.pages.count() == 6
        for index in range(6):
            window.nav.setCurrentRow(index)
            app.processEvents()
            assert window.pages.currentIndex() == index
        window.start_source("demo")
        deadline = time.monotonic() + 8
        while not window.runtime.snapshot().steering.tracking and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.03)
        assert window.runtime.snapshot().steering.tracking
        window.center()
        assert not window.runtime.engine.needs_center
        window.toggle_arm()
        assert window.pump.armed
        window.disarm()
        assert window.pump.sent == 0
        window.tuning_widgets["total_range"].setValue(720)
        assert window.profile.tuning.total_range == 720
        window.beamng_preset()
        assert window.profile.tuning.total_range == 540
        assert not window.pump.armed
        window.save_profile()
        assert window.profile_list.count() == 1
        window.board_widgets["marker_mm"].setValue(32)
        window.board_widgets["radius_mm"].setValue(71)
        assert window.apply_layout()
        window.tuning_widgets["smoothing_ms"].setValue(100)
        window.auto_resume_check.setChecked(False)
        window.palm_check.setChecked(True)
        window.pedal_mode_combo.setCurrentIndex(1)
        window.swap_pedals_check.setChecked(True)
        from cardboarddrive.settings import Profile
        saved = Profile.load(tmp_path / "CardboardDrive" / "last-session.json")
        assert saved.board.marker_mm == 32 and saved.board.radius_mm == 71
        assert saved.tuning.smoothing_ms == 100
        assert saved.tuning.adaptive_smoothing
        assert not saved.tuning.auto_resume
        assert saved.tuning.palm_pedals and saved.tuning.swap_pedals
        assert saved.tuning.pedal_mode == "palms"
    finally:
        window.close()
        app.processEvents()
        import shiboken6
        shiboken6.delete(window)
        app.processEvents()
    restored = MainWindow()
    try:
        assert restored.profile.board.marker_mm == 32
        assert restored.profile.board.radius_mm == 71
        assert restored.tuning_widgets["smoothing_ms"].value() == 100
        assert restored.adaptive_check.isChecked()
        assert not restored.auto_resume_check.isChecked()
        assert restored.palm_check.isChecked() and restored.swap_pedals_check.isChecked()
        assert restored.runtime.engine.needs_center
    finally:
        restored.close()
        shiboken6.delete(restored)
        app.processEvents()

