# AIRSTINT Wheel Service

The Windows service that owns the virtual racing wheel AIRSTINT shows to Windows and games: a DirectInput controller named
**AIRSTINT Wheel Controller** (USB VID 1209, PID 5645). The wheel is built with HIDMaestro by a small helper program, the wheel host
(`host\AirstintWheelHost.exe`, source in `hidmaestro-probe\live-host`), which the service starts and supervises. The wheel is created by the
service so that it can exist without the AIRSTINT window needing administrator rights.

What the wheel looks like to Windows: steering, throttle and brake each on an axis of their own, two thumbstick pairs (X/Y and X/Y rotation),
two POV hats, 32 buttons, and a force feedback (PID) block.

## How it works

1. **Lease.** AIRSTINT (`wheel_service_client.py`) opens the local named pipe `AIRSTINT.Wheel.v1` and sends the byte `1`. The service starts the
   wheel host if none is running, hands the wheel to this app under a fresh random token, and answers with one JSON line:
   `{"ok": true, "protocol": 1, "port": <n>, "token": "<64 hex characters>"}`, or `{"ok": false, "error": "..."}`.
2. **Keeping it.** While the app runs it sends the byte `2` on the pipe once a second. If the service sees no heartbeat for 5 seconds, or the pipe
   closes (the app was closed or crashed), the lease ends and the wheel goes neutral. A newer app that asks for the wheel takes it over; the older
   app's token stops working.
3. **State packets.** The app sends UDP/JSON packets to `127.0.0.1:<port>` carrying the token and the state: `steering` (-1 to 1), `throttle` and
   `brake` (0 to 1), `buttons` (a list of button numbers 1 to 32), `hat` and `hat2` (0 centred, then 1 north clockwise to 8 north-west),
   `left_stick_x/y` and `right_stick_x/y` (-1 to 1), and `healthy`. When `healthy` is false the wheel is sent neutral. The port is chosen by the
   service for each wheel host and is learned from the lease reply; packets with a wrong token are ignored.
4. **Neutral on loss.** If no packet arrives for half a second, the host sends a neutral report, so a frozen or closed app never leaves the
   wheel turned.
5. **Force feedback.** Force feedback commands that games send to the wheel are passed by the host back to the app over the same UDP
   address as `ffb` packets, with a 10 Hz heartbeat, and the app turns them into wheel forces and controller vibration.
6. **Removal.** When the lease ends the wheel is kept for 15 seconds (an app that restarts in that time gets the same wheel). If nobody has
   asked for it by then, the service removes the wheel. The wheel is also removed when the service stops. If a game that had the wheel open is
   still running, Windows may keep the removed device alive; the next start can then wait up to about 40 seconds for it, and the game may need a
   restart.

## Install and uninstall

Both need administrator rights.

- **Install:** run `Install-AIRSTINT-Wheel.cmd` in the AIRSTINT folder (next to the `wheel-service` folder). It asks Windows for permission
  (UAC), reads your Windows account SID, and runs `wheel-service\Install-Service.ps1 -AllowedUserSid <your SID>`. Running that script from an
  elevated PowerShell does the same.
- The installer checks every file against the SHA-256 hashes in `package-manifest.json`, copies them to `C:\Program Files\AIRSTINT Wheel
  Service`, writes the allowed account to `allowed-user.sid` there, registers the Windows service `AirstintWheelService` (display name
  *AIRSTINT Wheel Service*, start type Automatic) and starts it. It also lets that one account start, stop and query the service without a UAC
  prompt. Running it again updates the installation; the wheel is recreated once, so a game that was open should be restarted.
- **Uninstall:** run `wheel-service\Uninstall-Service.ps1` from an elevated PowerShell. It stops and deletes the service and removes the
  `AIRSTINT Wheel Service` folder under Program Files. The shared HIDMaestro driver package is left in place.
- Logs are written to the `data` folder inside the installation (`service.log`, `host.log`).

## Security model

- The service lives in Program Files so that ordinary programs cannot replace it. The wheel host it launches is always
  `host\AirstintWheelHost.exe` beside the service executable, and clients never send paths, commands, ports or driver settings.
- The installation folder grants write access only to SYSTEM and Administrators (ordinary users can read and run). The installer and uninstaller
  refuse a folder that contains an untrusted owner, a link (reparse point) or write access for anyone else.
- The control pipe `ProtectedPrefix\Administrators\AIRSTINT.Wheel.v1` is created by the service with an access list that allows only SYSTEM and
  the one Windows account written to `allowed-user.sid`, and explicitly denies network logons. If `allowed-user.sid` is missing or invalid, the
  service does not start rather than opening the pipe to everyone.
- The UDP port is bound to the loopback address only. Each packet needs the 64-character token the service handed to the current owner; the
  service keeps its own secret, known only to the service and the host, for handing the wheel to a new owner or stopping the host.
- Only one app owns the wheel at a time, and a lease that ends neutralises it.

## Troubleshooting

- **"AIRSTINT Wheel Service is unavailable":** the service is not installed or not running. Run `Install-AIRSTINT-Wheel.cmd`, or start
  *AIRSTINT Wheel Service* in Windows Services.
- **The wheel does not appear in Game Controllers (joy.cpl):** AIRSTINT only asks for it when you start the controls, and the game output
  must be Wheel or Both (Settings, Game output). Check `data\service.log` and `data\host.log` in the installation folder.
- **"The previous AIRSTINT wheel is still open in another program":** close the Game Controllers window and the game that had the wheel, then
  start the controls again.
- **A game still shows an old wheel name:** Windows remembers earlier device names; remove the stale entry in Device Manager.
- **A game was open during an update:** restart the game once, because the wheel is recreated when the service is installed again.
