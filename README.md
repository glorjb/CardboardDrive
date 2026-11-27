# DriveBoard

A native Windows application that tracks four printed ArUco markers on a cardboard wheel and feeds a continuous analog steering axis to vJoy. There is no keyboard steering emulation. The six-page PySide6 interface includes live camera overlays, steering instruments, a calibration wizard, response tuning, printable markers, profiles, and diagnostics.

## Launch

Double-click **Launch DriveBoard.cmd**. It prefers the updated `dist/0.1.3/DriveBoard/DriveBoard.exe`, falls back to the original build, then to the local Python environment. Close the old app before restarting so it releases the webcam and vJoy. **Launch Demo.cmd** starts the optical demo, which renders genuine ArUco images and processes them through the actual detector. The simulated output backend needs no driver and does not control games.

For source installation, double-click **Install.cmd**. It installs Python packages into `.venv`; it does not install drivers. Requires Windows x64 and Python 3.11 or newer (validated here with Python 3.11). The portable build requires no Python installation. Keep its `_internal` directory beside the executable.

## First real session

1. In **Marker Studio**, set the usable cardboard width, black marker size, and marker-center radius. The default is diameter 250 mm, markers 38 mm, center radius 55 mm. This keeps the four codes inward and leaves about 47 mm outside their white borders near the left/right hand positions. The disc need not be a perfect circle: the tracker uses the marker layout, not the outer edge. Measure the marker positions with a ruler.
2. Export four markers and the placement guide. Pre-generated **57 mm** and **58 mm** sets are in `output/markers/`. Print at 100% / actual size with white margins. A phone thermal-printer app may resize images: measure the black square afterward and set the measured size in Marker Studio.
3. Attach IDs 0 top, 1 right, 2 bottom, 3 left on the camera-facing side. All UP arrows point to the top at neutral. Grip the outer rim, keep the codes inward, and flatten any paper folds beneath the stickers. One complete visible marker can maintain tracking; keep two or more clear when possible.
4. Open the webcam on **Dashboard**. Automatic selection tries indices 0–4; manual indices 0–7 are available. Frames remain local and are not recorded or uploaded.
5. Run **Calibration**. Set center, record comfortable left/right locks, verify direction, and run the stability test. Optional checkerboard lens calibration improves tilt correction.
6. Install and configure signed vJoy separately, then connect it in **Diagnostics**. Enable output on Dashboard and bind the vJoy X axis in the game.

Read [setup](docs/SETUP.md), [BeamNG configuration](docs/BEAMNG.md), [troubleshooting](docs/TROUBLESHOOTING.md), and [driver/game research](docs/RESEARCH.md).

`profiles/` holds sample configuration. `Mounted wheel.json` is the developer's wheel: **32 mm black squares, 71 mm marker-center radius** (55 mm from the wheel center to the inner black edge, plus 16 mm). `BeamNG.drive.json` uses the default printable layout. Measure your own wheel and set its values in Marker Studio. Settings restore automatically from `%LOCALAPPDATA%/DriveBoard/last-session.json`. The only environment setting is the optional `DRIVEBOARD_VJOY_DLL` (the old `CARDBOARDDRIVE_VJOY_DLL` still works) (see [setup](docs/SETUP.md)).

## Steering behavior

Clockwise rotation in the unmirrored camera image is positive. Mirroring affects the preview only. Use inversion if the direction in your game is reversed. The four markers share one rigid board coordinate system; the app fits planar PnP poses using complete-marker consensus, rejects inconsistent geometry, and extracts the camera-Z twist from the pose. A contrast-normalized detection pass recovers additional readable codes when the first pass misses some. Green overlays identify markers used for tracking; amber overlays identify readable codes not currently used for an accepted pose. The marker count reports actual decoded IDs separately from pose-used IDs in Diagnostics.

Supported total ranges: 90, 180, 270, 360, 540, 720, 900 degrees and custom 30–2160 degrees. Left/right measurements override the half-range for their respective sides. Tuning includes deadzone, exponent, sensitivity, time-based smoothing, output limit, inversion, and tracking-loss handling. Profiles preserve these measurements and marker geometry; session center and turn count are deliberately not persisted.

The tracker unwraps incremental angles across multiple turns. **Tracking loss preserves the center reference and last known angle.** On reacquisition it considers every full-turn equivalent consistent with the configured maximum speed and elapsed time. A unique candidate resumes automatically. With **Auto-confirm nearest turn** enabled (default), ambiguous reacquisition waits for three valid observations over at least 60 ms and selects the equivalent nearest the last angle. This assumes less than half a turn of hidden movement; unseen full turns cannot be reconstructed. Disable auto-confirm in Tuning to pause for **Confirm last turn** instead. Otherwise return the physical wheel to neutral and set center. **Clear center** removes the reference manually. Camera/source, lens, and layout/profile changes still require a new session center. The old unconditional 170 ms reset is removed. Immediate-neutral or brief-hold loss behavior remains configurable, with an independent 100 Hz watchdog that neutralizes stale input. A forced OS process termination or kernel failure cannot be guaranteed to neutralize the driver.

**Adaptive anti-jitter smoothing**, enabled at 80 ms by default, filters the unwrapped angle before both the gauge and controller mapping. It suppresses slow small fluctuations and increases responsiveness during faster turns. Try 100-120 ms for a steadier wheel; zero disables filtering. Disabling adaptive mode retains the original fixed output filter. Invalid tracking always bypasses smoothing to reach the configured safe output promptly.

The physical board is assumed rigid and planar. Keep tilt below 75 degrees; useful tracking generally requires each visible black square to span at least 28 pixels. Severe motion blur, occlusion of every marker, glossy tape, and flexible cardboard cannot be solved by software. Estimated lens parameters work for initial setup; use the included lens calibration workflow for greater accuracy. Confidence is a quality score, not a calibrated probability. Processing latency is detector/pose CPU time, excluding camera exposure, capture buffering, display, and game latency.

## Verification and current limits

Automated tests cover angle wrapping, 900-degree turns in both directions, arbitrary center calibration, steering curves, deadzone, smoothing, asymmetric locks, malformed settings, tracking loss, watchdog neutralization, marker export/decoding, tilt/occlusion pose recovery, camera-model persistence, and actual Qt page/demo controls. Rendered markers are decoded through OpenCV, including reduced lighting and mild blur. These checks do not replace a physical webcam/printed-marker drive test.

The real output adapter calls the native vJoy SDK with explicit C signatures, validates the X axis, reads its actual min/max, acquires the device, and centers/releases it on normal shutdown. No extra `pyvjoy` package is required. Palm pedals provide independent gas on Y and brake on Z; no force feedback or XInput backend is included. Game-specific end-to-end compatibility must be validated on your hardware; no game is marked tested merely because it accepts DirectInput.

## Develop and package

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m cardboarddrive --demo
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist/0.1.2 DriveBoard.spec
```

`requirements.txt` supplies compatible dependency ranges. `requirements-lock.txt` records the validated Windows development environment. `Build.ps1` additionally runs tests and copies the guides/printables into the portable folder. The application executable is unsigned. The installation scripts do not alter Windows security settings or execution policy.

## Architecture

- `settings.py`: validated board/tuning/profile models and local storage.
- `markers.py`: authentic marker rasterization, thermal PDFs, measured placement guides.
- `vision.py`: ArUco detection, robust shared-board pose, lens models/calibration.
- `steering.py`: unwrapping, center/locks, mapping, filtering, loss state machine.
- `filters.py`: speed-adaptive angle filtering.
- `controllers.py`: simulated/native vJoy adapters and an independent watchdog.
- `runtime.py`: worker-thread capture, latest-frame mailbox, synthetic optical source.
- `widgets.py`, `app.py`: native Qt instruments and the six-page desktop UI.

New pedal, gesture, telemetry, or controller backends can attach at the runtime/controller boundary without changing marker geometry or the steering model. Settings and rotating logs live in `%LOCALAPPDATA%/DriveBoard`. No network connection is required to run the application.


## Palm gas and brake (0.1.2)

Enable **Camera gas / brake** in Tuning and select **Open palms**. Keep hands on their own camera sides: with mirror preview on, screen-right open palm applies gas and screen-left applies brake. Both open palms apply both; gripping the rim or hiding hands releases the corresponding pedal. The middle 12% of the camera image is a neutral zone. Swap sides if desired. Four fingers must be visibly extended; your thumb can support the cardboard from behind.

These are gesture switches with a 120 ms confirmation and 250 ms rise to the adjustable maximum, not pressure-sensitive pedals. Hand inference runs locally on a separate worker using the bundled MediaPipe model; frames are not uploaded. Missing/closed hands release immediately on the next hand result; stale hand data is released within 200 ms (or the configured watchdog timeout if shorter). Lost steering, uncalibrated center, stop/disarm, or camera failure releases pedals.

Connect vJoy in Diagnostics and bind **X = steering, Y = throttle, Z = brake** as three separate axes in your game. Y/Z use their minimum at release and maximum at full press. If an in-game pedal reads backwards, invert that binding. Check both pedals in the simulated dashboard first, then enable real output. Camera-side zones avoid unstable handedness labels with hidden thumbs; crossing hands can swap pedal meaning.

## Continuous tilt pedals (default mode)

In Tuning enable **Camera gas / brake**, leaving **Wheel tilt (continuous)** selected. Open the camera, hold the wheel comfortably upright with two or more markers visible, and **Set current position as center**. This captures both steering zero and neutral pedal tilt. Tip the top edge away from you (toward the camera) for gas; tip it toward you for brake. Upright releases both. Full pedal starts at 22 degrees from the saved neutral, with a +/-5 degree dead zone and 100 ms smoothing. All three values refer to the camera's estimate, not a calibrated physical inclinometer. Dead zone and full tilt are adjustable; Reverse direction swaps gas/brake.

The plane normal defines pitch, so steering rotation does not mathematically change pedal direction. Two visible markers are required for pedals even though steering can continue with one. Lost/uncertain steering or insufficient markers releases both immediately; neutral tilt remains saved through reacquisition. Turning off pedals or changing mode disarms output. Tilt cannot command gas and brake simultaneously; choose Open palms for that combination. Verify live behavior: ordinary wrist movement, lens estimation, flexible cardboard, and near-frontal pose ambiguity can affect pitch accuracy.
