# Game telemetry for the rev lights - research (Step B, 2026-11-15)

Goal: live engine RPM (and the rev limit / shift point) from each game, to light the wheel's rev LEDs.
Confidence: **A** = read from a primary or two agreeing sources, **B** = one secondary source / derived, **C** = unconfirmed.
Official pages for EA (F1) and Forza block automated reads (HTTP 403); their formats below come from open-source parsers.

| Game | How | RPM | Max / shift point | Confidence |
|---|---|---|---|---|
| F1 25 (F1 24 older) | UDP, default port 20777, 60 Hz, 127.0.0.1 | Car Telemetry packet (id 6): `m_engineRPM` u16, `m_revLightsPercent` u8, `m_revLightsBitValue` u16 | Car Status packet (id 7): `m_maxRPM`, `m_idleRPM` u16 | B (two parsers agree; EA spec unread) |
| Forza Horizon 4/5/6, Motorsport | UDP "Data Out" (HUD and Gameplay), user picks IP/port | Sled block starts the packet: `IsRaceOn` s32 @0, `EngineMaxRpm` f32 @8, `EngineIdleRpm` f32 @12, `CurrentEngineRpm` f32 @16 | `EngineMaxRpm` | B (offsets derived; these come BEFORE the Horizon 12-byte extras, so they should not shift) |
| BeamNG.drive | UDP OutGauge (Options > Other > Protocols) | `rpm` f32 @16 of a 92/96-byte packet; DL_SHIFT bit in `showLights` @44 | none in the packet | A for layout (official docs), C for "is it real rpm" |
| Assetto Corsa Competizione | Shared memory `acpmf_physics`/`acpmf_static` | `rpms` i32 @20 of physics | static `maxRpm` i32 (~@412, derived) | B |
| Assetto Corsa (original) | Shared memory (same layout prefix) or UDP 9996 handshake | `rpms` / UDP `engineRPM` f32 | static `maxRpm` (shared memory only) | B, file names C |
| iRacing | Shared memory `Local\IRSDKMemMapFileName` (header, var headers, 3 buffers) | variable `RPM` f32 | session YAML `DriverInfo`: `DriverCarSLFirstRPM`, `SLShiftRPM`, `SLLastRPM`, `SLBlinkRPM`, `DriverCarRedLine`. `ShiftIndicatorPct` is deprecated | B (pyirsdk; iRacing's own header unread) |
| Le Mans Ultimate | Game-native shared memory `LMU_Data` (needs Settings > Gameplay > Enable Plugins, restart); older route: rF2 Shared Memory Map plugin | rF2 layout: `mEngineRPM` double | `mEngineMaxRPM` double | **C**: LMU_Data layout and mapping name not found; rF2 layout is known but not proven for LMU |

Open points: F1 24 header is 24 bytes (one parser comment) vs 29 for 2025; Forza FH4 length 324 vs derived 323; Forza loopback
(127.0.0.1) works for FM2023/Steam but Microsoft Store builds may need a loopback exemption; ACC Broadcasting API RPM unknown
(shared memory is the right source); BeamNG gives no max rpm (learn the peak, or use the DL_SHIFT light); iRacing SDK terms unconfirmed.

## Design that follows from this
One small adapter per game, all producing the same thing: `{rpm, max_rpm, idle_rpm, shift_fraction?, valid}`.
The rev LEDs light from ~70% of the range to the limiter unless the game says better (F1 `revLightsPercent`, iRacing shift RPMs,
BeamNG DL_SHIFT). Adapters run on a background thread; nothing here blocks the headset loop.
Every adapter gets a probe first (prints what it reads from the real game) so a layout is proven on a real machine before it is trusted.
