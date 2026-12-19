from datetime import datetime
from pathlib import Path
import sys
from connection.adb import run_adb

if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_ROOT = PROJECT_ROOT / "screenshots"

TIMEOUT_PRESETS = (
    ("1min", 60_000),
    ("2mins", 120_000),
    ("3mins", 180_000),
    ("4mins", 240_000),
    ("5mins", 300_000),
    ("6mins", 360_000),
    ("7mins", 420_000),
    ("8mins", 480_000),
    ("9mins", 540_000),
    ("10mins", 600_000),
    ("20mins", 1_200_000),
    ("30mins", 1_800_000),
)

def get_screen_timeout(device):
    out = run_adb("shell", "settings", "get", "system", "screen_off_timeout", device=device).strip()
    return int(out) if out.isdigit() else None

def set_screen_timeout(device, ms):
    return run_adb("shell", "settings", "put", "system", "screen_off_timeout", str(int(ms)), device=device)

def take_screenshot(device, save_dir=None):
    target_dir = Path(save_dir) if save_dir else OUTPUT_ROOT
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    remote = f"/sdcard/{name}"
    local = target_dir / name
    run_adb("shell", "screencap", "-p", remote, device=device)
    run_adb("pull", remote, str(local), device=device)
    run_adb("shell", "rm", remote, device=device)
    return str(local)

def record_screen(device, seconds=10, save_dir=None):
    target_dir = Path(save_dir) if save_dir else Path.home() / "Videos" / "ADB_Tool"
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"record_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    remote = f"/sdcard/{name}"
    local = target_dir / name
    run_adb("shell", "screenrecord", f"--time-limit={int(seconds)}", remote, device=device)
    run_adb("pull", remote, str(local), device=device)
    run_adb("shell", "rm", remote, device=device)
    return str(local)

def clear_global_cache(device):
    return run_adb("shell", "pm", "trim-caches", "999G", device=device)