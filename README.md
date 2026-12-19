# <img src="assets/adbtool.png" alt="ADB Tool" width="32" align="center" /> ADB Tool

A modern desktop utility built with **Python**, **Flet**, and **Android Debug Bridge (ADB)** for inspecting, controlling, and managing Android devices over **USB** or **Wireless debugging**.

---

## Previews

![Wired Connection](assets/Wired%20Connection.png)
![Wireless Connection](assets/Wireless%20Connection.png)
![Dashboard](assets/Dashboard.png)
![Tools](assets/Tools.png)
![Control Center](assets/Control%20Center.png)

---

## Features

### Connection Manager
- **Wired (USB Debugging):** Detects connected USB devices with live status badges (`Ready`, `Needs permission`, `Offline`), device model parsing, and one-click connect/refresh.
- **Wireless (Wireless Debugging):** Built-in pairing flow (`IP:PORT` + 6-digit pairing code) and wireless connect panel.
- **Connection Watcher:** Monitors device availability in the background and alerts you if the cable or Wi-Fi connection drops.
- **Clean Shutdown:** Automatically runs `adb kill-server` when the application closes.

### Dashboard
A Material-inspired telemetry overview organized to fit cleanly without scrolling:
- **Hero Header:** Device name, connection mode (`USB` / `Wi-Fi`), serial/address, enlarged Android version pill, API level, bootloader lock status, root detection, uptime, and screen state (`Awake` / `Asleep`).
- **Battery:** Percentage bar, charging source (`AC`, `USB`, `Wireless`), charging status, temperature, health, and voltage.
- **Storage & Memory:** Visual progress bars showing total and usable internal storage (`/data`) and RAM.
- **Display:** Active resolution, DPI density, and refresh rate (`Hz`).
- **Hardware:** Chipset (SoC), CPU architecture (ABI), core count, and GPU.
- **System & OS:** Build ID, security patch date, SELinux status, and kernel version (with full release string).

### Tools
- **Animation Scales:** Adjust Window, Transition, and Animator duration scales together from `0.0x` (Off) to `10.0x`, or reset to `1.0x`.
- **App Lists:** Browse and filter **All**, **User**, **System**, **Disabled**, and **Uninstalled** packages. Multi-select support for:
  - Inspecting version, install/update timestamps, and granted permissions
  - Force stop & clear cache
  - Clear data, disable, and uninstall (with confirmation dialogs and protected-package safeguards for critical system apps)
- **Display:** View default physical values and override or reset screen resolution and DPI density safely (auto-restores previous values if the device rejects a change).
- **Log Viewer:** Live-streaming `logcat` viewer with buffer selector (`Main + Events`, `Main`, `Events`), log level filter (`V`, `D`, `I`, `W`, `E`), real-time search, and one-click log clearing.
- **Screen Timeout:** Quick presets from `1min` to `30mins`.
- **System Cleaner:** Trim cached files globally across all apps.

### Control Center
- **Connectivity:** Toggle Wi-Fi, Bluetooth, and Airplane mode (with wireless disconnect safeguards so you don't accidentally cut your own Wi-Fi ADB session).
- **Display & Device:** Grayscale filter, disable vibration (backs up and restores previous intensity/haptic settings during the session), auto-rotate, and stay awake while plugged in.
- **Brightness & Volume:** Real-time percentage sliders for screen brightness and media volume.
- **Shortcuts:** One-click actions for Back, Home, Recents, Screenshot (saved to `screenshots/`), Phone Settings, Mute, Notification Shade, Quick Settings tiles, Wake, Lock, Media controls (`Prev`, `Play/Pause`, `Next`), Reboot, and Shut down.

### Themes & Persistence
- Supports **Light**, **Dark**, and **Auto** (follows system) themes.
- Preferences are persisted locally in `settings.json`.

---

## Project Structure

```text
ADB-Tool/
├── assets/
│   ├── adbtool.ico
│   └── adbtool.png
├── bin/
│   ├── adb.exe              # Android Debug Bridge executable
│   ├── AdbWinApi.dll
│   └── AdbWinUsbApi.dll
├── connection/
│   ├── adb.py               # Core ADB subprocess wrapper
│   ├── devices.py           # USB device enumeration & online checks
│   └── settings.py          # JSON theme/settings persistence
├── features/
│   ├── animations.py        # Animation scale controls
│   ├── controls.py          # Toggles, sliders, media, & power shortcuts
│   ├── device_info.py       # Device telemetry & hardware parsing
│   ├── display.py           # Resolution & DPI override/reset
│   ├── logcat.py            # Logcat streaming & clearing
│   ├── packages.py          # Package listing, actions, & inspector
│   └── screen_timeout.py    # Timeout presets, screenshots, & cache trim
├── .gitignore
├── main.py                  # Flet UI & app entry point
└── README.md
```

---

## Requirements

- **OS:** Windows 10 / 11
- **Python:** 3.10+ (if running from source)
- **Dependencies:** `flet` (and `pyinstaller` for packaging)
- **ADB Binaries:** Included under `bin/` (`adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`)

---

## Running from Source

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/byry2535/ADB-Tool.git
   cd ADB-Tool
   ```

2. **Install dependencies:**
   ```powershell
   pip install flet
   ```

3. **Launch the app:**
   ```powershell
   python main.py
   ```

---

## Building the Windows Executable

Package the app into a standalone `--onedir` bundle using **PyInstaller**:

```powershell
pip install pyinstaller

pyinstaller --clean --noconfirm --windowed --onedir --name "ADB Tool" `
  --icon "assets\adbtool.ico" `
  --collect-all flet `
  main.py

Copy-Item -Recurse -Force "assets" "dist\ADB Tool\assets"
Copy-Item -Recurse -Force "bin" "dist\ADB Tool\bin"
```

After building, run `dist\ADB Tool\ADB Tool.exe`.
- User preferences are stored at `dist\ADB Tool\settings.json`.
- Screenshots captured from Control Center are saved to `dist\ADB Tool\screenshots\`.

---

## Troubleshooting

- **"ADB was not found"**: Make sure the `bin/` folder (`adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`) is in the same directory as `main.py` or `ADB Tool.exe`.
- **Device shows `Needs permission`**: Unlock your phone and tap **Allow** on the *"Allow USB debugging?"* prompt, then click **Refresh**.
- **Wireless connect fails**: Confirm your PC and phone are on the same Wi-Fi network, and use the port from the main **Wireless debugging** screen (not the pairing popup).
- **Protected app warning**: Core system packages (e.g., `android`, `com.android.systemui`, `com.android.settings`) are blocked from destructive actions to prevent soft-bricking.

> *There's so much you can do in a tiny piece of brick.*