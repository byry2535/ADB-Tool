import re
from connection.adb import run_adb

SEP = "@@@DEVICE_INFO_SEP@@@"

BATTERY_HEALTH = {
    "1": "Unknown",
    "2": "Good",
    "3": "Overheat",
    "4": "Dead",
    "5": "Over voltage",
    "6": "Unspecified failure",
    "7": "Cold",
}

def _adb(device, cmd, timeout=15):
    try:
        return run_adb("shell", cmd, device=device, timeout=timeout) or ""
    except TypeError:
        return run_adb("shell", cmd, device=device) or ""
    except Exception:
        return ""


def _fmt_bytes(kb):
    val = float(kb) * 1024.0
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return "Unknown"


def _parse_kv(text):
    data = {}
    for line in text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip()] = v.strip()
    return data


def _parse_wm_pair(text, prefix):
    current = ""
    override = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(f"Physical {prefix}:"):
            current = line.split(":", 1)[1].strip()
        elif line.startswith(f"Override {prefix}:"):
            override = line.split(":", 1)[1].strip()
    return current or "Unknown", override or "None"


def _parse_storage(df_out):
    fallback = None
    for line in df_out.splitlines():
        cols = line.split()
        if len(cols) < 6 or cols[0].startswith("Filesystem"):
            continue
        try:
            total_k, used_k, avail_k = float(cols[1]), float(cols[2]), float(cols[3])
        except ValueError:
            continue
        parsed = (_fmt_bytes(total_k), _fmt_bytes(used_k), _fmt_bytes(avail_k))
        mount = cols[-1]
        if mount in ("/data", "/sdcard", "/storage/emulated", "/storage/emulated/0", "/data/media"):
            return parsed
        if fallback is None:
            fallback = parsed
    return fallback or ("Unknown", "Unknown", "Unknown")


def _parse_ram(meminfo_out):
    mem = {}
    for line in meminfo_out.splitlines():
        m = re.match(r"^(\w+):\s+(\d+)\s+kB", line)
        if m:
            mem[m.group(1)] = int(m.group(2))
    total = mem.get("MemTotal")
    avail = mem.get("MemAvailable")
    if total and avail is not None:
        used = max(0, total - avail)
        return _fmt_bytes(total), _fmt_bytes(used), _fmt_bytes(avail)
    return ("Unknown", "Unknown", "Unknown")


def _parse_uptime(proc_uptime):
    try:
        secs = int(float(proc_uptime.strip().split()[0]))
        days, rem = divmod(secs, 86400)
        hours, rem = divmod(rem, 3600)
        mins, _ = divmod(rem, 60)
        if days:
            return f"{days}d {hours}h {mins}m"
        return f"{hours}h {mins}m"
    except Exception:
        return "Unknown"


def get_device_info(device, summary_only=False):
    if summary_only:
        summary_cmds = [
            "ro.product.manufacturer",
            "ro.product.brand",
            "ro.product.marketname",
            "ro.config.marketing_name",
            "ro.product.model",
            "ro.build.version.release",
        ]
        summary_script = "; ".join(f'echo "{p}=$(getprop {p})"' for p in summary_cmds)
        out = _adb(
            device,
            f'{summary_script}; echo "dev_name=$(settings get global device_name)"',
            timeout=6,
        )
        props = {}
        dev_name = ""
        for line in out.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if k == "dev_name":
                    dev_name = v
                else:
                    props[k] = v

        maker = props.get("ro.product.manufacturer", "")
        brand = props.get("ro.product.brand", "")
        marketname = props.get("ro.product.marketname", "")
        marketing = props.get("ro.config.marketing_name", "")
        model = props.get("ro.product.model", "")
        release = props.get("ro.build.version.release", "")

        model_name = marketname or marketing or model
        if not model_name:
            fallback_name = "Unknown device"
        elif maker and not model_name.lower().startswith(maker.lower()):
            fallback_name = f"{maker.title()} {model_name}"
        else:
            fallback_name = model_name

        clean_custom = "" if dev_name in ("", "null") else dev_name
        return {
            "name": clean_custom or fallback_name,
            "model_name": fallback_name,
            "brand": brand.title() if brand else (maker.title() if maker else "Unknown"),
            "model": model or "Unknown",
            "android": release or "Unknown",
        }

    props_cmds = [
        "ro.product.manufacturer",
        "ro.product.brand",
        "ro.product.marketname",
        "ro.config.marketing_name",
        "ro.product.model",
        "ro.product.board",
        "ro.board.platform",
        "ro.hardware",
        "ro.build.version.release",
        "ro.build.version.sdk",
        "ro.build.display.id",
        "ro.build.version.security_patch",
        "ro.product.vendor.manufacturer",
        "ro.bootloader",
        "ro.treble.enabled",
        "ro.build.ab_update",
        "gsm.sim.operator.alpha",
        "persist.radio.multisim.config",
        "gsm.network.type",
    ]
    prop_script = "; ".join(f'echo "{p}=$(getprop {p})"' for p in props_cmds)

    bundle = _adb(
        device,
        f"{prop_script}; "
        f'echo "{SEP}SETTINGS"; '
        'echo "dev_name=$(settings get global device_name)"; '
        'echo "adb_usb=$(settings get global adb_enabled)"; '
        'echo "adb_wifi=$(settings get global adb_wifi_enabled)"; '
        'echo "boot_count=$(settings get global boot_count)"; '
        f'echo "{SEP}SELINUX"; getenforce 2>/dev/null || true; '
        f'echo "{SEP}UPTIME"; cat /proc/uptime 2>/dev/null || true; '
        f'echo "{SEP}CPUINFO"; grep -m1 -E "Hardware|model name" /proc/cpuinfo 2>/dev/null || true; nproc 2>/dev/null || grep -c ^processor /proc/cpuinfo 2>/dev/null || true; '
        f'echo "{SEP}MEMINFO"; head -n 5 /proc/meminfo 2>/dev/null || true; '
        f'echo "{SEP}DF"; df -k /data /storage/emulated 2>/dev/null || true; '
        f'echo "{SEP}WM_SIZE"; wm size 2>/dev/null || true; '
        f'echo "{SEP}WM_DENSITY"; wm density 2>/dev/null || true; '
        f'echo "{SEP}DISPLAY"; dumpsys display 2>/dev/null | grep -E "mRefreshRate=|renderFrameRate=|fps=|mCurrentOrientation=" | head -n 12; '
        f'echo "{SEP}GPU"; dumpsys SurfaceFlinger 2>/dev/null | grep -iE "GLES:" | head -n 4; '
        f'echo "{SEP}WIFI"; dumpsys wifi 2>/dev/null | grep -m1 -E "Wi-Fi is |mWifiState=" || true; '
        f'echo "{SEP}BATTERY"; dumpsys battery 2>/dev/null || true',
    )

    sections = {}
    current_key = "PROPS"
    chunks = []
    for line in bundle.splitlines():
        if line.startswith(SEP):
            sections[current_key] = "\n".join(chunks)
            current_key = line.removeprefix(SEP).strip()
            chunks = []
        else:
            chunks.append(line)
    sections[current_key] = "\n".join(chunks)

    props = {}
    for line in sections.get("PROPS", "").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()

    kv_settings = {}
    for line in sections.get("SETTINGS", "").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv_settings[k.strip()] = v.strip()

    maker = props.get("ro.product.manufacturer", "")
    brand = props.get("ro.product.brand", "")
    marketname = props.get("ro.product.marketname", "")
    marketing = props.get("ro.config.marketing_name", "")
    model = props.get("ro.product.model", "")
    release = props.get("ro.build.version.release", "")

    model_name = marketname or marketing or model
    if not model_name:
        fallback_name = "Unknown device"
    elif maker and not model_name.lower().startswith(maker.lower()):
        fallback_name = f"{maker.title()} {model_name}"
    else:
        fallback_name = model_name

    custom_name = kv_settings.get("dev_name", "")
    clean_custom = "" if custom_name in ("", "null") else custom_name

    cpu_lines = [l.strip() for l in sections.get("CPUINFO", "").splitlines() if l.strip()]
    cpu_cores = cpu_lines[-1] if cpu_lines else "Unknown"
    cpu_raw = cpu_lines[0] if len(cpu_lines) > 1 else ""
    cpu_soc = (
        props.get("ro.board.platform")
        or props.get("ro.hardware")
        or (cpu_raw.split(":", 1)[1].strip() if ":" in cpu_raw else "Unknown")
    )

    gpu_text = sections.get("GPU", "")
    gles_match = re.search(r"GLES:\s*([^,\n]+),\s*([^\n]+)", gpu_text)
    gpu_name = gles_match.group(2).strip() if gles_match else "Unknown"

    storage_total, storage_used, storage_avail = _parse_storage(sections.get("DF", ""))
    ram_total, ram_used, ram_avail = _parse_ram(sections.get("MEMINFO", ""))

    res_cur, res_ovr = _parse_wm_pair(sections.get("WM_SIZE", ""), "size")
    dpi_cur, dpi_ovr = _parse_wm_pair(sections.get("WM_DENSITY", ""), "density")

    disp_text = sections.get("DISPLAY", "")
    fps_match = re.search(r"(?:mRefreshRate|renderFrameRate|fps)=([0-9.]+)", disp_text)
    refresh_rate = f"{float(fps_match.group(1)):.0f} Hz" if fps_match else "Unknown"

    ori_match = re.search(r"mCurrentOrientation=(\d+)", disp_text)
    ori_map = {"0": "Portrait", "1": "Landscape", "2": "Reverse Portrait", "3": "Reverse Landscape"}
    orientation = ori_map.get(ori_match.group(1), "Unknown") if ori_match else "Unknown"

    wifi_text = sections.get("WIFI", "")
    if "Wi-Fi is enabled" in wifi_text or "ENABLED" in wifi_text:
        wifi_state = "Enabled"
    elif "Wi-Fi is disabled" in wifi_text or "DISABLED" in wifi_text:
        wifi_state = "Disabled"
    else:
        wifi_state = "Unknown"

    multisim = (props.get("persist.radio.multisim.config") or "").lower()
    if multisim in ("dsds", "dsda", "tsts"):
        sim_support = f"Dual/Multi ({multisim.upper()})"
    elif multisim == "ssss" or props.get("gsm.sim.operator.alpha"):
        sim_support = "Single SIM"
    else:
        sim_support = "Unknown"

    bat = _parse_kv(sections.get("BATTERY", ""))
    is_charging = "Yes" if bat.get("status") == "2" or bat.get("AC powered") == "true" or bat.get("USB powered") == "true" else "No"
    temp_raw = bat.get("temperature", "")
    bat_temp = f"{int(temp_raw) / 10:.1f} °C" if temp_raw.lstrip("-").isdigit() else "Unknown"

    adb_wifi = kv_settings.get("adb_wifi", "")
    wireless_dbg = "Enabled" if adb_wifi == "1" else ("Disabled" if adb_wifi == "0" else "Unsupported / Off")

    return {
        "name": clean_custom or fallback_name,
        "model_name": fallback_name,
        "brand": brand.title() if brand else (maker.title() if maker else "Unknown"),
        "android": release or "Unknown",
        "os_build": {
            "android_version": release or "Unknown",
            "api_level": props.get("ro.build.version.sdk") or "Unknown",
            "build_number": props.get("ro.build.display.id") or "Unknown",
            "security_patch": props.get("ro.build.version.security_patch") or "Unknown",
            "vendor": props.get("ro.product.vendor.manufacturer") or "Unknown",
            "bootloader": props.get("ro.bootloader") or "Unknown",
            "boot_count": kv_settings.get("boot_count") or "Unknown",
            "uptime": _parse_uptime(sections.get("UPTIME", "")),
            "usb_debugging": "Enabled" if kv_settings.get("adb_usb") == "1" else "Disabled",
            "wireless_debugging": wireless_dbg,
            "selinux": (sections.get("SELINUX", "").strip() or "Unknown"),
            "treble": props.get("ro.treble.enabled") or "Unknown",
            "seamless_update": props.get("ro.build.ab_update") or "Unknown",
        },
        "hardware": {
            "brand": brand.title() if brand else "Unknown",
            "manufacturer": maker.title() if maker else "Unknown",
            "model": model or "Unknown",
            "board": props.get("ro.product.board") or "Unknown",
            "architecture": props.get("ro.product.cpu.abilist") or "Unknown",
        },
        "chipset": {
            "cpu": cpu_soc or "Unknown",
            "cpu_cores": cpu_cores,
            "gpu_name": gpu_name,
        },
        "storage": {
            "total": storage_total,
            "used": storage_used,
            "available": storage_avail,
        },
        "memory": {
            "total": ram_total,
            "used": ram_used,
            "available": ram_avail,
        },
        "display": {
            "resolution_current": res_cur,
            "resolution_override": res_ovr,
            "density_current": dpi_cur,
            "density_override": dpi_ovr,
            "refresh_rate": refresh_rate,
            "orientation": orientation,
        },
        "connectivity": {
            "wifi_state": wifi_state,
            "sim_carrier": props.get("gsm.sim.operator.alpha") or "None / Unknown",
            "sim_support": sim_support,
            "mobile_network": props.get("gsm.network.type") or "Unknown",
        },
        "battery": {
            "health": BATTERY_HEALTH.get(bat.get("health", ""), "Unknown"),
            "is_charging": is_charging,
            "technology": bat.get("technology") or "Unknown",
            "temp": bat_temp,
        },
    }