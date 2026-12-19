import subprocess
from connection.adb import ADB_PATH


def start_logcat(device, buffer="main,events", level="I"):
    cmd = [ADB_PATH, "-s", device, "logcat", "-v", "threadtime", "-b", buffer, f"*:{level}"]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        bufsize=1,
        creationflags=creationflags,
    )


def clear_logcat(device):
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(
        [ADB_PATH, "-s", device, "logcat", "-c"],
        capture_output=True,
        text=True,
        timeout=10,
        creationflags=creationflags,
    )
    return proc.returncode == 0, (proc.stderr or proc.stdout).strip()