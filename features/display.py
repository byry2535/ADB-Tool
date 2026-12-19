import re
from connection.adb import run_adb

def adb_size(device):
    return run_adb("shell", "wm", "size", device=device)

def adb_density(device):
    return run_adb("shell", "wm", "density", device=device)

def adb_set_size(device, size):
    return run_adb("shell", "wm", "size", size, device=device)

def adb_reset_size(device):
    return run_adb("shell", "wm", "size", "reset", device=device)

def adb_set_density(device, density):
    return run_adb("shell", "wm", "density", str(density), device=device)

def adb_reset_density(device):
    return run_adb("shell", "wm", "density", "reset", device=device)

def get_display(device):
    size = adb_size(device)
    density = adb_density(device)

    physical_size = re.search(r"Physical size:\s*(\d+x\d+)", size)
    override_size = re.search(r"Override size:\s*(\d+x\d+)", size)
    physical_density = re.search(r"Physical density:\s*(\d+)", density)
    override_density = re.search(r"Override density:\s*(\d+)", density)

    if not physical_size or not physical_density:
        return None

    return {
        "default_size": physical_size.group(1),
        "size": override_size.group(1) if override_size else physical_size.group(1),
        "size_overridden": bool(override_size),
        "default_density": physical_density.group(1),
        "density": override_density.group(1) if override_density else physical_density.group(1),
        "density_overridden": bool(override_density),
    }

def apply_display(device, size, density):
    outputs = []
    if size:
        outputs.append(adb_set_size(device, size))
    if density:
        outputs.append(adb_set_density(device, density))
    return "\n".join(output for output in outputs if output)

def restore_display(device, info):
    if info["size_overridden"]:
        adb_set_size(device, info["size"])
    else:
        adb_reset_size(device)

    if info["density_overridden"]:
        adb_set_density(device, info["density"])
    else:
        adb_reset_density(device)

def reset_display(device):
    adb_reset_size(device)
    adb_reset_density(device)