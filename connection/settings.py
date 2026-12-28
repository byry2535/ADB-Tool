import json
import os
import sys

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
THEMES = ("light", "dark", "auto")
DEFAULTS = {"theme": "auto"}

def load_settings():
    settings = dict(DEFAULTS)

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        if isinstance(data, dict):
            settings.update(data)
    except (OSError, ValueError):
        pass

    if settings["theme"] not in THEMES:
        settings["theme"] = DEFAULTS["theme"]

    return settings

def save_settings(settings):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=4)
        return True
    except OSError:
        return False