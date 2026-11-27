"""Explicit local hardware integration check; always returns X to neutral.

Run deliberately with no game using the wheel. Reads the Windows joystick API
back after sending a few small analog positions to the installed vJoy device.
"""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardboarddrive.controllers import VJoyController


class JoyInfoEx(ctypes.Structure):
    _fields_ = [(name, wintypes.DWORD) for name in (
        "dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos", "dwUpos", "dwVpos",
        "dwButtons", "dwButtonNumber", "dwPOV", "dwReserved1", "dwReserved2")]


mm = ctypes.WinDLL("winmm")
mm.joyGetNumDevs.restype = wintypes.UINT
mm.joyGetPosEx.argtypes = [wintypes.UINT, ctypes.POINTER(JoyInfoEx)]
mm.joyGetPosEx.restype = wintypes.UINT


def positions():
    found = {}
    for index in range(mm.joyGetNumDevs()):
        info = JoyInfoEx()
        info.dwSize = ctypes.sizeof(info)
        info.dwFlags = 0xFF  # JOY_RETURNALL
        if mm.joyGetPosEx(index, ctypes.byref(info)) == 0:
            found[index] = int(info.dwXpos)
    return found


controller = VJoyController()
try:
    positions()  # Open Windows joystick handles before sending the first report.
    samples = []
    for value in (-0.5, 0, 0.5, 0):
        for _ in range(20):
            controller.write(value)
            time.sleep(0.01)
        result = positions()
        samples.append(result)
        print(f"Command {value:+.2f} / Windows X: {result}")
    matches = [i for i in samples[0] if samples[0][i] < samples[1].get(i, -1) < samples[2].get(i, -1)
               and abs(samples[3].get(i, -999) - samples[1][i]) < 4]
    if not matches:
        raise RuntimeError("No Windows joystick axis reflected the analog commands.")
    print(f"PASS: Windows joystick slots {matches} reflected continuous analog output and neutral return.")
finally:
    controller.close()

