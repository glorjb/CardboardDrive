"""Offscreen application render for checking layout without desktop control."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
import shiboken6
from cardboarddrive.app import MainWindow, STYLE
from cardboarddrive.settings import BoardConfig, Profile

out = Path("tmp/ui-0.1.2")
out.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as folder:
    os.environ["LOCALAPPDATA"] = folder
    Profile(board=BoardConfig(marker_mm=32, radius_mm=71)).save(Path(folder) / "CardboardDrive/last-session.json")
    app = QApplication([])
    for font_name in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf"):
        font_path = Path("C:/Windows/Fonts") / font_name
        if font_path.exists():
            QFontDatabase.addApplicationFont(str(font_path))
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    window.start_source("demo")
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    window.center()
    for index, name in [(0, "dashboard"), (2, "tuning"), (5, "diagnostics")]:
        window.nav.setCurrentRow(index)
        app.processEvents()
        window.refresh()
        app.processEvents()
        window.grab().save(str(out / f"{name}.png"))
    window.close()
    app.processEvents()
    shiboken6.delete(window)
    app.processEvents()
print("Rendered updated Dashboard, Tuning, Diagnostics.")
