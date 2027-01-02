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