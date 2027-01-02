# <img src="assets/adbtool.png" alt="ADB Tool" width="36" align="center" /> ADB Tool

A modern desktop utility built with **Python**, **Flet**, and **Android Debug Bridge (ADB)** for inspecting, controlling, and managing Android devices over **USB** or **Wireless debugging**.

### 🌐 [Visit the ADB Tool website](https://byry2535.github.io/ADB-Tool/)

---

## Installation

**System requirements:** Windows 10 or 11 only.

1. Go to the [Releases](https://github.com/byry2535/ADB-Tool/releases) page.
2. Download the latest `.zip` file.
3. Extract it and run `ADB Tool.exe`.

No Python or separate ADB install is needed.

---

## Features

- **Dashboard:** view your device's hardware, system and battery details.
- **Tools:** manage apps and adjust device settings.
- **Control Center:** run everyday phone controls from your PC.

See the [release notes](https://github.com/byry2535/ADB-Tool/releases) for the latest features and changes.

---

## Requirements for Building from Source

These are only needed if you want to clone, run or build the project yourself. To just use the app, see [Installation](#installation).

- **OS:** Windows 10 / 11
- **Python:** 3.11+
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

python -m PyInstaller --clean --noconfirm --windowed --onedir --name "ADB Tool" `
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