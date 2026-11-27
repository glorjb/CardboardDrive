# Implementation research and compatibility

Checked 2026-11-26. Upstream statements identify an integration route; they do not prove this application has been tested with a physical webcam, a specific Windows build, or a particular game.

## ArUco and pose

[OpenCV's current ArUco tutorial](https://docs.opencv.org/4.x/d5/dae/tutorial_aruco_detection.html) describes `ArucoDetector`, `DetectorParameters`, predefined dictionaries, and `generateImageMarker`. [Board documentation](https://docs.opencv.org/4.x/d4/db2/classcv_1_1aruco_1_1Board.html) and [calib3d](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) describe shared board/image correspondences and `solvePnP`. The installed validated runtime uses the contemporary Python API and is recorded in requirements-lock.txt; tests check the actual installed behavior.

This implementation defines every corner in one explicit coordinate system (X right, Y down, Z away from camera at neutral), with known ID positions and identical printed orientations. Planar IPPE fits all decoded markers first, then bounded whole-marker subsets when geometry or confidence fails. RANSAC helps select marker consensus; aggregate square errors replace the earlier brittle requirement for four separate inlier mask bits. LM refines the selected pose. A CLAHE-normalized retry with more adaptive threshold windows recovers additional dictionary-verified codes. Positive depth, tilt, pixel size, and reprojection error still gate output. Camera-Z twist is extracted from the rotation matrix with `atan2(R10-R01, R00+R11)`, the polar in-plane rotation. For a pure XY tilt followed by wheel rotation this removes foreshortening exactly; arbitrary 3D hand motion still defines steering relative to the camera and can introduce pose uncertainty. Known lens calibration improves accuracy; a focal-length approximation is clearly identified otherwise.

## Smoothing and lost tracking

The angle filter implements the [1 Euro filter described by Casiez, Roussel and Vogel](https://gery.casiez.net/1euro/): low-pass the velocity estimate, then increase the angle filter's cutoff with speed. Filtering operates after unwrapping and before output mapping, with 80 ms as the initial stationary time constant and a degree-based speed coefficient of 0.04. This is an independent implementation of the published algorithm. Tests cover alternating noise, rapid ramps, unwrapped boundary crossing, zero-filter bypass, and immediate neutral on invalid input.

Reacquisition enumerates angle differences `wrapped_delta + 360*k` within the elapsed-time/maximum-speed bound. One candidate resumes automatically; several candidates require explicit turn confirmation while retaining the original center reference. If no candidate fits the speed bound, the observation is rejected as a pose outlier. Center calibration is never cleared automatically by a tracking dropout.

## Driver choice

[njz3/vJoy](https://github.com/njz3/vJoy) points Windows 10/11 users to [BrunnerInnovation/vJoy 2.2.2.0](https://github.com/BrunnerInnovation/vJoy/releases/tag/v2.2.2.0). The latter states that its EV-signed driver went through Microsoft attestation. The maintainer also states limited ongoing maintenance resources. This application therefore uses the signed build as the first DirectInput route, checks availability at runtime, and does not assert universal compatibility with all Windows 11 updates. Its direct ctypes adapter follows the [vJoy SDK header](https://github.com/BrunnerInnovation/vJoy/blob/master/SDK/inc/vjoyinterface.h), including explicit `__cdecl` function signatures and logical-axis bounds.

The [ViGEmBus end-of-life statement](https://docs.nefarius.at/projects/ViGEm/End-of-Life/) says the driver and client libraries are retired and receive no further updates. An XInput backend is therefore deferred rather than silently installing a retired kernel dependency. The controller boundary supports a later backend once a suitable maintained route is established.

## Game investigation

| Game | Upstream evidence / proposed route | This application's validation |
| --- | --- | --- |
| BeamNG.drive | [Official steering setup](https://docs.beamng.com/support/hardware/steering_wheel_setup/) supports PC controllers and manual steering-axis configuration; prioritize vJoy X axis with Direct filtering. | Preset and guide provided. Physical-camera/game driving test pending. |
| Euro Truck Simulator 2 | [SCS input configuration](https://eurotrucksimulator2.com/input_config.php) documents joystick devices and analog steering values. vJoy axis is a reasonable route. | Not tested. Manual assignment required. |
| American Truck Simulator | [SCS controller update](https://blog.scssoft.com/2024/09/151-update-new-controller-config.html) discusses the shared ETS2/ATS controller configuration. DirectInput axis setup is a candidate, not an app compatibility guarantee. | Not tested. |
| Assetto Corsa | Wheel/manual axis configuration is the proposed route. No CardboardDrive-specific verification established from an authoritative source during this build. | Unverified; do not claim support. |
| Assetto Corsa Competizione | [505 Games](https://support.505games.com/support/solutions/articles/150000147224-which-controllers-and-steering-wheels-is-assetto-corsa-competizione-compatible-with-) states that Windows DirectInput controllers can be used, with device-specific support caveats. | Not tested with this app. |
| Forza Horizon 5 | [Official supported-device list](https://support.forza.net/hc/en-us/articles/4409263414547-FH5-Supported-Wheels-and-Devices) lists specific wheel families; it does not establish vJoy support. XInput may be needed, but this build does not provide it. | Unverified; no compatibility claim. |
| Other DirectInput/XInput games | DirectInput games may accept the vJoy X axis; XInput-only games need a different output backend. | Test Windows axis recognition, then individual game bindings. |

## Validation boundary

Automated projection tests cover clockwise/counterclockwise multi-turn unwrapping, known-pose tilt up to approximately 53 degrees, four/two/one visible markers, and rendered-marker detection with mild blur/dimming. They are deterministic geometry/integration checks, not a claim of blur immunity. Loss, ambiguity, native-axis mapping, and a separate output watchdog are tested without installing a driver. The final verification report records actual environment/driver findings separately.


## Local palm pedals

MediaPipe Hand Landmarker official Python API and model documentation: https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python . Uses VIDEO mode, two hands, a bundled float16 v1 model, and independent four-finger geometry/temporal confirmation. Camera-side zones are intentional: anatomical handedness labels were unstable on the supplied hidden-thumb poses. Model provenance and SHA256 are in cardboarddrive/assets/README.md. No images are uploaded.
