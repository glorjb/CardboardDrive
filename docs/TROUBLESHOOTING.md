# Troubleshooting

## Webcam unavailable

Check the laptop's camera shutter and camera-disable key. Close camera users such as conferencing, streaming, or browser applications. In Windows, review Camera privacy permissions for desktop applications yourself; CardboardDrive does not modify them. Try a manual camera index. Capture tries DirectShow then MSMF, and automatic selection probes indices 0 through 4. If a backend blocks while opening/closing, wait and retry; an independent watchdog centers output during a stalled capture. Restart the app if a camera driver never returns.

## Markers missing or low confidence

Use genuine DICT_4X4_50 IDs 0, 1, 2, 3 from this generator. Keep the black border and 4 mm white quiet zone. Print solid black/white without image enhancement or dithering. Measure the square after the printer app handles it. Move closer, improve diffuse lighting, reduce motion speed and tilt, and remove shiny tape. Print a larger square if the paper width permits. A heavily blurred marker cannot be reconstructed reliably. One full marker can sustain pose tracking; more visible markers improve geometry and confidence.

## Angle changes with tilt or jitter

Check marker positions with a ruler. All markers must be flat, upright relative to each other, and at the configured center radius. A warped cardboard disc breaks the planar model. Use checkerboard lens calibration instead of estimated intrinsics. Hold within 75 degrees of the camera; practically, much smaller tilt is better. Mild time-based smoothing can reduce jitter, at the cost of latency. The stability test targets an angle standard deviation below 1.5 degrees over three seconds.

## Center and turn count after occlusion

Version 0.1.1 preserves center through occlusion and removes the old unconditional 170 ms reset. It compares full-turn equivalents against elapsed time and the configured maximum angular speed. If only one rotation is plausible, tracking resumes. Version 0.1.2 defaults to auto-confirming the nearest turn after three valid observations over at least 60 ms. It retains the original center and assumes less than half a turn of hidden movement. Disable auto-confirm in Tuning to keep manual confirmation. If unsure, return the wheel to its real neutral position and set center. Clear center is the manual removal action. Camera/source or geometry changes still require a new center. A longer output timeout cannot reveal unseen turns, and lowering the maximum speed is valid only if your physical movements stay within it.

## Left/right jitter

Enable Adaptive anti-jitter smoothing in Tuning and start at 80 ms. Increase toward 120 ms for more stabilization. This filters both the displayed steering angle and the output axis; Diagnostics retains the raw angle for comparison. Use your measured geometry. For example, the sample `Mounted wheel` profile uses 32 mm black squares at 71 mm from the wheel center to each square's center. The app now restores applied settings automatically. Amber marker outlines mean codes were read but are not currently used for steering; green outlines mean valid tracked markers. Improving lighting, flatness, apparent marker size, and lens calibration improves the underlying measurement rather than just filtering its noise.

## Wheel does not turn the game

Simulation never emits a Windows controller. Install signed vJoy deliberately, configure device 1 / X axis, connect the backend, use the real webcam, calibrate center, and enable output. Test Windows Game Controllers before testing the game. vJoy busy means another process owns it. Wrong-architecture or missing SDK DLL errors require the trusted x64 installation path. No keyboard steering is generated. Forza support cannot be assumed from generic DirectInput support; no XInput emulation is bundled.

## Steering direction, lock, and sensitivity

Mirror preview does not reverse steering. Clockwise in raw camera pixels is positive; use the inversion control if game direction is wrong. Measured left/right locks override the selected rotation range. Clear measured locks in Tuning to use exactly half of the total range. A total range of 900 means 450 degrees each way. Start linear, then adjust exponent/sensitivity. Check for a second nonlinear curve or speed-sensitive assist in-game before compensating in the app.

## Latency

The processing metric excludes webcam exposure and buffering. Add light to shorten exposure, close competing camera users, reduce smoothing, and keep the laptop on a suitable power/performance mode. Preview updates are capped near 30 Hz with a latest-frame mailbox; the worker does not accumulate GUI-frame messages. Synthetic moving frames can run slower than real camera processing because the demo also rasterizes marker perspectives. The output pump runs independently at 100 Hz.

## Logs, profiles, packaging

Use Diagnostics to export a local text report or open `%LOCALAPPDATA%/CardboardDrive`. Logs rotate at approximately 1 MB with three backups. Reports can include local paths and device details; inspect them before sharing. The app does not upload reports. Corrupt/unsupported profiles are rejected. Calibration center and turn count do not survive app/source restarts. To use another source checkout, regenerate its local environment with Install.cmd. For portable builds, keep `_internal` beside CardboardDrive.exe; copying the EXE alone is insufficient.

If Windows rejects the signed controller driver, do not disable security features. Record the Windows version, the driver's error, and the official installer log, then investigate support for that exact build. A driver restart or reboot may be necessary after installation. The app's normal stop/close centers the axis and relinquishes vJoy. A forced process kill, machine suspension, or kernel failure cannot provide the same guarantee; stop the vehicle before closing the app.


## Palm pedal is missing, swapped, or flickering

Enable camera gas/brake in Tuning, select Open palms, and use a real webcam, then set center. Check Dashboard gas/brake values before enabling output. Hold four fingers straight toward the camera, with hands separated on their own sides of the image. The center 12% is neutral. Mirror preview on: right is gas, left is brake; use Swap sides if desired. Both open palms apply both pedals. Keep palms well lit and in frame; crossing hands changes zone meaning. A recognized open palm needs 120 ms confirmation and then rises over 250 ms. Grips, missing hands, and stale hand results release the pedals; they never latch on.

If dashboard pedals work but the game does not, connect vJoy and check that Y/Z axes are available in Diagnostics. Bind throttle to Y and brake to Z separately, reversing the game binding if release reads as fully pressed. A model-load error appears on Dashboard; restart camera after repairing source dependencies or keeping the complete portable folder together. Hand inference uses a separate worker, so it does not block steering.
