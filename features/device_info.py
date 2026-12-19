import re
from connection.adb import run_adb

SEPARATOR = "@@@"

COMMANDS = [
    "getprop ro.product.manufacturer",
    "getprop ro.product.marketname",
    "getprop ro.config.marketing_name",
    "getprop ro.product.model",
    "getprop ro.build.version.release",
    "dumpsys battery",
    "wm size",
    "wm density",
    "dumpsys display",
    "getprop ro.build.version.security_patch",
    "getprop ro.soc.manufacturer",
    "getprop ro.soc.model",
    "getprop ro.board.platform",
    "grep -m1 Hardware /proc/cpuinfo",
    "dumpsys SurfaceFlinger | grep -m1 'GLES:'",
    "grep -m1 MemTotal /proc/meminfo",
    "df /data | tail -n 1",
    "getprop ro.build.version.sdk",
    "cat /proc/uptime",
    "getprop ro.boot.vbmeta.device_state",
    "getprop ro.boot.flash.locked",
    "getprop ro.boot.verifiedbootstate",
    "uname -r",
    "which su",
    "id -u",
    "getprop ro.product.cpu.abi",
    "getprop ro.build.display.id",
    "getenforce",
    "cat /sys/devices/system/cpu/present",
    "dumpsys power",
]

RAM_SIZES = (1, 2, 3, 4, 6, 8, 10, 12, 16, 18, 24, 32)
STORAGE_SIZES = (16, 32, 64, 128, 256, 512, 1024, 2048)

HEALTH_MAP = {
    "1": "Unknown",
    "2": "Good",
    "3": "Overheat",
    "4": "Dead",
    "5": "Over voltage",
    "6": "Unspecified failure",
    "7": "Cold",
}

def get_device_info(device):
    script = f"; echo {SEPARATOR}; ".join(COMMANDS)
    output = run_adb("shell", script, device=device)

    parts = [part.strip() for part in output.split(SEPARATOR)]
    parts += [""] * (len(COMMANDS) - len(parts))
    (
        maker, marketname, marketing, model, release, battery, size, density, display,
        patch, soc_maker, soc_model, platform, cpuinfo, gpu, memory, storage,
        sdk, uptime, vbmeta, flash_locked, verified_boot,
        kernel_release, which_su, uid,
        abi, build_id, selinux_raw, cpu_present, power_dump,
    ) = parts[:len(COMMANDS)]

    model_name = marketname or marketing or model
    if not model_name:
        name = "Unknown device"
    elif maker and not model_name.lower().startswith(maker.lower()):
        name = f"{maker.title()} {model_name}"
    else:
        name = model_name

    level = re.search(r"level:\s*(\d+)", battery)
    status = re.search(r"status:\s*(\d+)", battery)
    temperature = re.search(r"temperature:\s*(-?\d+)", battery)
    health_match = re.search(r"health:\s*(\d+)", battery)
    voltage_match = re.search(r"voltage:\s*(\d+)", battery)

    voltage = None
    if voltage_match and int(voltage_match.group(1)) > 0:
        voltage = f"{int(voltage_match.group(1)) / 1000:.2f} V"

    sources = []
    if re.search(r"AC powered:\s*true", battery, re.I):
        sources.append("AC")
    if re.search(r"USB powered:\s*true", battery, re.I):
        sources.append("USB")
    if re.search(r"Wireless powered:\s*true", battery, re.I):
        sources.append("Wireless")

    size_match = re.search(r"Override size:\s*(\d+x\d+)", size) or re.search(r"Physical size:\s*(\d+x\d+)", size)
    density_match = re.search(r"Override density:\s*(\d+)", density) or re.search(r"Physical density:\s*(\d+)", density)

    kernel, kernel_full = parse_kernel(kernel_release)
    ram, ram_exact = parse_ram(memory)
    storage_size, storage_exact = parse_storage(storage)
    selinux = selinux_raw if selinux_raw in ("Enforcing", "Permissive", "Disabled") else None

    return {
        "name": name,
        "android": release or "Unknown",
        "battery": f"{level.group(1)}%" if level else "Unknown",
        "charging": bool(status and status.group(1) == "2"),
        "charging_text": parse_charging(status.group(1) if status else ""),
        "battery_health": HEALTH_MAP.get(health_match.group(1)) if health_match else None,
        "voltage": voltage,
        "charge_source": " + ".join(sources) if sources else None,
        "screen_state": parse_screen_state(power_dump),
        "resolution": size_match.group(1) if size_match else "Unknown",
        "density": f"{density_match.group(1)} dpi" if density_match else "Unknown",
        "refresh": parse_refresh_rate(display),
        "chipset": parse_chipset(soc_maker, soc_model, cpuinfo, platform),
        "gpu": parse_gpu(gpu) or "Unknown",
        "abi": abi or None,
        "cores": parse_cpu_cores(cpu_present),
        "storage": storage_size,
        "storage_exact": storage_exact,
        "ram": ram,
        "ram_exact": ram_exact,
        "patch": patch or "Unknown",
        "build_id": build_id or None,
        "selinux": selinux,
        "api": sdk or "Unknown",
        "bootloader": parse_bootloader(vbmeta, flash_locked, verified_boot) or "Unknown",
        "uptime": parse_uptime(uptime) or "Unknown",
        "temperature": f"{int(temperature.group(1)) / 10:.1f} °C" if temperature else "Unknown",
        "kernel": kernel,
        "kernel_full": kernel_full,
        "root": parse_root(which_su, uid),
    }

def parse_screen_state(power_dump):
    match = re.search(r"mWakefulness=(\w+)", power_dump)
    if match and match.group(1) in ("Awake", "Asleep"):
        return match.group(1)
    return None

def parse_cpu_cores(present):
    if not present:
        return None
    match = re.search(r"(\d+)-(\d+)", present)
    if match:
        start, end = int(match.group(1)), int(match.group(2))
        if end >= start:
            return str(end - start + 1)
    return None

def parse_kernel(release):
    if not release:
        return "Unknown", None

    version = release.split("-", 1)[0]
    return version, release if release != version else None

def parse_root(which_su, uid):
    if uid == "0" or which_su.endswith("/su"):
        return "Yes"
    if uid.isdigit():
        return "No"
    return "Unknown"

def parse_charging(status):
    if status == "2":
        return "Yes"
    if status == "5":
        return "Full"
    return "No"

def parse_chipset(soc_maker, soc_model, cpuinfo, platform):
    model = soc_model or cpuinfo.split(":", 1)[-1].strip() or platform

    if not model:
        return "Unknown"
    if soc_maker and not model.lower().startswith(soc_maker.lower()):
        return f"{soc_maker} {model}"

    return model

def parse_gpu(line):
    match = re.search(r"GLES:\s*([^,]+),\s*([^,]+)", line)
    return match.group(2).strip() if match else None

def round_up(value, sizes):
    return next((size for size in sizes if size >= value), round(value))

def parse_ram(line):
    match = re.search(r"MemTotal:\s*(\d+)", line)
    if not match:
        return "Unknown", None

    gib = int(match.group(1)) / 1024 / 1024
    return f"{round_up(gib, RAM_SIZES)} GB", f"{gib:.2f} GB usable"

def parse_storage(line):
    parts = line.split()
    if len(parts) < 2 or not parts[1].isdigit():
        return "Unknown", None

    total = int(parts[1]) * 1024 / 1_000_000_000
    return f"{round_up(total, STORAGE_SIZES)} GB", f"{total:.1f} GB usable"

def parse_uptime(text):
    match = re.match(r"(\d+)", text)
    if not match:
        return None

    days, rest = divmod(int(match.group(1)), 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60

    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"

def parse_bootloader(vbmeta, flash_locked, verified_boot):
    if vbmeta in ("locked", "unlocked"):
        return vbmeta.title()
    if flash_locked in ("0", "1"):
        return "Locked" if flash_locked == "1" else "Unlocked"
    if verified_boot in ("green", "yellow"):
        return "Locked"
    if verified_boot == "orange":
        return "Unlocked"
    return None

def parse_refresh_rate(display):
    mode = re.search(r"modeId\s+(\d+)", display) or re.search(r"mActiveModeId=(\d+)", display)
    fps = None

    if mode:
        match = re.search(rf"\{{id={mode.group(1)},[^}}]*?fps=([\d.]+)", display)
        if match:
            fps = match.group(1)

    if fps is None:
        match = re.search(r"fps=([\d.]+)", display)
        if match:
            fps = match.group(1)

    return f"{round(float(fps))} Hz" if fps else "Unknown"