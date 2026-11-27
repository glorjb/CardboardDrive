# Hardware release tests

Run these on the packaged build (`dist/<version>/CardboardDrive/CardboardDrive.exe`), not the source environment. Write the result, date and any notes next to each test, then tick the matching item in `RELEASE.md`. A test passes only if every pass condition holds.

Setup for all tests: signed vJoy 2.2.2.0, device 1 with X, Y and Z axes. Open `joy.cpl` (Windows Game Controllers) > vJoy Device > Properties to watch the axes. In CardboardDrive, Diagnostics > vJoy / DirectInput > device 1 > Connect backend. Default tuning, loss mode **neutral**.

Record once: Windows version and build, webcam model, marker size and center radius, lighting.

## 1. Printed markers

1. Print the four markers at 100% and attach them as in `docs/SETUP.md`. Measure the black square and set that size in Marker Studio.
2. Dashboard > open webcam. Hold the wheel upright at your normal distance.

Pass: all four IDs (0–3) are shown green; Diagnostics reports 4 decoded and 4 pose-used markers; the marker count stays steady while the wheel is held still.

## 2. Centering

1. Hold the wheel at rest, press **Space** (Set center), then **Enable output**.

Pass: the steering gauge reads about 0°, and the joy.cpl X axis sits in the middle and stays there for 10 seconds without visible drift.

## 3. Range

1. Run the Calibration wizard (center, left lock, right lock, direction check, stability test).
2. Turn slowly to full left, back to center, then to full right.

Pass: X moves smoothly in the right direction, reaches the end on each side at the recorded locks, and returns to the middle at center. The stability test passes (below 1.5° standard deviation).

## 4. Occlusion

1. While steering about a quarter turn, cover markers one, two, then three at a time with your hands.
2. Cover all four for about one second without turning, then uncover.

Pass: with at least one marker fully visible, steering continues. With all covered, X goes to center within about 250 ms. After uncovering, tracking resumes at the right angle with the original center and no jump.

## 5. Camera unplug

1. With output enabled and the wheel turned off-center, unplug the webcam (or close the laptop camera shutter, and record which one).
2. Plug it back in and reopen the camera from Dashboard.

Pass: X returns to center, the app shows the disconnect message, output is disarmed, and the app does not crash. After reconnecting, a new center and enabling output give working steering again.

## 6. Stale-input neutralization

1. With output enabled and the wheel held off-center, move the wheel fully out of the camera view and hold it there.
2. With pedals enabled (tilt mode), hold gas, then hide the wheel.

Pass: X returns to center and Y/Z return to released within about 250 ms in each case, and stay there until tracking is back.

## 7. Tilt pedals in BeamNG.drive

1. Tuning > Camera gas / brake > Wheel tilt. Set center upright with two or more markers visible.
2. In BeamNG.drive bind X = steering, Y = throttle, Z = brake (see `docs/BEAMNG.md`).
3. Drive: tip the top away for gas, toward you for brake, upright for neither.

Pass: in-game throttle and brake follow the tilt in proportion, read 0% when upright, are never both applied, and release when markers are lost.

## 8. Open-palm pedals in BeamNG.drive

1. Tuning > Camera gas / brake > Open palms. Same bindings.
2. Drive: open the screen-right palm for gas, screen-left for brake, both for both, grip for neither.

Pass: each combination gives the expected in-game result, grip releases within about a quarter second, and normal steering does not set off pedals by accident during a few minutes of driving. Note any false activations.

## 9. Steering in BeamNG.drive

Drive one full lap or a few minutes in BeamNG.drive using the wheel.

Pass: steering is usable and direction is correct; note range used, smoothing, and any lag or jitter you notice.

## 10. Normal exit

1. With output enabled and the wheel off-center, close the app with the window close button.

Pass: X returns to center (and Y/Z release) before the app closes, and joy.cpl shows the device free (a new CardboardDrive start can connect to it without a "busy" error).

## 11. Packaged launch on a clean Windows user

1. Create a separate local Windows user with no Python or dev tools on its PATH. vJoy is installed system-wide, so it is available.
2. Copy `CardboardDrive-Windows-x64.zip`, check its SHA-256 against `dist/SHA256SUMS.txt`, and extract it.
3. Start `CardboardDrive.exe`, then repeat a short version of tests 1, 2 and 10.

Pass: the app starts without errors or missing-DLL messages (an unsigned-app SmartScreen prompt is expected; note it). The demo (`CardboardDrive.exe --demo`) also runs. Steering reaches joy.cpl.
