import re
from connection.adb import run_adb

VIBRATION_KEYS = (
    "haptic_feedback_enabled",
    "vibrate_when_ringing",
    "haptic_feedback_intensity",
    "notification_vibration_intensity",
    "ring_vibration_intensity",
    "alarm_vibration_intensity",
    "media_vibration_intensity",
)
VIBRATION_BACKUP = {}

def adb_get_setting(device, namespace, key):
    return run_adb("shell", "settings", "get", namespace, key, device=device)

def adb_put_setting(device, namespace, key, value):
    return run_adb("shell", "settings", "put", namespace, key, str(value), device=device)

def adb_delete_setting(device, namespace, key):
    return run_adb("shell", "settings", "delete", namespace, key, device=device)

def adb_svc(device, service, enabled):
    return run_adb("shell", "svc", service, "enable" if enabled else "disable", device=device)

def adb_airplane(device, enabled):
    return run_adb("shell", "cmd", "connectivity", "airplane-mode", "enable" if enabled else "disable", device=device)

def adb_get_volume(device):
    return run_adb("shell", "cmd", "media_session", "volume", "--stream", "3", "--get", device=device)

def adb_set_volume(device, value):
    return run_adb("shell", "cmd", "media_session", "volume", "--stream", "3", "--set", str(value), device=device)

def adb_keyevent(device, keycode):
    return run_adb("shell", "input", "keyevent", str(keycode), device=device)

def adb_open_settings(device):
    return run_adb("shell", "am", "start", "-a", "android.settings.SETTINGS", device=device)

def adb_lock_screen(device):
    return run_adb("shell", "input", "keyevent", "26", device=device)

def adb_reboot(device, mode=""):
    args = ["reboot", mode] if mode else ["reboot"]
    return run_adb(*args, device=device)

def parse_volume(text):
    match = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", text)
    if not match:
        return None, None

    value, low, high = (int(part) for part in match.groups())
    if high <= low:
        return None, None

    return round((value - low) / (high - low) * 100), high

def get_controls(device):
    brightness = adb_get_setting(device, "system", "screen_brightness")
    volume, volume_max = parse_volume(adb_get_volume(device))
    stay_awake_val = adb_get_setting(device, "global", "stay_on_while_plugged_in").strip()

    return {
        "wifi": adb_get_setting(device, "global", "wifi_on") in ("1", "2"),
        "bluetooth": adb_get_setting(device, "global", "bluetooth_on") == "1",
        "airplane": adb_get_setting(device, "global", "airplane_mode_on") == "1",
        "brightness": round(int(brightness) / 255 * 100) if brightness.isdigit() else None,
        "volume": volume,
        "volume_max": volume_max,
        "grayscale": (
            adb_get_setting(device, "secure", "accessibility_display_daltonizer_enabled") == "1"
            and adb_get_setting(device, "secure", "accessibility_display_daltonizer") == "0"
        ),
        "vibration_off": adb_get_setting(device, "system", "haptic_feedback_enabled") == "0",
        "auto_rotate": adb_get_setting(device, "system", "accelerometer_rotation").strip() == "1",
        "stay_awake": stay_awake_val not in ("", "0", "null"),
    }

def set_auto_rotate(device, enabled):
    return adb_put_setting(device, "system", "accelerometer_rotation", 1 if enabled else 0)

def set_user_rotation(device, rotation):
    return adb_put_setting(device, "system", "user_rotation", int(rotation))

def set_stay_awake(device, enabled):
    return adb_put_setting(device, "global", "stay_on_while_plugged_in", 7 if enabled else 0)

def media_play_pause(device):
    return adb_keyevent(device, 85)

def media_next(device):
    return adb_keyevent(device, 87)

def media_previous(device):
    return adb_keyevent(device, 88)

def media_mute(device):
    return adb_keyevent(device, 164)

def expand_notifications(device):
    return run_adb("shell", "cmd", "statusbar", "expand-notifications", device=device)

def expand_quick_settings(device):
    return run_adb("shell", "cmd", "statusbar", "expand-settings", device=device)

def set_wifi(device, enabled):
    return adb_svc(device, "wifi", enabled)

def set_bluetooth(device, enabled):
    return adb_svc(device, "bluetooth", enabled)

def set_airplane(device, enabled):
    return adb_airplane(device, enabled)

def set_brightness_percent(device, percent):
    adb_put_setting(device, "system", "screen_brightness_mode", 0)
    return adb_put_setting(device, "system", "screen_brightness", max(1, round(percent / 100 * 255)))

def set_volume_percent(device, percent, maximum):
    return adb_set_volume(device, round(percent / 100 * maximum))

def set_grayscale(device, enabled):
    if enabled:
        adb_put_setting(device, "secure", "accessibility_display_daltonizer", 0)
    return adb_put_setting(device, "secure", "accessibility_display_daltonizer_enabled", 1 if enabled else 0)

def set_vibration_off(device, off):
    if off:
        if device not in VIBRATION_BACKUP:
            VIBRATION_BACKUP[device] = {key: adb_get_setting(device, "system", key) for key in VIBRATION_KEYS}
        for key in VIBRATION_KEYS:
            adb_put_setting(device, "system", key, 0)
        return ""

    backup = VIBRATION_BACKUP.pop(device, {})
    for key in VIBRATION_KEYS:
        previous = backup.get(key, "")
        if previous and previous != "null":
            adb_put_setting(device, "system", key, previous)
        elif key == "haptic_feedback_enabled":
            adb_put_setting(device, "system", key, 1)
        else:
            adb_delete_setting(device, "system", key)
    return ""

def launch_phone_settings(device):
    return adb_open_settings(device)

def press_recents(device):
    return adb_keyevent(device, 187)

def press_home(device):
    return adb_keyevent(device, 3)

def press_back(device):
    return adb_keyevent(device, 4)

def wake_screen(device):
    return adb_keyevent(device, 224)

def lock_screen(device):
    return adb_lock_screen(device)

def shutdown_phone(device):
    return adb_reboot(device, "-p")

def reboot_phone(device):
    return adb_reboot(device)