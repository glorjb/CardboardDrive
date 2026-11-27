# Validation report

2026-11-26, version 0.1.1. Windows 11 Home x64, build 26200. Python 3.11.9, OpenCV 4.14.0, PySide6 6.12.0. Exact installed dependencies are in requirements-lock.txt. The webcam/driver/UI hardware checks below were first performed on 0.1.0; the 0.1.1 changes add automated and recorded-frame validation, with live retesting still required.

## Completed

- **131 automated tests pass with a clean process exit.** Coverage includes steering wrap/unwrap across 900 degrees each way, center offsets, response curves, asymmetric calibrated locks, input validation, adaptive filtering, center preservation through brief or long loss, unique versus ambiguous turn recovery, explicit resume, independent watchdog timeout, and simulated/native SDK adapters. The Qt test opens all six pages and exercises actual optical demo detection, centering, output arming/disarming, tuning, profile saving, measured layout persistence, and restoring settings in a new window.
- **63 exact-projection pose cases** cover seven wheel angles, three tilt values, and four/two/one visible markers. Rendered-image cases exercise the real ArUco detector at multiple angles and with three markers hidden. Mild image blur and reduced lighting are also checked. These are synthetic checks, not a physical-wheel accuracy measurement.
- **Eight thermal PDF pages render and decode correctly**, with the expected ID on every page. Two A4 placement guides were rendered and visually reviewed. Both 57 mm and 58 mm paper sets include four machine-readable PNGs, a four-page thermal PDF, a placement-guide PDF, and layout metadata.
- **Native Windows UI inspected** on Dashboard, Tuning, Marker Studio, and Diagnostics. Centering, simulated output enable, and Escape disarm responded. The calibration and profile pages are also exercised in the Qt test.
- **Portable executable launched successfully**, detected all four synthetic ArUco markers, and exported four PNGs plus both PDFs through its actual Marker Studio interface. This checks bundled Qt, OpenCV, Pillow, and ReportLab functionality beyond running the source environment.
- **Physical webcam opened** automatically as camera 0 / DirectShow. Live frame delivery was observed around 21-31 FPS, with approximately 2-4 ms detector/pose processing for the viewed scene. No printed wheel was present in that camera view, so physical-marker accuracy and actual exposure-to-game latency are unmeasured.
- **Signed vJoy 2.2.2.0 installed after explicit user approval.** Authenticode verified Brunner Elektronik AG. Installer exited 0 and logged no reboot required. The native adapter acquired device 1, reported logical X bounds 0-32767, centered it, and relinquished ownership.
- **Real Windows joystick readback confirmed analog output.** Repeated native reports of -0.50, 0.00, +0.50, 0.00 were read through Windows' joystick API as X values 16384, 32767, 49149, 32767 on slot 1. The device was centered and released afterward. This verifies the installed virtual analog output path independently of the simulated sink.

## Version 0.1.1 replay and smoothing checks

The 539-frame user-supplied screen recording was unmirrored and replayed at 640-pixel width, with the measured 32 mm black square and 71 mm marker-center radius. On identical recorded input the original tracker decoded codes on 377 frames and accepted 349 frames. Whole-marker fitting accepted all 377 decoded frames. Adding contrast-normalized recovery decoded and accepted codes on 436 frames. Some remaining frames have no wheel or heavy motion blur. The recording already contains preview overlays and video compression; these counts are a regression comparison, not a live detection probability or physical angle-accuracy measurement.

With 80 ms adaptive smoothing, a deterministic alternating +/-1.5-degree jitter test dropped from 1.5 to 0.294 degrees standard deviation. A 300 deg/s synthetic ramp settled at about 3.41 degrees lag. In a mostly stationary recorded segment (1.7-4.0 seconds), the replayed angle standard deviation dropped from 1.96 to 1.15 degrees. Actual small hand motion and pose noise are mixed in that recording, so this is a stability measurement, not ground-truth accuracy. Invalid-input tests verify that neutral output is not delayed by filtering.

Updated Dashboard, Tuning, and Diagnostics were rendered offscreen and visually inspected. Version 0.1.1 requests a higher webcam resolution where supported, reports actual capture dimensions, distinguishes decoded and pose-used markers, and retains center during loss. Live camera behavior and game driving must be retested with the updated executable.

## Remaining physical acceptance checks

Print at actual size, measure and attach the four markers to your measured cardboard, then verify clockwise/counterclockwise accuracy, calibration, practical tilt/occlusion handling, and comfortable locks with the actual laptop setup. Bind the vJoy axis and drive in BeamNG. None of the listed games is marked as physically tested with this app. Forza/XInput support is deferred. There is no force feedback. (Written for 0.1.1; 0.1.2 adds camera pedal output on vJoy Y/Z, described below.)

The portable executable is unsigned; its full folder is required. Drivers are installed separately and are not bundled inside the executable. The included source, tests, installation/build scripts, dependency files, marker assets, and guides allow rebuilding and inspection.



## Version 0.1.2 auto-resume and palm pedals

172 automated tests pass, including original steering/vision tests plus auto-recovery preserving an arbitrary center and an existing full-turn count; consecutive valid reacquisition; all four palm combinations; debounce, ramp and immediate release; hand-result expiry independently of fresh steering; disarm; reset discarding in-flight inference; unipolar Y/Z bounds; missing pedal axes; and persistence of the new UI settings.

The four supplied 21:39-21:40 screenshots were cropped to their camera view and unmirrored. The actual bundled MediaPipe hand model plus four-finger geometry classified the expected combinations: right open / left grip, right grip / left open, both grip, both open. Ten repeated observations per image settled on the expected states, with about 19-25 ms inference per observation on this machine. This is a small static-photo check, not evidence of a measured live gesture error rate. Model handedness was unstable with thumbs hidden behind the rim, so the implementation deliberately uses separated camera-side zones with a neutral central band.

A read-only SDK check confirms vJoy device 1 has X/Y/Z axes enabled. The new Y/Z values and release behavior are tested against the native API mock; no live pedal commands were sent to a running game. The updated Dashboard and Tuning views were rendered and inspected offscreen. Live palm operation while turning, comfort, false activation rates, and actual in-game pedal binding remain user acceptance checks.

Auto-confirm chooses the nearest turn after three valid observations spanning at least 60 ms. It cannot infer a full turn performed while hidden and assumes under 180 degrees of net hidden rotation. It never creates or replaces the saved center. Manual confirmation remains available by disabling auto-confirm.

Tilt mode adds 25 exact-projection tests across five pitch angles and five steering angles, confirming that signed camera-vertical pitch survives pose fitting independently of steering roll. Additional tests cover neutral calibration, two-marker gating, loss release, proportional response, reversal, and never commanding both pedals. The mode requires live physical validation; pitch cannot be judged against ground truth from the palm screenshots.

The full Runtime was also exercised with rendered camera frames into simulated controller output: neutral calibration, positive tilt to gas, steering rotation at constant tilt, negative tilt to brake, and marker loss releasing all axes. The four supplied palm photos passed through the full camera/pose/hand-worker/output path with expected X/Y/Z behavior; a blank frame released all controls. These replays do not open a webcam or send Windows/game input.
