from connection.adb import run_adb


def run_shell_command(device, command, timeout=20):
    cmd = (command or "").strip()
    if not cmd:
        return ""

    lower = cmd.lower()
    if lower in ("adb devices", "devices"):
        return run_adb("devices", timeout=timeout)
    if lower in ("adb version", "version"):
        return run_adb("version", timeout=timeout)

    if lower.startswith("adb shell "):
        cmd = cmd[10:].strip()
    elif lower == "adb shell":
        return ""

    if not cmd:
        return ""
    return run_adb("shell", cmd, device=device, timeout=timeout)