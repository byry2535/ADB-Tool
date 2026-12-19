from connection.adb import run_adb

ANIMATION_KEYS = {
    "window": "window_animation_scale",
    "transition": "transition_animation_scale",
    "animator": "animator_duration_scale",
}

def adb_get_scale(device, key):
    return run_adb("shell", "settings", "get", "global", key, device=device)

def adb_put_scale(device, key, value):
    return run_adb("shell", "settings", "put", "global", key, str(value), device=device)

def parse_scale(text):
    try:
        return float(text)
    except ValueError:
        return 1.0

def get_animation_scales(device):
    return {name: parse_scale(adb_get_scale(device, key)) for name, key in ANIMATION_KEYS.items()}

def set_animation_scale(device, name, value):
    return adb_put_scale(device, ANIMATION_KEYS[name], f"{min(10.0, max(0.0, value)):.1f}")

def set_all_animation_scales(device, value):
    clamped = f"{min(10.0, max(0.0, value)):.1f}"
    outputs = [adb_put_scale(device, key, clamped) for key in ANIMATION_KEYS.values()]
    return "\n".join(output for output in outputs if output)

def reset_animation_scales(device):
    return set_all_animation_scales(device, 1.0)