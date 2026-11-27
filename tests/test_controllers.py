import ctypes
import math
from ctypes import wintypes

import pytest

from cardboarddrive.controllers import ControllerError, SimulatedController, VJoyController


class Function:
    def __init__(self, call):
        self.call = call
    def __call__(self, *args):
        return self.call(*args)


class FakeSDK:
    def __init__(self, status=1, has_axis=True):
        self.writes = []
        self.released = False
        self.vJoyEnabled = Function(lambda: True)
        self.GetVJDStatus = Function(lambda device: status)
        self.AcquireVJD = Function(lambda device: True)
        self.RelinquishVJD = Function(self.release)
        self.GetVJDAxisExist = Function(lambda device, axis: has_axis)
        self.GetVJDAxisMin = Function(lambda device, axis, ptr: self.bound(ptr, 100))
        self.GetVJDAxisMax = Function(lambda device, axis, ptr: self.bound(ptr, 20100))
        self.SetAxis = Function(self.axis)
    def bound(self, ptr, value):
        ctypes.cast(ptr, ctypes.POINTER(wintypes.LONG))[0] = value
        return True
    def release(self, device):
        self.released = True
    def axis(self, raw, device, axis):
        self.writes.append((raw, device, axis))
        return True


def test_native_axis_uses_driver_bounds_and_releases(monkeypatch):
    sdk = FakeSDK()
    monkeypatch.setattr(ctypes, "CDLL", lambda path: sdk)
    controller = VJoyController(dll_path="trusted-test-sdk.dll")
    controller.write(-1)
    controller.write(1)
    controller.write(math.nan)
    controller.close()
    assert [raw for raw, _, axis in sdk.writes if axis == 0x30] == [10100, 100, 20100, 10100, 10100]
    assert all(device == 1 for _, device, _ in sdk.writes)
    assert all(raw == 100 for raw, _, axis in sdk.writes if axis != 0x30)
    assert sdk.released


@pytest.mark.parametrize("status,has_axis", [(2, True), (3, True), (1, False)])
def test_unavailable_or_misconfigured_native_device(monkeypatch, status, has_axis):
    sdk = FakeSDK(status, has_axis)
    monkeypatch.setattr(ctypes, "CDLL", lambda path: sdk)
    with pytest.raises(ControllerError):
        VJoyController(dll_path="trusted-test-sdk.dll")
    assert not sdk.writes


def test_simulated_nonfinite_is_neutral():
    sink = SimulatedController()
    sink.write(3)
    assert sink.value == 1
    sink.write(math.inf)
    assert sink.value == 0


def test_pedals_are_independent_unipolar_axes(monkeypatch):
    sdk = FakeSDK()
    monkeypatch.setattr(ctypes, "CDLL", lambda path: sdk)
    controller = VJoyController(dll_path="trusted-test-sdk.dll")
    controller.write_controls(-0.5, 1, 0.25)
    assert sdk.writes[-3:] == [(5100, 1, 0x30), (20100, 1, 0x31), (5100, 1, 0x32)]
    controller.close()
    assert sdk.writes[-2:] == [(100, 1, 0x31), (100, 1, 0x32)]


def test_steering_only_device_rejects_pressed_pedals(monkeypatch):
    sdk = FakeSDK()
    sdk.GetVJDAxisExist = Function(lambda device, axis: axis == 0x30)
    monkeypatch.setattr(ctypes, "CDLL", lambda path: sdk)
    controller = VJoyController(dll_path="trusted-test-sdk.dll")
    assert not controller.pedals_available
    controller.write_controls(0.5)
    with pytest.raises(ControllerError, match="Y and Z"):
        controller.write_controls(0.5, 1, 0)
    controller.close()

