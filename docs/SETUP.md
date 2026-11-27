# Windows setup

## Application

Close the old app, then open `Launch DriveBoard.cmd` or `dist/0.1.3/DriveBoard/DriveBoard.exe`. The launcher prefers version 0.1.3. To install source dependencies, open `Install.cmd`. No administrator rights are needed for Python package installation into the project environment. Source dependencies are NumPy, OpenCV contrib, PySide6, ReportLab, Pillow, and MediaPipe. Do not install both opencv-python and opencv-contrib-python into the same environment.

Start with **Launch Demo.cmd** if the markers are not printed yet. Set center, enable simulated output, drag the slider, try automatic sweep, and hide three markers. Every displayed result comes from actual detection on synthetic camera frames. The app blocks enabling vJoy with the synthetic source.

## vJoy (separate, explicit driver installation)

Research identified [BrunnerInnovation vJoy 2.2.2.0](https://github.com/BrunnerInnovation/vJoy/releases/tag/v2.2.2.0) as the signed Windows 10/11 build referenced by the njz3 fork. That release states Microsoft attestation signing; this is not a guarantee for every Windows build or security policy. The release maintainer states that ongoing maintenance resources are limited. Do not use old unsigned or test-signed builds, disable Secure Boot, or turn off Memory Integrity to make a driver work.

Download `vJoySetup_v2.2.2.0_Win10_Win11.exe` from that release page. DriveBoard does not include or redistribute it. When the developer checked it, its Authenticode signature was valid and identified **Brunner Elektronik AG**, with this SHA-256:

```
EF569A3105CD301B89580F18F60C66B339E95296ACF2C0DFCAF4B4BBF8AB68FE
```

1. Run the official signed installer deliberately and accept the Windows administrator prompt. Reboot if requested. Do not change security settings if Windows blocks it; export diagnostics instead.
2. Open **Configure vJoy**. Configure device **1** with **X, Y, and Z axes** enabled for steering, gas, and brake. Y/Z are optional when palm pedals are disabled. Disable force feedback for this use.
3. In DriveBoard **Diagnostics**, select **vJoy / DirectInput**, device 1, and **Connect backend**. A busy device is owned by another feeder; close that feeder before reconnecting.
4. Open the real webcam, calibrate center, enable output, and open **Windows game controllers**. Select vJoy, Properties, and confirm smooth proportional X movement and a centered axis when stopped.
5. Bind this analog axis in the game. Do not use left/right keyboard bindings for steering.

The application looks for the x64 `vJoyInterface.dll` under `C:/Program Files/vJoy/x64` and `C:/Program Files/vJoy`. For a custom installation, set the process/user environment variable `DRIVEBOARD_VJOY_DLL` (or the older `CARDBOARDDRIVE_VJOY_DLL`) to the absolute path of your trusted x64 SDK DLL. The app uses the driver already installed on the machine. It never downloads, installs, updates, or enables drivers itself.

## Print and attach

Use the 57/58 mm thermal PDF at 100%, or individual PNGs through your printer's app. Paper width includes non-printable edges; the default marker and margins fit inside 53 mm. Do not crop away the white border, add dithering, smooth edges, or use fit-to-page. The generator rounds cell sizes to whole printer dots and records the resulting physical size in `layout.json`. Measure the black square and use that measurement in Marker Studio for the best pose accuracy.

Cardboard photographs alone do not establish diameter. Measure it, then choose a center radius that keeps all marker corners and margins inside the disc. All marker centers must sit on the four cardinal axes at that radius. All four marker tops remain parallel in the neutral position. The guide is a schematic, not an actual-size cutting template. Use tape behind the paper; shiny tape over black cells can cause reflections. There is no direct printer or Bluetooth integration; print through your printer's own app.

The default layout assumes a disc about 250 mm wide. Marker centers are 55 mm from the center, toward the middle rather than near your fingers. This leaves about 47 mm between the marker white border and the rim along the left/right grip axes. An irregular outline is fine: the tracker does not detect the cardboard boundary. Choose a usable center and measure all marker positions from it. Your hand can temporarily cover a sticker; the tracker can continue from any other fully visible marker. Keep two or more visible where possible. Do not move one sticker arbitrarily inward: the four positions must match the configured shared radius. On a paper-covered wheel, flatten creases and the seam under each marker or use a small flat backing so the printed code stays planar. A fifth center sticker is unnecessary for the implemented four-ID layout.

## Camera and calibration

Place the laptop so the webcam sees the full marked side, ideally near perpendicular. Use diffuse front lighting. Hold the cardboard at a distance where each black square is at least 28 pixels wide. Start with total range 270 or 540 degrees, linear response, 1.5% deadzone, and adaptive smoothing at 80 ms. Try 100-120 ms for less jitter. Capture now requests 1280 x 720, MJPEG, 30 FPS where the webcam supports it; an existing lens calibration preserves its original resolution/aspect ratio. Diagnostics reports the actual captured dimensions. Webcam exposure can create much more delay than software processing; add light before increasing smoothing.

The optional lens workflow exports a 10 x 7 square checkerboard PNG. Print it flat on A4 without stretching or display it on a flat screen the webcam can see. Capture at least 12 varied positions, distances, and tilt angles with all 9 x 6 inner corners visible. Solve and save. The model is keyed by camera index/backend; resolution changes scale the focal lengths only when aspect ratio matches. Recalibrate after changing cameras, crop mode, or aspect ratio. Existing saved lens models are loaded when opening that camera. Reset samples clears the collection, not the saved lens model.

Calibration wizard: show all four markers, center, turn continuously to left lock, turn continuously through center to right lock, check a positive right turn, then hold still for three seconds. Brief tracking gaps preserve center and reacquire automatically when there is one plausible rotation. With default auto-confirm, an ambiguous turn resumes at the nearest equivalent after three valid observations. This assumes under 180 degrees of hidden motion. Disable auto-confirm for manual confirmation; if the count is wrong, return physically to neutral and set center. Clear center removes the reference manually. The stability test measures raw angles so filtering cannot conceal unstable tracking.

Example: the developer's mounted wheel uses 32 mm black squares with centers 71 mm from the wheel center (55 mm to the inner black edge plus half the 32 mm square). That layout is supplied as `profiles/Mounted wheel.json`; measure your own wheel instead of assuming it. Applied layout and tuning persist automatically across application restarts; a new camera session still starts with output disarmed and needs a fresh center.


## Hands-free pedals

Wheel tilt is the default mode. In Tuning enable **Camera gas / brake**, then set center while holding a comfortable upright pose with at least two markers visible. Tip the top away for gas, toward you for brake, and return to the saved neutral to release both. Adjust the tilt neutral zone and full-pedal angle in Tuning. Enable output after centering. Bind vJoy Y to throttle and Z to brake separately in the game; check inversion so neutral reads 0%. There is no keyboard emulation.

For optional **Open palms** mode, mirror preview on: open screen-right palm for gas, screen-left for brake, both for both, grip for neither. Keep each hand on its side and fingers visible; hidden thumbs are okay. Both modes use the same Y/Z bindings.
