# BeamNG.drive setup

CardboardDrive is designed around BeamNG's PC controller/steering binding workflow. **A successful physical-camera/vJoy/BeamNG driving session has not yet been verified here.** The instructions below follow [BeamNG's steering setup documentation](https://docs.beamng.com/support/hardware/steering_wheel_setup/) and [input troubleshooter](https://docs.beamng.com/support/hardware/steering_wheel_common_problems/Input_troubleshooting_guide.pdf), plus the implemented vJoy X-axis backend.

1. Complete [Windows setup](SETUP.md), including the separate signed vJoy driver installation. Check analog movement in Windows Game Controllers before opening BeamNG.
2. In **Game Profiles**, choose the BeamNG 540-degree preset or load your measured profile. A total range of 540 means 270 degrees left and 270 right unless calibrated locks override those values. The preset preserves your measured cardboard layout.
3. Open the **real webcam**, hold the cardboard at neutral, and set center. In Diagnostics, connect vJoy device 1. On Dashboard, enable output.
4. In BeamNG open **Options > Controls > Bindings > Vehicle > Steering**. Add a steering-axis binding. Turn the wheel slowly while the binding dialog listens, then choose the vJoy X axis. Remove unintended duplicate steering-axis bindings if they interfere.
5. Start with **Direct** filtering, linearity 1, and little or no extra deadzone. The app already supplies a deadzone and smoothing. Match BeamNG's rotation setting to the app's range/locks where applicable. Do not stack nonlinear curves until the linear setup behaves correctly.
6. Disable force feedback for this device. Cardboard has no force-feedback actuator and CardboardDrive does not implement FFB.
7. Use a stock vehicle, low speed, and a clear test area. Verify neutral, smooth left/right travel, both full locks, short occlusion, and neutral output after stopping the camera. For palm pedals, enable camera gas/brake in Tuning and bind Throttle to vJoy Y and Brake to vJoy Z. Keep the wheel steady and activate just the desired palm while each binding listens. Verify released hands read 0% and open palms reach 100%; invert that game binding if necessary. Both open palms apply both pedals.
8. Save the CardboardDrive profile and BeamNG bindings. Applied settings also restore automatically on restart. Set center when opening a new camera session; brief tracking loss preserves it.

If BeamNG does not see vJoy, first check the device in `joy.cpl`. Close conflicting feeder software. Try disabling Steam Input for this game if it is intercepting or remapping the DirectInput device. If an axis moves correctly in Windows but not in-game, use BeamNG's own input troubleshooting documentation and verify the binding/filter before changing tracking settings.

Space centers and Escape disarms **while CardboardDrive has focus**. The camera and watchdog continue running when the game has focus. Stop the vehicle before intentionally changing applications to recalibrate. Center remains saved through tracking loss. Auto-confirm is enabled by default: after reacquisition it assumes the nearest equivalent to the last turn. Disable it in Tuning for manual confirmation. Hidden rotations over half a turn can produce the wrong count; physically return to neutral and set center if that happens. Do not re-center while holding a turned wheel unless you intend that position to become neutral.


Wheel tilt is the default pedal mode. Capture neutral with Set center, then tip top away for throttle or toward you for brake while binding Y and Z respectively. Bind one axis at a time and keep steering steady. Palm mode remains optional and supports simultaneous throttle/brake.
