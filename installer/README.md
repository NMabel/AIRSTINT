# AIRSTINT installer (Inno Setup)

`AIRSTINT.iss` packages the release folder made by `scripts\build\release.ps1` into `AIRSTINT-Setup-<version>.exe`.

## What it does

- Installs per user to `%LOCALAPPDATA%\Programs\AIRSTINT` (no admin needed for the app). Data stays beside the exe, as in the zip.
- Shows the GPL-3.0 licence page from `LICENSE`.
- Start menu entry, optional desktop icon.
- Optional checkbox "Install the AIRSTINT Wheel Service". It runs `Install-AIRSTINT-Wheel.cmd`, which asks for admin (UAC) itself.
- Uninstall runs `wheel-service\Uninstall-Service.ps1` (elevated) when the folder has it. It does not delete the data folder.

## Compile

1. Install Inno Setup 6 (https://jrsoftware.org/isinfo.php).
2. Build the release folder first: `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\release.ps1`. This creates `.build\release\AIRSTINT-<version>\`.
3. Compile from the project folder:

```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" .\installer\AIRSTINT.iss
```

The setup is written to `.build\installer\AIRSTINT-Setup-0.9.1.exe`.

To use another release folder or version, pass defines:

```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=0.9.1 /DReleaseDir="C:\path\to\AIRSTINT-0.9.1" .\installer\AIRSTINT.iss
```

## Notes

- `AppId` is a fixed GUID. Do not change it, or upgrades will not replace the old install.
- `AppVersion` is set in the script (0.9.1). `src\launcher.py` `VERSION` and the release folder name come from that file, so keep them in step.
- Code signing is skipped for now, so the setup is unsigned. See `docs/dev/SIGNING.md`.
