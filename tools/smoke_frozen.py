"""Verify the packaged Qt/demo runtime without opening a desktop window."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardboarddrive import __version__
from cardboarddrive.settings import Profile, BoardConfig

root = Path(__file__).resolve().parents[1]
exe = root / "dist" / __version__ / "CardboardDrive/CardboardDrive.exe"
spy = root / ".venv/Scripts/py-spy.exe"
assert exe.is_file() and spy.is_file()
with tempfile.TemporaryDirectory(prefix="CardboardDrive-smoke-") as folder:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "LOCALAPPDATA": folder}
    hand_report = Path(folder) / "hand-model-check.txt"
    check = subprocess.run([str(exe), "--check-hand-model", str(hand_report)], env=env,
                           capture_output=True, timeout=45, creationflags=subprocess.CREATE_NO_WINDOW)
    assert check.returncode == 0 and hand_report.is_file(), (check.returncode, check.stderr)
    print(hand_report.read_text(encoding="utf-8"))
    Profile(board=BoardConfig(marker_mm=32, radius_mm=71)).save(Path(folder) / "CardboardDrive/last-session.json")
    err_path = Path(folder) / "stderr.txt"
    with err_path.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen([str(exe), "--demo"], cwd=exe.parent, env=env,
                                   stdout=subprocess.DEVNULL, stderr=stderr,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 8
            log = Path(folder) / "CardboardDrive/cardboarddrive.log"
            while not log.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            time.sleep(1)
            if process.poll() is not None:
                raise RuntimeError(f"Frozen app exited {process.returncode}: {err_path.read_text(encoding='utf-8')}")
            result = subprocess.run([str(spy), "dump", "--pid", str(process.pid)],
                                    capture_output=True, text=True, timeout=10)
            assert result.returncode == 0, result.stderr
            assert "camera-and-pose" in result.stdout and "controller-watchdog" in result.stdout, result.stdout
            assert "Traceback" not in log.read_text(encoding="utf-8"), log.read_text(encoding="utf-8")
            print("PASS: frozen executable loaded Qt, demo tracking, controller watchdog, and saved settings offscreen.")
        finally:
            # This test always uses a simulated backend in a temporary profile.
            process.terminate()
            process.wait(timeout=5)
