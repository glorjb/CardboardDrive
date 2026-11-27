"""No keyboard emulation. Native vJoy SDK plus an explicitly simulated sink."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import os
from pathlib import Path
import threading
import time


class ControllerError(RuntimeError):
    pass


class SimulatedController:
    name = "SIMULATED / no game input"

    def __init__(self):
        self.value = 0.0
        self.gas = self.brake = 0.0
        self.pedals_available = True

    def write_controls(self, value, gas=0.0, brake=0.0):
        self.write(value)
        self.gas = max(0.0, min(1.0, gas)) if math.isfinite(gas) else 0.0
        self.brake = max(0.0, min(1.0, brake)) if math.isfinite(brake) else 0.0

    def write(self, value: float):
        self.value = max(-1.0, min(1.0, value)) if math.isfinite(value) else 0.0

    def close(self):
        self.write_controls(0)


def vjoy_paths() -> list[Path]:
    paths = []
    for var in ("DRIVEBOARD_VJOY_DLL", "CARDBOARDDRIVE_VJOY_DLL"):   # old name still works
        if os.environ.get(var):
            paths.append(Path(os.environ[var]))
    for root in (os.environ.get("ProgramW6432", "C:/Program Files"), os.environ.get("ProgramFiles", "C:/Program Files")):
        paths.extend([Path(root) / "vJoy/x64/vJoyInterface.dll", Path(root) / "vJoy/vJoyInterface.dll"])
    return list(dict.fromkeys(paths))


class VJoyController:
    name = "vJoy / DirectInput X axis"
    AXIS_X = 0x30
    AXIS_Y = 0x31
    AXIS_Z = 0x32

    def __init__(self, device_id: int = 1, dll_path: str | None = None):
        if os.name != "nt":
            raise ControllerError("vJoy is only available on Windows.")
        if not 1 <= device_id <= 16:
            raise ControllerError("vJoy device ID must be 1 to 16.")
        path = Path(dll_path) if dll_path else next((p for p in vjoy_paths() if p.is_file()), None)
        if path is None:
            raise ControllerError("vJoy SDK DLL not found. Install signed vJoy 2.2.2.0, configure device 1 with X axis, then reconnect. See docs/SETUP.md.")
        self.device_id = device_id
        self.acquired = False
        self.pedal_bounds = {}
        self.pedals_available = False
        try:
            self.dll = ctypes.CDLL(str(path))  # SDK exports __cdecl (not stdcall).
            signatures = {
                "vJoyEnabled": ([], wintypes.BOOL),
                "GetVJDStatus": ([wintypes.UINT], ctypes.c_int),
                "AcquireVJD": ([wintypes.UINT], wintypes.BOOL),
                "RelinquishVJD": ([wintypes.UINT], None),
                "GetVJDAxisExist": ([wintypes.UINT, wintypes.UINT], wintypes.BOOL),
                "GetVJDAxisMin": ([wintypes.UINT, wintypes.UINT, ctypes.POINTER(wintypes.LONG)], wintypes.BOOL),
                "GetVJDAxisMax": ([wintypes.UINT, wintypes.UINT, ctypes.POINTER(wintypes.LONG)], wintypes.BOOL),
                "SetAxis": ([wintypes.LONG, wintypes.UINT, wintypes.UINT], wintypes.BOOL),
            }
            for name, (args, restype) in signatures.items():
                fn = getattr(self.dll, name)
                fn.argtypes, fn.restype = args, restype
            if not self.dll.vJoyEnabled():
                raise ControllerError("vJoy driver is disabled or unavailable.")
            status = self.dll.GetVJDStatus(device_id)
            if status != 1:  # VJD_STAT_FREE; never take an already-owned controller.
                raise ControllerError(f"vJoy device {device_id}: {['owned', 'free', 'busy', 'missing', 'unknown'][status] if status in range(5) else status}. Close other feeders or configure the device.")
            if not self.dll.GetVJDAxisExist(device_id, self.AXIS_X):
                raise ControllerError("Enable the X axis in Configure vJoy first.")
            if not self.dll.AcquireVJD(device_id):
                raise ControllerError("Could not acquire vJoy device.")
            self.acquired = True
            low, high = wintypes.LONG(), wintypes.LONG()
            if not self.dll.GetVJDAxisMin(device_id, self.AXIS_X, ctypes.byref(low)) or not self.dll.GetVJDAxisMax(device_id, self.AXIS_X, ctypes.byref(high)) or high.value <= low.value:
                raise ControllerError("Could not read vJoy X axis bounds.")
            self.low, self.high = low.value, high.value
            for axis in (self.AXIS_Y, self.AXIS_Z):
                if self.dll.GetVJDAxisExist(device_id, axis):
                    low, high = wintypes.LONG(), wintypes.LONG()
                    if not self.dll.GetVJDAxisMin(device_id, axis, ctypes.byref(low)) or not self.dll.GetVJDAxisMax(device_id, axis, ctypes.byref(high)) or high.value <= low.value:
                        raise ControllerError("Could not read vJoy pedal axis bounds.")
                    self.pedal_bounds[axis] = (low.value, high.value)
            self.pedals_available = len(self.pedal_bounds) == 2
            self.write(0)
            self._write_pedals(0, 0)
        except Exception as exc:
            self.close()
            if isinstance(exc, ControllerError):
                raise
            raise ControllerError(f"Cannot load vJoy x64 SDK: {exc}") from exc

    def write(self, value: float):
        if not math.isfinite(value):
            value = 0
        raw = round(self.low + (max(-1, min(1, value)) + 1) / 2 * (self.high - self.low))
        if not self.dll.SetAxis(raw, self.device_id, self.AXIS_X):
            raise ControllerError("vJoy axis update failed. Output disarmed; reconnect the controller.")

    def _write_pedals(self, gas, brake):
        failed = False
        for axis, value in ((self.AXIS_Y, gas), (self.AXIS_Z, brake)):
            if axis in self.pedal_bounds:
                low, high = self.pedal_bounds[axis]
                value = max(0.0, min(1.0, value)) if math.isfinite(value) else 0.0
                failed |= not self.dll.SetAxis(round(low + value * (high - low)), self.device_id, axis)
        if failed:
            raise ControllerError("vJoy pedal update failed. Reconnect the controller.")

    def write_controls(self, value, gas=0.0, brake=0.0):
        if (gas or brake) and not self.pedals_available:
            raise ControllerError("Enable Y and Z axes in Configure vJoy, then reconnect, to use palm pedals.")
        try:
            self.write(value)
            self._write_pedals(gas, brake)
        except Exception:
            try:
                self._write_pedals(0, 0)
            finally:
                raise

    def close(self):
        if self.acquired:
            try:
                if hasattr(self, "low"):
                    try:
                        self.write(0)
                    finally:
                        self._write_pedals(0, 0)
            finally:
                self.dll.RelinquishVJD(self.device_id)
                self.acquired = False


class OutputPump:
    """Independent watchdog: neutral even when the camera read or UI stalls.

    The native driver cannot be made crash-proof by a userspace feeder; a forced
    process termination may leave the last value until Windows releases the device.
    """
    def __init__(self, controller=None, timeout: float = 0.25):
        self.controller = controller or SimulatedController()
        self.timeout = timeout
        self.value = 0.0
        self.sent = 0.0
        self.gas = self.brake = self.sent_gas = self.sent_brake = 0.0
        self.pedal_stamp = 0.0
        self.heartbeat = 0.0
        self.armed = False
        self.error = ""
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="controller-watchdog", daemon=True)
        self.thread.start()

    def publish(self, value: float, gas=0.0, brake=0.0, pedal_stamp=0.0):
        with self._lock:
            self.value = value if math.isfinite(value) else 0.0
            self.gas, self.brake, self.pedal_stamp = gas, brake, pedal_stamp
            self.heartbeat = time.monotonic()

    def _write(self, value, gas=0.0, brake=0.0):
        if hasattr(self.controller, "write_controls"):
            self.controller.write_controls(value, gas, brake)
        else:
            self.controller.write(value)

    def set_armed(self, armed: bool):
        with self._lock:
            self.armed = armed
            if not armed:
                self.value = 0
                self.gas = self.brake = self.sent_gas = self.sent_brake = 0.0
                self._write(0)
                self.sent = 0

    def replace(self, controller):
        with self._lock:
            self.armed = False
            self.controller.close()
            self.controller = controller
            self.value = self.sent = 0
            self.gas = self.brake = self.sent_gas = self.sent_brake = 0.0
            self.heartbeat = self.pedal_stamp = 0.0
            self.error = ""

    def _run(self):
        while not self._stop.wait(0.01):
            with self._lock:
                now = time.monotonic()
                fresh = self.armed and now - self.heartbeat < self.timeout
                value = self.value if fresh else 0.0
                pedals_fresh = fresh and 0 <= now - self.pedal_stamp < min(0.2, self.timeout)
                gas, brake = (self.gas, self.brake) if pedals_fresh else (0.0, 0.0)
                try:
                    self._write(value, gas, brake)
                    self.sent = value
                    self.sent_gas, self.sent_brake = gas, brake
                except Exception as exc:
                    self.error = str(exc)
                    self.armed = False
                    self.sent = 0
                    self.sent_gas = self.sent_brake = 0.0
                    try:
                        self._write(0)
                    except Exception:
                        pass

    def close(self):
        self._stop.set()
        self.thread.join(timeout=2)
        with self._lock:
            self.controller.close()

