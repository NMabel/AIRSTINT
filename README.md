<p align="center">
  <img src="assets/branding/airstint/app-icon.png" alt="AIRSTINT icon" width="120">
</p>

<h1 align="center">AIRSTINT</h1>

<p align="center"><em>Your hands are the wheel.</em></p>

<p align="center">
  <a href="https://github.com/NMabel/AIRSTINT/releases/tag/v0.9.1"><img src="https://img.shields.io/badge/status-beta-E8A838?style=for-the-badge" alt="Status: beta"></a>
  <a href="#compatibility-and-current-limits"><img src="https://img.shields.io/badge/platform-Windows-0078D4?style=for-the-badge" alt="Platform: Windows"></a>
  <a href="#compatibility-and-current-limits"><img src="https://img.shields.io/badge/VR-SteamVR-536A7B?style=for-the-badge" alt="VR: SteamVR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-238636?style=for-the-badge" alt="License: GPL-3.0"></a>
  <a href="https://github.com/NMabel/AIRSTINT/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/NMabel/AIRSTINT/ci.yml?branch=main&amp;style=for-the-badge&amp;label=tests" alt="Public CI test status"></a>
  <a href="https://ko-fi.com/nmabel"><img src="https://img.shields.io/badge/Ko--fi-support-AF5060?style=for-the-badge" alt="Support AIRSTINT on Ko-fi"></a>
</p>

<p align="center">
  Turn your VR controllers into a virtual racing wheel.<br>
  Reach out, take the wheel, and drive with your hands in SteamVR.
</p>

<p align="center">
  <a href="https://github.com/NMabel/AIRSTINT/releases/tag/v0.9.1"><strong>Download the beta</strong></a>
  &nbsp; · &nbsp; <a href="#getting-started">Getting started</a>
  &nbsp; · &nbsp; <a href="https://github.com/NMabel/AIRSTINT/issues">Get help or report an issue</a>
</p>

> **Beta · Windows 10/11 · SteamVR**<br>
> Tested with Valve Index controllers and a full F1 2013 drive. Other controllers and games need more testing.

<!-- DEMO PLACEHOLDER: Replace this block with a real video or GIF when available.
     A short clip could show the player's hands, the virtual wheel, and the game together. -->
> **Demo video coming soon**<br>
> A short look at steering with AIRSTINT will go here.

<p align="center">
  <img src="docs/screenshots/drive.png" alt="AIRSTINT Drive page showing wheel and pedal input" width="860">
</p>

## Drive with your hands

AIRSTINT places a virtual wheel in front of you in SteamVR. Hold your controllers as though you were holding a wheel, squeeze the grips and turn your hands to steer. The controller triggers act as throttle and brake.

The app can present your input to a game as a **virtual DirectInput wheel** or an **optional Xbox controller**. It is designed for racing games that accept those inputs; compatibility varies by game.

## Getting started

1. **Download** the [v0.9.1 beta ZIP](https://github.com/NMabel/AIRSTINT/releases/tag/v0.9.1) and extract it to a folder you can write to, such as `C:\Games\AIRSTINT`.
2. **Choose your output.** For a virtual wheel, run `Install-AIRSTINT-Wheel.cmd` once and approve the Windows prompt. The optional Xbox controller output uses ViGEmBus instead.
3. **Start SteamVR**, turn on your controllers and open `AIRSTINT.exe`. Follow the setup walkthrough and use **Recenter** to place the wheel.
4. **Check the controls** in Windows (`joy.cpl`) and select the appropriate wheel or controller input in your game.

For the full setup, SteamVR binding instructions and troubleshooting, see the [operating guide](docs/OPERATIONS.md).

> The executable is currently unsigned, so Windows SmartScreen may display a warning. You can compare the ZIP's SHA-256 with the checksum on the [release page](https://github.com/NMabel/AIRSTINT/releases/tag/v0.9.1).

## What you can do

| | |
|---|---|
| **Steer naturally** | Place and resize the virtual wheel, then tune steering range, dead zone, smoothing and how the wheel responds. |
| **Make it yours** | Use the built-in wheel or load your own `.glb` or `.obj` wheel model. |
| **Map your controls** | Assign controller inputs to wheel buttons, gears and other functions; save and switch profiles. |
| **Stay in VR** | Open the SteamVR dashboard panel to reach the same settings as the desktop app. |
| **Feel the road** | Use supported game force-feedback input to drive controller vibration, with adjustable strength. |

<p align="center">
  <img src="docs/screenshots/wheel.png" alt="Wheel setup page" width="760"><br>
  <em>Choose, position and configure your wheel.</em>
</p>

<p align="center">
  <img src="docs/screenshots/buttons.png" alt="Controller input assignment page" width="760"><br>
  <em>Assign controller inputs to wheel controls.</em>
</p>

## Compatibility and current limits

| Area | Current status |
|---|---|
| **Platform** | Windows 10 or 11, 64-bit, with SteamVR. |
| **Controllers** | Valve Index controllers have been tested. Other controllers may be bound through SteamVR, but have not been tested. Controller artwork and some finger features are Index-specific today. |
| **Games** | A full F1 2013 drive has been completed using the virtual wheel. Other games have not yet been verified. |
| **Outputs** | DirectInput virtual wheel through the AIRSTINT Wheel Service; optional Xbox controller output through ViGEmBus. The ViGEmBus project has been retired. |
| **Release status** | v0.9.1 is a beta. Expect rough edges and check the release notes for known limitations. |

The in-headset dashboard has been checked with real controllers for orientation, laser interaction and resizing. Broader compatibility testing is still needed.

Tried a different game or controller? Your results—whether it works, partly works or doesn't work—would help improve support. [Share a report](https://github.com/NMabel/AIRSTINT/issues/new/choose).

## Need help?

- Read the [operating guide](docs/OPERATIONS.md) for setup and troubleshooting.
- In the app, open **Settings → Something wrong?** to copy diagnostics or prepare an issue. AIRSTINT does not send the report automatically.
- [Open an issue](https://github.com/NMabel/AIRSTINT/issues) for a bug, compatibility result or idea. Please check logs and diagnostics for personal information before sharing them.

## Contributing

Contributions, compatibility reports and feedback are welcome. The [contribution guide](CONTRIBUTING.md) explains how to report issues, run tests and propose changes.

AIRSTINT is licensed under [GPL-3.0](LICENSE); third-party licenses are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

### Build and run from source

```powershell
# Build the standalone executable
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\build.ps1

# Build the release ZIP, wheel service and checksum
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\release.ps1

# Run the desktop app from source
$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = 'true'
pip install -r requirements.txt
python src/launcher.py
```

Building the wheel host and service requires the .NET 10 SDK. The optional Xbox controller output uses [ViGEmBus](https://github.com/nefarius/ViGEmBus), which is retired and no longer updated.

Run the tests with:

```powershell
python -m unittest discover -s tests -t .
```

## Support and credits

AIRSTINT is built by Mabel with Claude (Anthropic) as a coding partner. If you find it useful, [supporting development on Ko-fi](https://ko-fi.com/nmabel) is optional.

Valve, SteamVR and Index are trademarks of Valve Corporation. AIRSTINT is an independent project and is not affiliated with Valve, Logitech or any game publisher. Fonts use the Barlow family under the SIL Open Font License.
