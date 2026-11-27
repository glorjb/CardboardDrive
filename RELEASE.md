# CardboardDrive first release

## Definition

| Item | Decision |
| - | - |
| Version | 0.1.2, **portable Windows beta** (public beta). Source install is the fallback. If hardware testing leads to code changes, bump the version before tagging. |
| Tested game | BeamNG.drive (not yet driven; see checklist) |
| Pedal modes | Wheel tilt (continuous, default) and Open palms. Each must pass its own in-game check before it is listed as supported. If one fails, ship without it and say so. |
| Windows | Windows 11 x64. Developed and checked only on Windows 11 Home build 26200. Windows 10 x64 is untested. |
| Requirements | Webcam; four printed ArUco markers (IDs 0–3, 4x4 dictionary, printables in `output/markers/`) on a flat cardboard disc; signed vJoy 2.2.2.0 installed separately, device 1 with X/Y/Z axes. |
| Without hardware | `Launch Demo.cmd` / `--demo` runs the optical demo with the simulated output backend. No driver or wheel needed; it cannot control games. |
| Code license | MIT (`LICENSE`) |

### Bundled or required third-party parts

| Part | In release? | Terms | Status |
| - | - | - | - |
| MediaPipe Hand Landmarker model (`cardboarddrive/assets/hand_landmarker.task`) | Bundled | Apache-2.0, as stated in Google's model card (linked in `cardboarddrive/assets/README.md`). The card's out-of-scope uses include surveillance and identity recognition. | Confirmed 2026-11-27. SHA-256 matches the bundled file |
| vJoy 2.2.2.0 driver | **Not bundled.** Users download it from the BrunnerInnovation release page linked in `docs/SETUP.md`. | Upstream terms | Not redistributed. The local installer copy is kept in `.private/vendor-installers/`, outside the repo |
| Qt / PySide6 | Bundled in the portable folder as separate DLLs | LGPLv3 | Notice and source links in `THIRD_PARTY_NOTICES.txt` |
| OpenCV, NumPy, Pillow, ReportLab, MediaPipe runtime and their dependencies (27 packages) | Bundled in the portable folder | Apache-2.0 / BSD / MIT-CMU / BSD / Apache-2.0 and others | `tools/third_party_notices.py` writes `THIRD_PARTY_NOTICES.txt` into each build |
| Printable markers, profiles, docs | Bundled | Project files, MIT | OK |

### Known limits

- No force feedback.
- No XInput backend. Output is vJoy (DirectInput) only, so games that need XInput (for example Forza) are not supported.
- vJoy DirectInput compatibility depends on the game and its configuration. Only the game named above is a release target.
- Palm pedals are on/off gestures with a ramp, not pressure-sensitive. Tilt pedals use the camera's pitch estimate, not a measured angle.
- Tracking needs a rigid, flat board, decent light and at least one fully visible marker (two for pedals). Full turns made while all markers are hidden cannot be recovered.
- A forced process kill or system crash cannot guarantee the vJoy axes are neutralized.
- The executable is unsigned. The whole portable folder (`_internal`) is required.

## Release checklist

Status as of 2026-11-27. Nothing below is marked done unless it was run on the release build. Hardware items need Umut to run them and confirm.

**Version**
- [x] Rebuilt the portable folder from the cleaned source (2026-11-27, `Build.ps1`)
- [x] Candidate zips built from commit ce177ab (2026-11-27), checksums in `dist/SHA256SUMS.txt`:
  - `CardboardDrive-Windows-x64.zip` (139.1 MiB): `3532cfb7b323affb0468e2becc86d53df79aadf864cd4ffb173fd0b87fe73529`
  - `CardboardDrive-source.zip` (5.7 MiB): `c4bf4b40332a4fae93750bbab721b409b9063e4a90eb8a2e42b770c050da9942`
- [ ] Tag `v0.1.2` (or the bumped version) only after the hardware checks pass on this build. Rebuild and re-record checksums if anything changes
- [ ] Docs changed after the candidate build (`docs/TROUBLESHOOTING.md` wording, new `docs/HARDWARE_TESTS.md`); app code is unchanged. Rebuild before tagging so the portable docs match
- [x] Previous build and zips kept in `dist/rollback-2026-11-26/`

**Passing checks**
- [x] Automated suite: 172 passed (2026-11-27, Python 3.11.9, Windows 11 Home 26200, source tree)
- [x] Automated suite during the rebuild: 172 passed
- [x] Packaged-build smoke test (`tools/smoke_frozen.py`, offscreen, simulated output): bundled hand model loads, demo tracking and controller watchdog run, saved settings load. This does not use a webcam, vJoy or a game.
- [ ] Automated suite on the tagged release commit
- [x] Credential scan before the first commit (2026-11-27: no keys, tokens or private keys found; local repo started at commit 1da166f, no earlier history)

**Hardware checks (still to do, on the packaged build; steps and pass conditions in `docs/HARDWARE_TESTS.md`)**
- [ ] Real printed markers detected and tracked on the physical wheel
- [ ] Centering: set center, wheel at rest reads 0
- [ ] Range: full left and right locks map to full axis travel in Windows game controllers and in BeamNG.drive
- [ ] Occlusion: covering markers by hand keeps or recovers tracking as documented
- [ ] Camera unplug during a session: output neutralizes, app recovers or reports clearly
- [ ] Stale-input neutralization: steering and pedals return to neutral when tracking stops
- [ ] Tilt pedals: gas and brake work in BeamNG.drive
- [ ] Open-palm pedals: gas and brake work in BeamNG.drive
- [ ] Steering in BeamNG.drive: a few minutes of driving, direction correct and usable
- [ ] Normal exit: axes centered and vJoy released
- [ ] Packaged launch on a clean Windows user account (no Python, no dev environment)

**Remaining issues**
- [x] MediaPipe model terms confirmed; third-party notices added to the build
- [x] `docs/VALIDATION.md` 0.1.1 "no pedal output" line marked as 0.1.1-only
- [x] `py-spy` added to `requirements-dev.txt` for `tools/smoke_frozen.py`
- [x] Public repository created and main pushed: https://github.com/glorjb/CardboardDrive (2026-11-27). No release or tag yet

**Download**
- [ ] Portable zip attached to a GitHub release, with checksums (ask before publishing)

**Approved description**
- [ ] Umut approves the description below (draft, 2026-11-27). Fill the evidence line from the hardware results; do not use it before then.

> **CardboardDrive** turns a cardboard disc with four printed markers into an analog steering wheel for Windows games.
>
> A webcam tracks the markers. The app works out how far the wheel is turned and sends that as a steering axis through the vJoy virtual controller. Tipping the wheel forward or back can work the gas and brake, or you can use open-palm gestures instead. Everything runs locally; camera frames are not saved or uploaded.
>
> Tested: [fill in after hardware checks — BeamNG.drive, webcam model, Windows build, which pedal modes passed].
>
> Limits: needs Windows, a webcam, printed markers and the separately installed vJoy driver. No force feedback and no XInput, so games that only accept Xbox-style controllers will not see it. Other DirectInput games may work but are untested. Portable beta, unsigned.

**Media**
- [ ] Not started. Video work begins after the build passes the hardware checks.

## Source tree notes

- `.gitignore` covers environments, caches, build output, release zips, `tmp/`, logs, recordings, `.private/` and local editor/env files.
- Personal reference photos were moved from `.codex-attachments/` to `.private/reference-photos/` (ignored, not deleted).
- Sample configuration: `profiles/BeamNG.drive.json` (default printable layout) and `profiles/Mounted wheel.json` (the developer's 32 mm / 71 mm wheel). The only environment setting is the optional `CARDBOARDDRIVE_VJOY_DLL`.
- Machine-specific wording ("saved on this machine", "your reported size") was removed from `README.md` and `docs/SETUP.md`. `tools/package.py` now takes the version from the package instead of a hard-coded path.
