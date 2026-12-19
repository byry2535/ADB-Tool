from connection.adb import run_adb

USB_STATUSES = ("device", "unauthorized", "offline", "authorizing", "connecting")

def get_usb_devices():
    output = run_adb("devices", "-l")
    devices = []
    listing = False

    for line in output.splitlines():
        if line.startswith("List of devices"):
            listing = True
            continue

        parts = line.split()
        if not listing or len(parts) < 2:
            continue

        serial, status = parts[0], parts[1]
        if status not in USB_STATUSES or ":" in serial or "_adb-tls" in serial:
            continue

        model = next(
            (part.removeprefix("model:") for part in parts[2:] if part.startswith("model:")),
            serial,
        )
        devices.append({"serial": serial, "status": status, "model": model.replace("_", " ")})

    return devices

def is_device_online(serial):
    return run_adb("get-state", device=serial).strip() == "device"