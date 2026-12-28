import os
import subprocess
import sys

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ADB_PATH = os.path.join(BASE_DIR, "bin", "adb.exe")

def run_adb(*args, device=None, timeout=15):
    cmd = [ADB_PATH]
    if device:
        cmd += ["-s", device]
    cmd += args

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=creationflags,
    )
    return (result.stdout + result.stderr).strip()

def adb_version():
    return run_adb("version")

def adb_devices():
    return run_adb("devices")

def adb_pair(ip_port, code):
    return run_adb("pair", ip_port, code)

def adb_connect(ip_port):
    return run_adb("connect", ip_port)

def adb_disconnect():
    return run_adb("disconnect")

def adb_kill_server():
    try:
        return run_adb("kill-server", timeout=5)
    except Exception:
        return ""