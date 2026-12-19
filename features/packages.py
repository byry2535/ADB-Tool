import re
from connection.adb import run_adb

PACKAGE_FILTERS = {
    "all": [],
    "third-party": ["-3"],
    "system": ["-s"],
    "disabled": ["-d"],
}

def list_packages(device, *flags):
    output = run_adb("shell", "pm", "list", "packages", *flags, device=device)

    return [
        line.removeprefix("package:")
        for line in output.splitlines()
        if line.startswith("package:")
    ]

def get_packages(device, kind="all"):
    if kind == "uninstalled":
        installed = set(list_packages(device))
        return [package for package in list_packages(device, "-u") if package not in installed]

    return list_packages(device, *PACKAGE_FILTERS[kind])

def adb_force_stop(device, package):
    return run_adb("shell", "am", "force-stop", package, device=device)

def adb_clear_cache(device, package):
    return run_adb("shell", "pm", "clear", "--cache-only", package, device=device)

def adb_clear_data(device, package):
    return run_adb("shell", "pm", "clear", package, device=device)

def adb_disable(device, package):
    return run_adb("shell", "pm", "disable-user", "--user", "0", package, device=device)

def adb_uninstall(device, package):
    return run_adb("shell", "pm", "uninstall", "--user", "0", package, device=device)

def force_stop(device, package):
    output = adb_force_stop(device, package)
    return "Exception" not in output and "Error" not in output, output

def clear_cache(device, package):
    output = adb_clear_cache(device, package)
    return output.startswith("Success"), output

def clear_data(device, package):
    output = adb_clear_data(device, package)
    return output.startswith("Success"), output

def get_package_inspector(device, package):
    raw = run_adb("shell", "dumpsys", "package", package, device=device, timeout=20)
    if not raw or "Unable to find package" in raw:
        return None

    version_match = re.search(r"versionName=([^\s]+)", raw)
    code_match = re.search(r"versionCode=(\d+)", raw)
    install_match = re.search(r"firstInstallTime=(.+)", raw)
    update_match = re.search(r"lastUpdateTime=(.+)", raw)

    version_name = version_match.group(1) if version_match else "Unknown"
    version_code = code_match.group(1) if code_match else "Unknown"
    first_install = install_match.group(1).strip() if install_match else "Unknown"
    last_update = update_match.group(1).strip() if update_match else "Unknown"
    granted = sorted(
        set(
            m.group(1).strip()
            for m in re.finditer(r"([^\s:]+):\s*granted=true", raw)
        )
    )
    return {
        "package": package,
        "version_name": version_name,
        "version_code": version_code,
        "first_install": first_install,
        "last_update": last_update,
        "permissions": granted,
    }

def disable_app(device, package):
    output = adb_disable(device, package)
    return "new state: disabled" in output, output

def uninstall_app(device, package):
    output = adb_uninstall(device, package)
    return output.startswith("Success"), output