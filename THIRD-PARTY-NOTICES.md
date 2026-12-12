# Third-party components

AIRSTINT is licensed under the GNU General Public License v3.0 (GPL-3.0, see `LICENSE`). It uses or ships the following components, all under GPL-compatible licences. Check each project's own licence text for the full terms.

| Component | Used for | Licence |
| --- | --- | --- |
| [HIDMaestro](https://github.com/hifihedgehog/HIDMaestro) | Creates the virtual DirectInput racing wheel (wheel host and service) | MIT. Its DLL also embeds usbip-win2 (BSD-2-Clause) and a descriptor layout from DsHidMini (BSD-3-Clause); see HIDMaestro's own `THIRD-PARTY-NOTICES.txt` |
| [three.js](https://threejs.org) (`web/vendor`: `three.min.js` and the GLTFLoader, OrbitControls and RoomEnvironment add-ons) | 3D wheel view in the desktop window | MIT |
| [Barlow](https://github.com/jpt/barlow) fonts (`assets/fonts`) | Interface typeface | SIL Open Font License 1.1 (`assets/fonts/OFL.txt`) |
| [openvr](https://github.com/cmbruns/pyopenvr) (pyopenvr) / Valve OpenVR | SteamVR input and overlays | BSD-3-Clause (OpenVR: BSD-3-Clause) |
| [vgamepad](https://github.com/yannbouteiller/vgamepad) (includes the ViGEmClient library) | Optional virtual Xbox pad | MIT |
| [ViGEmBus](https://github.com/nefarius/ViGEmBus) | Driver behind the optional Xbox pad; AIRSTINT never installs it (its installer comes inside the vgamepad package but is not run); retired by its author | BSD-3-Clause |
| [Pillow](https://python-pillow.org) | Image drawing | MIT-CMU (HPND) |
| [moderngl](https://github.com/moderngl/moderngl) and glcontext | GPU drawing | MIT |
| [pywebview](https://pywebview.flowrl.com) | The desktop window (Edge WebView2) | BSD-3-Clause |
| pythonnet, clr_loader, bottle, proxy_tools (installed with pywebview) | Windows window hosting | MIT |
| typing_extensions, cffi, pycparser (installed with pywebview) | Python support libraries | PSF-2.0, MIT-0, BSD-3-Clause |
| [PyInstaller](https://pyinstaller.org) | Packaging the exe | GPL-2.0-or-later with a special exception that allows distributing the built app under any licence |
| .NET 10 runtime (self-contained wheel service and host) | Wheel service | MIT |

Valve, SteamVR and Index are trademarks of Valve Corporation. AIRSTINT is an independent project and is not affiliated with Valve, Logitech or any game publisher. No third-party wheel models are included; you load your own `.glb` or `.obj`.
