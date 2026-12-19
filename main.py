import flet as ft
import asyncio
import atexit
import ctypes
import os
import sys
import subprocess
from typing import Any
from connection.adb import adb_connect, adb_disconnect, adb_kill_server, adb_pair
from connection.devices import get_usb_devices, is_device_online
from connection.settings import load_settings, save_settings
from features.animations import get_animation_scales, reset_animation_scales, set_all_animation_scales
from features.controls import (
    expand_notifications, expand_quick_settings, get_controls, launch_phone_settings,
    lock_screen, media_mute, media_next, media_play_pause, media_previous, press_back,
    press_home, press_recents, reboot_phone, set_airplane, set_auto_rotate,
    set_bluetooth, set_brightness_percent, set_grayscale, set_stay_awake,
    set_vibration_off, set_volume_percent, set_wifi, shutdown_phone,
    wake_screen,
)
from features.device_info import get_device_info
from features.display import apply_display, get_display, reset_display, restore_display
from features.packages import (
    clear_cache, clear_data, disable_app, force_stop, get_package_inspector,
    get_packages, uninstall_app,
)
from features.logcat import clear_logcat, start_logcat
from features.screen_timeout import (
    TIMEOUT_PRESETS, clear_global_cache, get_screen_timeout,
    set_screen_timeout, take_screenshot,
)

PALETTES = {
    "dark": {
        "bg": "#111318",
        "card": "#191c22",
        "chip": "#1f232b",
        "chip_high": "#282d37",
        "selected": "#23334c",
        "accent_bg": "#21324a",
        "text": "#e2e2e9",
        "gray": "#9aa0ab",
        "blue": "#a8c7fa",
        "green": "#7cd694",
        "amber": "#f5c56b",
        "red": "#f28b82",
    },
    "light": {
        "bg": "#f8f9ff",
        "card": "#ffffff",
        "chip": "#f0f2f9",
        "chip_high": "#e5e8f2",
        "selected": "#d3e3fd",
        "accent_bg": "#e3ecfc",
        "text": "#191c22",
        "gray": "#5c6270",
        "blue": "#0b57d0",
        "green": "#146c2e",
        "amber": "#9a6700",
        "red": "#b3261e",
    },
}

THEME_LABELS = {
    "light": "Light",
    "dark": "Dark",
    "auto": "Auto",
}

THEME_MODES = {
    "light": ft.ThemeMode.LIGHT,
    "dark": ft.ThemeMode.DARK,
    "auto": ft.ThemeMode.SYSTEM,
}

KINDS = {
    "All": "all",
    "User": "third-party",
    "System": "system",
    "Disabled": "disabled",
    "Uninstalled": "uninstalled",
}

MODES = {
    "wired": "Wired",
    "wireless": "Wireless",
}

TABS = {
    "dashboard": "Dashboard",
    "tools": "Tools",
    "control": "Control Center",
}

PROTECTED_PACKAGES = {
    "android",
    "com.android.systemui",
    "com.android.settings",
    "com.android.phone",
    "com.android.providers.settings",
    "com.android.launcher3",
    "com.sec.android.app.launcher",
    "com.google.android.apps.nexuslauncher",
}

ANIMATIONS = {
    "window": "Window animation scale",
    "transition": "Transition animation scale",
    "animator": "Animator duration scale",
}

WINDOW_WIDTH_RATIO = 0.625
PAGE_PADDING = 8
WINDOW_HEIGHT_RATIO = 0.74
PANEL_WIDTH = 640

def screen_size():
    try:
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except (AttributeError, OSError):
        return 1920, 1080

async def main(page: ft.Page):
    page.title = "ADB Tool"
    base_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    page.window.icon = os.path.join(base_dir, "assets", "adbtool.ico")
    page.padding = PAGE_PADDING
    scrollbar = ft.ScrollbarTheme(thickness=4, radius=2)
    page.theme = ft.Theme(scrollbar_theme=scrollbar)
    page.dark_theme = ft.Theme(scrollbar_theme=scrollbar)
    screen_width, screen_height = screen_size()
    page.window.width = int(screen_width * WINDOW_WIDTH_RATIO)
    page.window.height = int(screen_height * WINDOW_HEIGHT_RATIO)
    page.window.resizable = False
    page.window.maximizable = False

    settings = load_settings()
    c = dict(PALETTES["dark"])
    state: dict[str, Any] = {
        "device": None,
        "packages": [],
        "kind": "All",
        "selection": set(),
        "tone": "gray",
        "mode": "wired",
        "via": "wired",
        "usb": [],
        "usb_selected": None,
        "screen": "connect",
        "info": None,
        "watcher": None,
        "display": None,
        "controls": None,
        "card_size": (150, 75),
        "log_proc": None,
        "log_task": None,
        "log_running": False,
        "log_buffer": "main,events",
        "log_level": "I",
        "log_lines": [],
        "log_query": "",
    }
    rows: dict[str, ft.Container] = {}

    pair_entry = ft.TextField(label="Pairing IP:PORT", expand=True)
    code_entry = ft.TextField(label="Code", width=130)
    pair_btn = ft.OutlinedButton("Pair", width=130)

    connect_entry = ft.TextField(
        label="Connect IP:PORT (from the Wireless debugging screen)", expand=True
    )
    connect_btn = ft.FilledButton("Connect", width=130)

    mode_row = ft.Row(spacing=6)
    usb_list = ft.Column(spacing=6)
    usb_refresh_btn = ft.OutlinedButton("Refresh", icon=ft.Icons.REFRESH, width=130)
    usb_connect_btn = ft.FilledButton("Connect", width=130, disabled=True)

    back_btn = ft.IconButton(icon=ft.Icons.ARROW_BACK, tooltip="Back")
    device_name = ft.Text("", size=22, weight=ft.FontWeight.BOLD)
    device_sub = ft.Text("", color=c["gray"])
    sections_col = ft.Column(spacing=12)
    tab_row = ft.Row(spacing=8)

    wifi_switch = ft.Switch()
    bluetooth_switch = ft.Switch()
    airplane_switch = ft.Switch()
    grayscale_switch = ft.Switch()
    vibration_switch = ft.Switch()
    rotate_switch = ft.Switch()
    stay_awake_switch = ft.Switch()
    brightness_slider = ft.Slider(min=0, max=100, value=50, height=24)
    brightness_text = ft.Text("50%", weight=ft.FontWeight.BOLD)
    volume_slider = ft.Slider(min=0, max=100, value=50, height=24)
    volume_text = ft.Text("50%", weight=ft.FontWeight.BOLD)

    animation_slider = ft.Slider(min=0.0, max=10.0, value=1.0, divisions=100, expand=True)
    animation_text = ft.Text("1.0x", weight=ft.FontWeight.BOLD)
    animation_reset_btn = ft.OutlinedButton("Reset to 1.0x", width=160)
    dashboard_col = ft.Column(expand=True, spacing=16, scroll=ft.ScrollMode.AUTO)

    status = ft.Text("", size=12, color=c["gray"], visible=False)

    about_btn = ft.IconButton(icon=ft.Icons.INFO_OUTLINE, tooltip="About")
    settings_btn = ft.IconButton(icon=ft.Icons.SETTINGS, tooltip="Settings")

    connected_label = ft.Text("", color=c["green"])
    disconnect_btn = ft.OutlinedButton("Disconnect", icon=ft.Icons.LINK_OFF, width=150)

    kind_row = ft.Row(spacing=6)

    count_number = ft.Text("0", size=18, weight=ft.FontWeight.BOLD, color=c["blue"])
    count_chip = ft.Container(
        content=count_number,
        bgcolor=c["chip"],
        border_radius=20,
        padding=10,
    )

    list_view = ft.ListView(expand=True, spacing=2)
    action_bar = ft.Row(wrap=True, spacing=8, run_spacing=8, visible=False)

    display_default = ft.Text("", color=c["gray"])
    display_current = ft.Text("", weight=ft.FontWeight.BOLD)
    width_entry = ft.TextField(label="Width", width=160)
    height_entry = ft.TextField(label="Height", width=160)
    dpi_entry = ft.TextField(label="Density (dpi)", width=160)
    display_apply_btn = ft.FilledButton("Apply", width=130)
    display_reset_btn = ft.OutlinedButton("Reset to default", width=160)

    theme_row = ft.Row(spacing=6)
    timeout_current = ft.Text("", weight=ft.FontWeight.BOLD)
    timeout_row = ft.Row(wrap=True, spacing=8, run_spacing=8)

    log_list = ft.ListView(expand=True, spacing=2, auto_scroll=True)
    log_toggle_btn = ft.FilledButton("Start", icon=ft.Icons.PLAY_ARROW)
    log_search_field = ft.TextField(
        label="Search logs",
        hint_text="Filter by tag, PID, or text",
        expand=True,
        dense=True,
    )
    log_clear_btn = ft.OutlinedButton("Clear", icon=ft.Icons.DELETE_SWEEP)
    log_buffer_dd = ft.Dropdown(
        label="Buffer",
        value="main,events",
        width=165,
        options=[
            ft.dropdown.Option("main,events", "Main + Events"),
            ft.dropdown.Option("main", "Main"),
            ft.dropdown.Option("events", "Events"),
        ],
    )
    log_level_dd = ft.Dropdown(
        label="Level",
        value="I",
        width=115,
        options=[
            ft.dropdown.Option("V", "Verbose"),
            ft.dropdown.Option("D", "Debug"),
            ft.dropdown.Option("I", "Info"),
            ft.dropdown.Option("W", "Warn"),
            ft.dropdown.Option("E", "Error"),
        ],
    )

    async def run(func):
        try:
            return await asyncio.to_thread(func), None
        except FileNotFoundError:
            return None, "ADB was not found. Make sure the bin folder is next to the app."
        except subprocess.TimeoutExpired:
            return None, "The phone took too long to respond."
        except Exception as e:
            return None, str(e)

    def set_status(text, tone="gray"):
        state["tone"] = tone
        status.value = text
        status.color = c[tone]
        status.visible = bool(text)
        page.update()

    def show_alert(title, message, detail=None):
        body: list[ft.Control] = [ft.Text(message)]
        if detail:
            body.append(ft.Text(detail, size=12, color=c["gray"], selectable=True))

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(title),
                content=ft.Container(
                    width=380,
                    content=ft.Column(body, tight=True, spacing=10),
                ),
                actions=[ft.TextButton("OK", on_click=lambda e: page.pop_dialog())],
            )
        )

    def disconnect_style():
        return ft.ButtonStyle(color=c["red"], side=ft.BorderSide(1, c["red"]))

    def apply_theme():
        mode = settings["theme"]
        page.theme_mode = THEME_MODES[mode]
        is_dark = mode == "dark" or (mode == "auto" and page.platform_brightness != ft.Brightness.LIGHT)
        c.update(PALETTES["dark" if is_dark else "light"])

        page.bgcolor = c["bg"]
        status.color = c[state["tone"]]
        connected_label.color = c["green"]
        count_number.color = c["blue"]
        count_chip.bgcolor = c["chip"]
        disconnect_btn.style = disconnect_style()

        for package in state["selection"]:
            selected_row = rows.get(package)
            if selected_row is not None:
                selected_row.bgcolor = c["selected"]

    def on_select(e):
        package = e.control.data
        if package in state["selection"]:
            state["selection"].discard(package)
            e.control.bgcolor = None
        else:
            state["selection"].add(package)
            e.control.bgcolor = c["selected"]
        update_action_bar()
        page.update()

    def render_packages():
        rows.clear()
        state["selection"] = set()

        for package in state["packages"]:
            rows[package] = ft.Container(
                content=ft.Text(package, font_family="Consolas", size=13),
                data=package,
                padding=8,
                border_radius=6,
                on_click=on_select,
            )
        list_view.controls = list(rows.values())
        count_number.value = str(len(state["packages"]))
        update_action_bar()
        page.update()

    def update_action_bar():
        selection = state["selection"]
        action_bar.visible = bool(selection)
        if not selection:
            return

        kind = KINDS[state["kind"]]
        danger = ft.ButtonStyle(color=c["red"], side=ft.BorderSide(1, c["red"]))
        buttons: list[ft.Control] = [ft.Text(f"{len(selection)} selected", weight=ft.FontWeight.BOLD)]

        if kind != "uninstalled":
            buttons.append(ft.OutlinedButton("Force stop", icon=ft.Icons.STOP_CIRCLE, on_click=on_force_stop))
            buttons.append(ft.OutlinedButton("Clear cache", icon=ft.Icons.CLEANING_SERVICES, on_click=on_clear_cache))
            buttons.append(ft.OutlinedButton("Clear data", icon=ft.Icons.DELETE_SWEEP, style=danger, on_click=on_clear_data))
            if kind != "disabled":
                buttons.append(ft.OutlinedButton("Disable", icon=ft.Icons.BLOCK, style=danger, on_click=on_disable))
            buttons.append(
                ft.OutlinedButton("Uninstall (app & data)", icon=ft.Icons.DELETE, style=danger, on_click=on_uninstall)
            )

        if len(selection) == 1:
            buttons.insert(1, ft.OutlinedButton("Inspect", icon=ft.Icons.INFO, on_click=on_inspect_package))
        buttons.append(ft.TextButton("Clear selection", on_click=on_clear_selection))
        action_bar.controls = buttons

    def render_kinds():
        kind_row.controls = [
            (ft.FilledButton if label == state["kind"] else ft.OutlinedButton)(
                label, data=label, on_click=on_kind
            )
            for label in KINDS
        ]

    def render_modes():
        mode_row.controls = [
            (ft.FilledButton if value == state["mode"] else ft.OutlinedButton)(
                label, data=value, on_click=on_mode
            )
            for value, label in MODES.items()
        ]

    def usb_status(status_text):
        if status_text == "device":
            return "Ready", c["green"]
        if status_text == "unauthorized":
            return "Needs permission", c["red"]
        return "Offline", c["red"]

    def usb_row(device):
        label, color = usb_status(device["status"])
        return ft.Container(
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.SMARTPHONE),
                    ft.Container(ft.Text(f"{device['model']}  ({device['serial']})"), expand=True),
                    ft.Text(label, color=color),
                ],
            ),
            data=device["serial"],
            bgcolor=c["selected"] if device["serial"] == state["usb_selected"] else None,
            border_radius=8,
            padding=10,
            on_click=on_usb_select,
        )

    def fill_usb_list():
        if state["usb"]:
            usb_list.controls = [usb_row(device) for device in state["usb"]]
        else:
            usb_list.controls = [
                ft.Text(
                    "No phone found yet. Plug it in with a USB cable and turn on USB debugging.",
                    color=c["gray"],
                )
            ]
        usb_connect_btn.disabled = state["usb_selected"] is None

    def render_usb():
        fill_usb_list()
        page.update()

    def build_wireless_panel() -> list[ft.Control]:
        return [
            ft.Text("Pair this computer (first time only)", weight=ft.FontWeight.BOLD),
            ft.Row([pair_entry, code_entry, pair_btn]),
            ft.Text("Connect", weight=ft.FontWeight.BOLD),
            ft.Row([connect_entry, connect_btn]),
        ]

    def build_wired_panel() -> list[ft.Control]:
        fill_usb_list()
        return [
            ft.Text("Connect with a USB cable", weight=ft.FontWeight.BOLD),
            ft.Text(
                "Plug in your phone, turn on USB debugging in Developer options, "
                "and tap Allow on the phone if it asks.",
                color=c["gray"],
            ),
            usb_list,
            ft.Row([ft.Container(expand=True), usb_refresh_btn, usb_connect_btn]),
        ]

    def build_connect_card():
        render_modes()
        panel = build_wired_panel() if state["mode"] == "wired" else build_wireless_panel()
        return ft.Container(
            bgcolor=c["card"], border_radius=10, padding=16, expand=True,
            content=ft.Column(
                expand=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[mode_row, ft.Row(spacing=0, controls=[about_btn, settings_btn])],
                    ),
                    ft.Column(
                        expand=True,
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[ft.Column(width=PANEL_WIDTH, spacing=12, controls=panel)],
                    ),
                ],
            ),
        )

    def build_apps_card():
        return ft.Container(
            bgcolor=c["card"], border_radius=10, padding=16, expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            kind_row,
                            ft.Container(expand=True),
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[ft.Text("Total Apps", color=c["gray"]), count_chip],
                            ),
                        ],
                    ),
                    action_bar,
                    list_view,
                ],
            ),
        )

    def card_width():
        inner = (page.window.width or 1000) - 2 * PAGE_PADDING - 2 * 16 - 48
        columns = 4 if inner >= 1000 else 3 if inner >= 650 else 2
        return int((inner - 12 * (columns - 1)) / columns)

    def section(title, cards, expand=False, layout="wrap"):
        shown: list[ft.Control] = [item for item in cards if item is not None]
        body = (
            ft.Column(spacing=8, controls=shown)
            if layout == "column"
            else ft.Row(wrap=True, spacing=8, run_spacing=8, controls=shown)
        )
        return ft.Container(
            bgcolor=c["chip"],
            border_radius=20,
            padding=14,
            expand=expand,
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Text(title, size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    body,
                ],
            ),
        )

    def feature_card(icon, title, subtitle, on_click, tint=None, expand=False, height=None):
        accent = tint or c["blue"]
        return ft.Container(
            bgcolor=c["chip_high"],
            border_radius=20,
            padding=18,
            width=None if expand else card_width(),
            height=height,
            expand=expand,
            on_click=on_click,
            content=ft.Column(
                spacing=12,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            m3_icon_badge(icon, tint=accent, bg=c["card"]),
                            ft.Container(expand=True),
                            ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=c["gray"]),
                        ],
                    ),
                    ft.Column(
                        spacing=3,
                        controls=[
                            ft.Text(title, size=15, weight=ft.FontWeight.W_600, color=c["text"]),
                            ft.Text(subtitle, size=12, color=c["gray"]),
                        ],
                    ),
                ],
            ),
        )

    def _parse_ratio(primary_text, detail_text):
        try:
            total = float(str(primary_text).split()[0])
            usable = float(str(detail_text).split()[0]) if detail_text else 0.0
            if total > 0:
                return max(0.0, min(1.0, usable / total))
        except (ValueError, IndexError):
            pass
        return 0.0

    def m3_pill(icon, text, tint=None, bg=None, icon_size=14, text_size=12, pad_x=10, pad_y=5):
        return ft.Container(
            bgcolor=bg or c["chip_high"],
            border_radius=999,
            padding=ft.Padding.symmetric(horizontal=pad_x, vertical=pad_y),
            content=ft.Row(
                tight=True,
                spacing=6 if icon_size >= 18 else 5,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(icon, size=icon_size, color=tint or c["blue"]),
                    ft.Text(text, size=text_size, weight=ft.FontWeight.W_600 if icon_size >= 18 else ft.FontWeight.W_500, color=c["text"]),
                ],
            ),
        )

    def m3_icon_badge(icon, tint=None, bg=None):
        return ft.Container(
            width=36,
            height=36,
            border_radius=12,
            bgcolor=bg or c["accent_bg"],
            alignment=ft.Alignment(0, 0),
            content=ft.Icon(icon, size=18, color=tint or c["blue"]),
        )

    def m3_bento_card(title, icon, body_controls, tint=None, expand=False, height=None):
        return ft.Container(
            bgcolor=c["chip"],
            border_radius=24,
            padding=18,
            height=height,
            expand=expand if height is None else False,
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            m3_icon_badge(icon, tint=tint),
                            ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=c["gray"]),
                        ],
                    ),
                    *body_controls,
                ],
            ),
        )

    def m3_metric_row(label, value, detail=None):
        row = ft.Row(
            controls=[
                ft.Text(label, size=12, color=c["gray"]),
                ft.Container(expand=True),
                ft.Text(value, size=13, weight=ft.FontWeight.W_600, color=c["text"]),
            ]
        )
        if not detail:
            return row
        return ft.Column(
            spacing=1,
            controls=[
                row,
                ft.Row(
                    controls=[
                        ft.Container(expand=True),
                        ft.Text(
                            detail,
                            size=11,
                            color=c["gray"],
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                    ]
                ),
            ],
        )

    def m3_progress_item(label, value, detail, color):
        ratio = _parse_ratio(value, detail)
        return ft.Column(
            spacing=5,
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(label, size=12, color=c["gray"]),
                        ft.Container(expand=True),
                        ft.Text(value, size=13, weight=ft.FontWeight.BOLD, color=c["text"]),
                    ]
                ),
                ft.ProgressBar(
                    value=ratio,
                    height=8,
                    border_radius=999,
                    color=color,
                    bgcolor=c["chip_high"],
                ),
                ft.Text(detail or "", size=11, color=c["gray"]),
            ],
        )

    def fill_dashboard():
        info = state["info"]
        via_label = "USB" if state["via"] == "wired" else "Wi-Fi"
        device_sub.value = f"{via_label} · {state['device']}"
        device_sub.color = c["gray"]

        if info is None:
            device_name.value = "Reading device info..."
            sections_col.controls = [
                ft.Container(
                    padding=24,
                    alignment=ft.Alignment(0, 0),
                    content=ft.ProgressRing(width=28, height=28, stroke_width=3, color=c["blue"]),
                )
            ]
            return

        device_name.value = info["name"]

        try:
            bat_ratio = max(0.0, min(1.0, int(str(info["battery"]).rstrip("%")) / 100))
        except ValueError:
            bat_ratio = 0.0

        bat_color = c["green"] if info["charging"] else (c["red"] if bat_ratio <= 0.2 else c["blue"])
        bat_icon = ft.Icons.BATTERY_CHARGING_FULL if info["charging"] else ft.Icons.BATTERY_FULL
        lock_icon = ft.Icons.LOCK_OPEN if info["bootloader"] == "Unlocked" else ft.Icons.LOCK

        hero_pills: list[ft.Control] = [
            m3_pill(ft.Icons.CODE, f"API {info['api']}", bg=c["card"]),
            m3_pill(lock_icon, info["bootloader"], bg=c["card"]),
            m3_pill(
                ft.Icons.ADMIN_PANEL_SETTINGS,
                f"Root: {info['root']}",
                tint=c["amber"] if info["root"] == "Yes" else c["gray"],
                bg=c["card"],
            ),
            m3_pill(ft.Icons.TIMER, f"Up {info['uptime']}", bg=c["card"]),
        ]
        if info.get("screen_state"):
            hero_pills.append(m3_pill(ft.Icons.SCREEN_LOCK_PORTRAIT, info["screen_state"], bg=c["card"]))

        hero_controls: list[ft.Control] = [
            ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    m3_icon_badge(ft.Icons.SMARTPHONE, tint=c["blue"], bg=c["card"]),
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            ft.Text(info["name"], size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                            ft.Text(device_sub.value, size=12, color=c["gray"]),
                        ],
                    ),
                    m3_pill(
                        ft.Icons.ANDROID,
                        f"Android {info['android']}",
                        tint=c["green"],
                        bg=c["card"],
                        icon_size=20,
                        text_size=14,
                        pad_x=14,
                        pad_y=8,
                    ),
                ],
            ),
            ft.Row(
                wrap=True,
                spacing=8,
                run_spacing=8,
                controls=hero_pills,
            ),
        ]

        hero_card = ft.Container(
            bgcolor=c["selected"],
            border_radius=28,
            padding=22,
            content=ft.Column(
                spacing=14,
                controls=hero_controls,
            ),
        )

        row_height = 220
        bottom_height = 215

        source_text = info.get("charge_source") or via_label
        source_icon = ft.Icons.USB if "USB" in source_text else (
            ft.Icons.WIFI if "Wi-Fi" in source_text else ft.Icons.POWER
        )

        battery_rows: list[ft.Control] = [m3_metric_row("Temperature", info["temperature"])]
        if info.get("battery_health"):
            battery_rows.append(m3_metric_row("Health", info["battery_health"]))
        if info.get("voltage"):
            battery_rows.append(m3_metric_row("Voltage", info["voltage"]))

        battery_body: list[ft.Control] = [
            ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.END,
                controls=[
                    ft.Text(info["battery"], size=32, weight=ft.FontWeight.BOLD, color=c["text"]),
                    ft.Container(expand=True),
                    m3_pill(source_icon, source_text, tint=c["blue"]),
                    m3_pill(
                        ft.Icons.BOLT if info["charging"] else ft.Icons.POWER_OFF,
                        info["charging_text"],
                        tint=c["green"] if info["charging"] else c["gray"],
                    ),
                ],
            ),
            ft.ProgressBar(
                value=bat_ratio,
                height=10,
                border_radius=999,
                color=bat_color,
                bgcolor=c["chip_high"],
            ),
            *battery_rows,
        ]

        battery_card = m3_bento_card(
            "Battery",
            bat_icon,
            battery_body,
            tint=bat_color,
            height=row_height,
        )
        battery_card.expand = True

        capacity_body: list[ft.Control] = [
            m3_progress_item("Storage", info["storage"], info["storage_exact"], c["blue"]),
            m3_progress_item("Memory (RAM)", info["ram"], info["ram_exact"], c["green"]),
        ]
        capacity_card = m3_bento_card(
            "Storage & Memory",
            ft.Icons.STORAGE,
            capacity_body,
            height=row_height,
        )
        capacity_card.expand = True

        display_body: list[ft.Control] = [
            m3_metric_row("Resolution", info["resolution"]),
            m3_metric_row("Density", info["density"]),
            m3_metric_row("Refresh rate", info["refresh"]),
        ]
        display_card = m3_bento_card(
            "Display",
            ft.Icons.ASPECT_RATIO,
            display_body,
            height=row_height,
        )
        display_card.expand = True

        hardware_rows: list[ft.Control] = [m3_metric_row("Chipset (CPU)", info["chipset"])]
        if info.get("abi"):
            hardware_rows.append(m3_metric_row("ABI", info["abi"]))
        if info.get("cores"):
            hardware_rows.append(m3_metric_row("CPU cores", info["cores"]))
        hardware_rows.append(m3_metric_row("Graphics (GPU)", info["gpu"]))

        hardware_card = m3_bento_card(
            "Hardware",
            ft.Icons.DEVELOPER_BOARD,
            hardware_rows,
            height=bottom_height,
        )
        hardware_card.expand = True

        system_rows: list[ft.Control] = []
        if info.get("build_id"):
            system_rows.append(m3_metric_row("Build", info["build_id"]))
        system_rows.append(m3_metric_row("Security patch", info["patch"]))
        if info.get("selinux"):
            system_rows.append(m3_metric_row("SELinux", info["selinux"]))
        system_rows.append(m3_metric_row("Kernel", info["kernel"], detail=info["kernel_full"]))

        system_card = m3_bento_card(
            "System & OS",
            ft.Icons.SECURITY,
            system_rows,
            height=bottom_height,
        )
        system_card.expand = True

        dashboard_col.scroll = ft.ScrollMode.AUTO
        sections_col.controls = [
            hero_card,
            ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[battery_card, capacity_card, display_card],
            ),
            ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[hardware_card, system_card],
            ),
        ]

    def tab_width(label):
        return max(80, 12 + 9 * len(label))

    def render_tabs():
        tab_row.controls = [
            ft.Container(
                data=name,
                width=tab_width(label),
                on_click=on_tab,
                content=ft.Column(
                    spacing=6,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            label,
                            weight=ft.FontWeight.BOLD,
                            color=c["blue"] if state["screen"] == name else c["gray"],
                        ),
                        ft.Container(
                            height=3,
                            width=tab_width(label),
                            border_radius=2,
                            bgcolor=c["blue"] if state["screen"] == name else None,
                        ),
                    ],
                ),
            )
            for name, label in TABS.items()
        ]

    def tabs_header():
        render_tabs()
        return ft.Column(
            spacing=12,
            controls=[
                ft.Row(
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                ),
                tab_row,
            ],
        )

    def build_dashboard_card():
        fill_dashboard()
        dashboard_col.controls = [sections_col]
        return ft.Container(
            bgcolor=c["card"],
            border_radius=24,
            padding=18,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    tabs_header(),
                    dashboard_col,
                ],
            ),
        )

    def build_tools_card():
        tools = sorted(
            [
                ("App lists", ft.Icons.APPS, "Browse all, user and system apps", on_open_apps, c["blue"]),
                ("Animation scales", ft.Icons.ANIMATION, "Speed up or slow down animations", on_open_animations, c["amber"]),
                ("Display", ft.Icons.ASPECT_RATIO, "Change resolution and density", on_open_display, c["blue"]),
                ("Log viewer", ft.Icons.ARTICLE_OUTLINED, "Stream device and event logs", on_open_logs, c["blue"]),
                ("Screen timeout", ft.Icons.TIMER_OUTLINED, "Set screen-off delay in minutes", on_open_timeout, c["green"]),
                ("System cleaner", ft.Icons.CLEANING_SERVICES, "Trim all app caches globally", on_global_clean, c["red"]),
            ],
            key=lambda tool: tool[0].lower(),
        )
        rows_ui: list[ft.Control] = []
        for i in range(0, len(tools), 3):
            rows_ui.append(
                ft.Row(
                    spacing=12,
                    controls=[
                        feature_card(icon, title, subtitle, handler, tint=tint, expand=True, height=176)
                        for title, icon, subtitle, handler, tint in tools[i : i + 3]
                    ],
                )
            )

        grid_box = ft.Container(
            bgcolor=c["chip"],
            border_radius=20,
            padding=14,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                alignment=ft.MainAxisAlignment.CENTER,
                controls=rows_ui,
            ),
        )

        return ft.Container(
            bgcolor=c["card"],
            border_radius=24,
            padding=18,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    tabs_header(),
                    grid_box,
                ],
            ),
        )

    def toggle_card(icon, title, switch, expand=False, height=None):
        active = bool(switch.value)
        return ft.Container(
            bgcolor=c["selected"] if active else c["chip_high"],
            border_radius=16,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            width=None if expand else max(180, int(card_width() * 0.88)),
            height=height,
            expand=expand,
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    m3_icon_badge(
                        icon,
                        tint=c["blue"] if active else c["gray"],
                        bg=c["card"],
                    ),
                    ft.Container(
                        ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=c["text"]),
                        expand=True,
                    ),
                    switch,
                ],
            ),
        )

    def slider_card(icon, title, value_text, slider):
        value_text.size = 12
        value_text.weight = ft.FontWeight.W_600
        value_text.color = c["blue"]
        return ft.Container(
            bgcolor=c["chip_high"],
            border_radius=14,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            content=ft.Column(
                spacing=0,
                tight=True,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=6,
                        controls=[
                            ft.Icon(icon, size=15, color=c["blue"]),
                            ft.Container(
                                ft.Text(title, size=12, weight=ft.FontWeight.W_500, color=c["gray"]),
                                expand=True,
                            ),
                            ft.Container(
                                bgcolor=c["card"],
                                border_radius=999,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                content=value_text,
                            ),
                        ],
                    ),
                    slider,
                ],
            ),
        )

    def shortcut_card(icon, title, on_click, tint=None):
        accent = tint or c["blue"]
        return ft.Container(
            bgcolor=c["chip_high"],
            border_radius=16,
            height=76,
            expand=True,
            padding=ft.Padding.symmetric(horizontal=8, vertical=8),
            on_click=on_click,
            content=ft.Column(
                spacing=5,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(icon, size=22, color=accent),
                    ft.Text(
                        title,
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=c["text"],
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
            ),
        )

    def build_control_card():
        connectivity = ft.Container(
            bgcolor=c["chip"],
            border_radius=20,
            padding=12,
            content=ft.Column(
                spacing=8,
                tight=True,
                controls=[
                    ft.Text("Connectivity", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    ft.Row(
                        spacing=8,
                        controls=[
                            toggle_card(ft.Icons.WIFI, "Wi-Fi", wifi_switch, expand=True, height=50),
                            toggle_card(ft.Icons.BLUETOOTH, "Bluetooth", bluetooth_switch, expand=True, height=50),
                            toggle_card(ft.Icons.AIRPLANEMODE_ACTIVE, "Airplane mode", airplane_switch, expand=True, height=50),
                        ],
                    ),
                ],
            ),
        )

        mid_panel_height = 204
        mid_card_height = 60

        sliders_col = ft.Container(
            bgcolor=c["chip"],
            border_radius=20,
            padding=12,
            height=mid_panel_height,
            expand=True,
            content=ft.Column(
                spacing=8,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text("Brightness & volume", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    slider_card(ft.Icons.BRIGHTNESS_6, "Brightness", brightness_text, brightness_slider),
                    slider_card(ft.Icons.VOLUME_UP, "Volume", volume_text, volume_slider),
                ],
            ),
        )

        feedback_col = ft.Container(
            bgcolor=c["chip"],
            border_radius=20,
            padding=12,
            height=mid_panel_height,
            expand=True,
            content=ft.Column(
                spacing=8,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text("Display & device", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    ft.Row(
                        spacing=8,
                        controls=[
                            toggle_card(ft.Icons.FILTER_B_AND_W, "Grayscale filter", grayscale_switch, expand=True, height=mid_card_height),
                            toggle_card(ft.Icons.VIBRATION, "Disable vibration", vibration_switch, expand=True, height=mid_card_height),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            toggle_card(ft.Icons.SCREEN_ROTATION, "Auto-rotate", rotate_switch, expand=True, height=mid_card_height),
                            toggle_card(ft.Icons.BATTERY_STD, "Stay awake", stay_awake_switch, expand=True, height=mid_card_height),
                        ],
                    ),
                ],
            ),
        )

        shortcut_rows: list[list[ft.Control]] = [
            [
                shortcut_card(ft.Icons.ARROW_BACK, "Back", on_back_key),
                shortcut_card(ft.Icons.HOME, "Home", on_home),
                shortcut_card(ft.Icons.HISTORY, "Recents", on_recents),
                shortcut_card(ft.Icons.SCREENSHOT, "Screenshot", on_screenshot),
                shortcut_card(ft.Icons.SETTINGS, "Settings", on_launch_settings),
            ],
            [
                shortcut_card(ft.Icons.VOLUME_OFF, "Mute", on_media_mute),
                shortcut_card(ft.Icons.NOTIFICATIONS, "Shade", on_expand_notifications),
                shortcut_card(ft.Icons.TUNE, "Quick tiles", on_expand_qs),
                shortcut_card(ft.Icons.LIGHT_MODE, "Wake", on_wake_screen, tint=c["amber"]),
                shortcut_card(ft.Icons.LOCK, "Lock", on_lock_screen),
            ],
            [
                shortcut_card(ft.Icons.SKIP_PREVIOUS, "Prev", on_media_prev),
                shortcut_card(ft.Icons.PLAY_ARROW, "Play/Pause", on_media_play_pause),
                shortcut_card(ft.Icons.SKIP_NEXT, "Next", on_media_next),
                shortcut_card(ft.Icons.RESTART_ALT, "Reboot", on_reboot, tint=c["amber"]),
                shortcut_card(ft.Icons.POWER_SETTINGS_NEW, "Shut down", on_shutdown, tint=c["red"]),
            ],
        ]

        shortcut_controls: list[ft.Control] = [
            ft.Text("Shortcuts", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
        ]
        for row in shortcut_rows:
            shortcut_controls.append(ft.Row(spacing=8, controls=row))

        shortcuts = ft.Container(
            bgcolor=c["chip"],
            border_radius=20,
            padding=12,
            content=ft.Column(
                spacing=8,
                tight=True,
                controls=shortcut_controls,
            ),
        )

        return ft.Container(
            bgcolor=c["card"],
            border_radius=24,
            padding=14,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    tabs_header(),
                    connectivity,
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[feedback_col, sliders_col],
                    ),
                    shortcuts,
                ],
            ),
        )

    def fill_display():
        info = state["display"]
        display_default.color = c["gray"]

        if info is None:
            display_default.value = "Reading display settings..."
            display_current.value = ""
            return

        display_default.value = f"Default: {info['default_size']} · {info['default_density']} dpi"
        display_current.value = f"Current: {info['size']} · {info['density']} dpi"

    def build_display_card():
        fill_display()
        return ft.Container(
            bgcolor=c["card"], border_radius=10, padding=16, expand=True,
            content=ft.Column(
                expand=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    ft.Column(
                        expand=True,
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Column(
                                width=PANEL_WIDTH,
                                spacing=16,
                                controls=[
                                    ft.Text("Resolution & density", size=22, weight=ft.FontWeight.BOLD),
                                    ft.Column(spacing=2, controls=[display_default, display_current]),
                                    ft.Text("Resolution", weight=ft.FontWeight.BOLD),
                                    ft.Row(
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[width_entry, ft.Text("×"), height_entry],
                                    ),
                                    ft.Text("Density", weight=ft.FontWeight.BOLD),
                                    dpi_entry,
                                    ft.Row([display_apply_btn, display_reset_btn]),
                                    ft.Text(
                                        "Changes apply to the whole phone right away. Use Reset to default to go back.",
                                        size=12,
                                        color=c["gray"],
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        )

    def build_timeout_card():
        return ft.Container(
            bgcolor=c["card"], border_radius=10, padding=16, expand=True,
            content=ft.Column(
                expand=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    ft.Column(
                        expand=True,
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Column(
                                width=PANEL_WIDTH,
                                spacing=16,
                                controls=[
                                    ft.Text("Screen timeout", size=22, weight=ft.FontWeight.BOLD),
                                    timeout_current,
                                    timeout_row,
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        )

    def build_animations_card():
        controls: list[ft.Control] = [
            ft.Text("Animation scales", size=22, weight=ft.FontWeight.BOLD),
            ft.Text(
                "0.0x turns animations off, lower values speed them up, and higher values slow them down.",
                size=12,
                color=c["gray"],
            ),
            ft.Column(
                spacing=0,
                controls=[
                    ft.Row(
                        controls=[
                            ft.Container(ft.Text("Animation scale", weight=ft.FontWeight.BOLD), expand=True),
                            animation_text,
                        ]
                    ),
                    ft.Row(controls=[animation_slider]),
                ],
            ),
            ft.Row([animation_reset_btn]),
        ]

        return ft.Container(
            bgcolor=c["card"], border_radius=10, padding=16, expand=True,
            content=ft.Column(
                expand=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    ft.Column(
                        expand=True,
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[ft.Column(width=PANEL_WIDTH, spacing=16, controls=controls)],
                    ),
                ],
            ),
        )

    def build_logs_card():
        return ft.Container(
            bgcolor=c["card"], border_radius=10, padding=16, expand=True,
            content=ft.Column(
                expand=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[log_toggle_btn, log_buffer_dd, log_level_dd, log_search_field, log_clear_btn],
                    ),
                    ft.Container(
                        bgcolor=c["chip"],
                        border_radius=12,
                        padding=10,
                        expand=True,
                        content=log_list,
                    ),
                ],
            ),
        )

    def render_screen():
        builders = {
            "connect": build_connect_card,
            "dashboard": build_dashboard_card,
            "tools": build_tools_card,
            "control": build_control_card,
            "animations": build_animations_card,
            "apps": build_apps_card,
            "display": build_display_card,
            "logs": build_logs_card,
            "timeout": build_timeout_card,
        }
        page.clean()
        page.add(builders[state["screen"]](), status)

    def show_connect_screen():
        state["screen"] = "connect"
        render_screen()

    def show_dashboard_screen():
        state["screen"] = "dashboard"
        render_screen()

    def show_tools_screen():
        state["screen"] = "tools"
        render_screen()

    def show_control_screen():
        state["screen"] = "control"
        render_screen()

    def show_animations_screen():
        state["screen"] = "animations"
        render_screen()

    def show_apps_screen():
        state["screen"] = "apps"
        render_kinds()
        render_screen()

    def show_display_screen():
        state["screen"] = "display"
        render_screen()

    def show_timeout_screen():
        state["screen"] = "timeout"
        render_screen()

    def render_theme_buttons():
        theme_row.controls = [
            (ft.FilledButton if value == settings["theme"] else ft.OutlinedButton)(
                label, data=value, on_click=on_theme
            )
            for value, label in THEME_LABELS.items()
        ]

    def on_theme(e):
        settings["theme"] = e.control.data
        saved = save_settings(settings)
        apply_theme()
        render_screen()
        render_theme_buttons()
        page.update()
        if not saved:
            set_status("Couldn't save your settings.", "red")

    def on_brightness_change(e):
        if settings["theme"] == "auto":
            apply_theme()
            render_screen()
            page.update()

    def open_about(e):
        page.show_dialog(
            ft.AlertDialog(
                title=ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Image(src="adbtool.png", width=48, height=48, fit=ft.BoxFit.CONTAIN),
                        ft.Column(
                            tight=True,
                            spacing=2,
                            controls=[
                                ft.Text("ADB Tool", size=18, weight=ft.FontWeight.BOLD),
                                ft.Text("Manage Android devices over USB or Wi-Fi.", size=12, color=c["gray"]),
                            ],
                        ),
                    ],
                ),
                content=ft.Container(
                    width=380,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        controls=[
                            ft.Text("Developer", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                            ft.Text("Byry", weight=ft.FontWeight.W_600),
                            ft.Text("Socials", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                            ft.Text("GitHub: https://github.com/byry2535", size=12, selectable=True),
                            ft.Text("Facebook: https://www.facebook.com/byry2535", size=12, selectable=True),
                            ft.Text("Gmail: byry2535@gmail.com", size=12, selectable=True),
                        ],
                    ),
                ),
                actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog())],
            )
        )

    def open_settings(e):
        render_theme_buttons()
        page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Settings"),
                content=ft.Container(
                    width=380,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        controls=[ft.Text("Theme", weight=ft.FontWeight.BOLD), theme_row],
                    ),
                ),
                actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog())],
            )
        )

    async def load_packages():
        device = state["device"]
        if not device:
            return

        kind = KINDS[state["kind"]]
        set_status("Loading apps...")
        result, error = await run(lambda: get_packages(device, kind))
        set_status("")

        if state["device"] != device:
            return

        if result is None:
            show_alert("Couldn't load apps", error or "Something went wrong.")
            return

        state["packages"] = sorted(result)
        render_packages()

    async def on_kind(e):
        state["kind"] = e.control.data
        render_kinds()
        page.update()
        await load_packages()

    async def enter_dashboard():
        state["packages"] = []
        state["info"] = None
        list_view.controls = []
        count_number.value = "0"
        connected_label.value = "●  Connected via USB" if state["via"] == "wired" else "●  Connected via Wi-Fi"
        show_dashboard_screen()
        start_watcher()
        await load_info()

    async def load_info():
        device = state["device"]
        if not device:
            return

        result, error = await run(lambda: get_device_info(device))

        if state["device"] != device:
            return

        if result is None:
            show_alert("Couldn't read device info", error or "Something went wrong.")
            return

        state["info"] = result
        if state["screen"] == "dashboard":
            fill_dashboard()
            page.update()

    def start_watcher():
        if state["watcher"] is not None:
            state["watcher"].cancel()
        state["watcher"] = asyncio.create_task(watch_device())

    async def watch_device():
        device = state["device"]

        while state["device"] == device:
            await asyncio.sleep(3)
            if state["device"] != device:
                return

            online, error = await run(lambda: is_device_online(device))
            if state["device"] != device:
                return

            if error is None and not online:
                await handle_lost()
                return

    async def handle_lost():
        stop_logcat()
        state["device"] = None
        state["packages"] = []
        state["info"] = None
        set_status("")
        show_connect_screen()
        show_alert(
            "Device disconnected",
            "The connection to your phone was lost. Check the cable or Wi-Fi, then connect again.",
        )
        if state["mode"] == "wired":
            await refresh_usb()

    async def on_open_apps(e):
        state["selection"] = set()
        update_action_bar()
        show_apps_screen()
        await load_packages()

    async def confirm_dialog(title, message):
        loop = asyncio.get_running_loop()
        decision = loop.create_future()

        def resolve(value):
            if not decision.done():
                decision.set_result(value)

        def answer(value):
            def handler(e):
                page.pop_dialog()
                loop.call_soon_threadsafe(resolve, value)
            return handler

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(title),
                content=ft.Container(width=380, content=ft.Text(message)),
                actions=[
                    ft.TextButton("Cancel", on_click=answer(False)),
                    ft.FilledButton("Continue", bgcolor=c["red"], on_click=answer(True)),
                ],
            )
        )
        return await decision

    def apps_text(count):
        return f"{count} app" if count == 1 else f"{count} apps"

    async def apply_to_selection(title, action):
        device = state["device"]
        packages = sorted(state["selection"])
        outcomes = []

        for index, package in enumerate(packages, start=1):
            set_status(f"{title} ({index} of {len(packages)})...")
            result, error = await run(lambda: action(device, package))
            ok, output = result if result is not None else (False, error or "")
            outcomes.append((package, ok, output))

        set_status("")
        return outcomes

    async def run_app_action(title, action, confirm=None, refresh=False, protect=False):
        if not state["device"] or not state["selection"]:
            return

        packages = sorted(state["selection"])

        if protect:
            blocked = [package for package in packages if package in PROTECTED_PACKAGES]
            if blocked:
                show_alert(
                    "Protected app",
                    "These apps keep the phone working, so they can't be changed from here.",
                    detail="\n".join(blocked),
                )
                return

        if confirm and not await confirm_dialog(title, confirm.format(count=apps_text(len(packages)))):
            return

        outcomes = await apply_to_selection(title, action)
        failed = [(package, output) for package, ok, output in outcomes if not ok]

        if failed:
            show_alert(
                f"{title} failed for {apps_text(len(failed))}",
                "The phone refused some of the changes.",
                detail="\n".join(f"{package}: {output or 'no details'}" for package, output in failed[:5]),
            )
        else:
            set_status(f"{title}: done for {apps_text(len(packages))}.", "green")

        if refresh:
            await load_packages()

    async def on_force_stop(e):
        await run_app_action("Force stop", force_stop)

    async def on_clear_cache(e):
        await run_app_action("Clear cache", clear_cache)

    async def on_clear_data(e):
        await run_app_action(
            "Clear data",
            clear_data,
            confirm="Clear all data for {count}? This deletes their logins, settings and saved files and can't be undone.",
            protect=True,
        )

    async def on_disable(e):
        await run_app_action(
            "Disable",
            disable_app,
            confirm="Disable {count}? You can turn them back on from the Disabled list.",
            refresh=True,
            protect=True,
        )

    async def on_uninstall(e):
        await run_app_action(
            "Uninstall (app & data)",
            uninstall_app,
            confirm="Uninstall {count} along with their data? User apps are removed completely. Built-in apps are removed for your account only.",
            refresh=True,
            protect=True,
        )

    def on_clear_selection(e):
        state["selection"] = set()
        for row in rows.values():
            row.bgcolor = None
        update_action_bar()
        page.update()

    async def on_open_display(e):
        state["display"] = None
        show_display_screen()
        await load_display()

    async def load_display():
        device = state["device"]
        if not device:
            return

        result, error = await run(lambda: get_display(device))

        if state["device"] != device:
            return

        if result is None:
            show_alert("Couldn't read display settings", error or "The phone didn't report its display settings.")
            return

        state["display"] = result
        width, _, height = result["size"].partition("x")
        width_entry.value = width
        height_entry.value = height
        dpi_entry.value = result["density"]
        if state["screen"] == "display":
            fill_display()
            page.update()

    async def on_display_apply(e):
        device = state["device"]
        previous = state["display"]
        if not device or previous is None:
            return

        width = (width_entry.value or "").strip()
        height = (height_entry.value or "").strip()
        dpi = (dpi_entry.value or "").strip()

        valid = width.isdigit() and height.isdigit() and dpi.isdigit()
        if valid:
            valid = 200 <= int(width) <= 10000 and 200 <= int(height) <= 10000 and 72 <= int(dpi) <= 1000

        if not valid:
            show_alert(
                "Check the values",
                "Width and height must be numbers between 200 and 10000, and density between 72 and 1000.",
            )
            return

        width, height, dpi = str(int(width)), str(int(height)), str(int(dpi))
        new_size = f"{width}x{height}"
        if new_size == previous["size"] and dpi == previous["density"]:
            set_status("Those are already the current values.")
            return

        display_apply_btn.disabled = True
        set_status("Applying...")
        page.update()

        output, error = await run(
            lambda: apply_display(
                device,
                new_size if new_size != previous["size"] else None,
                dpi if dpi != previous["density"] else None,
            )
        )
        fresh, _ = await run(lambda: get_display(device))
        set_status("")

        applied = fresh is not None and fresh["size"] == new_size and fresh["density"] == dpi

        if error is not None or not applied:
            await run(lambda: restore_display(device, previous))
            await load_display()
            display_apply_btn.disabled = False
            page.update()
            show_alert(
                "The phone didn't accept those values",
                error or "Try values closer to the default ones.",
                detail=output or None,
            )
            return

        await load_display()
        display_apply_btn.disabled = False
        set_status("Applied.", "green")

    async def on_display_reset(e):
        device = state["device"]
        if not device:
            return

        display_reset_btn.disabled = True
        set_status("Resetting...")
        page.update()

        result, error = await run(lambda: reset_display(device))
        set_status("")
        await load_display()
        display_reset_btn.disabled = False
        page.update()

        if error is not None:
            show_alert("Couldn't reset", error)

    def format_animation_label(value):
        rounded = round(min(10.0, max(0.0, value)), 1)
        return "0.0x (Off)" if rounded == 0.0 else f"{rounded:.1f}x"

    def apply_animations(scales):
        values = [min(10.0, max(0.0, v)) for v in scales.values()]
        value = values[0] if values else 1.0
        animation_slider.value = value
        animation_text.value = format_animation_label(value)

    async def load_animations():
        device = state["device"]
        if not device:
            return

        result, error = await run(lambda: get_animation_scales(device))

        if state["device"] != device:
            return

        if result is None:
            show_alert("Couldn't read the animation scales", error or "The phone didn't report its settings.")
            return

        apply_animations(result)
        page.update()

    async def on_open_animations(e):
        show_animations_screen()
        await load_animations()

    def on_animation_slide(e):
        animation_text.value = format_animation_label(animation_slider.value or 0.0)
        page.update()

    async def on_animation_set(e):
        device = state["device"]
        if not device:
            return

        value = round(animation_slider.value or 0.0, 1)
        result, error = await run(lambda: set_all_animation_scales(device, value))

        if result is None:
            show_alert("Couldn't change the animation scale", error or "The phone refused the new value.")
        else:
            set_status(f"Animation scale set to {format_animation_label(value)}.", "green")

    async def on_animation_reset(e):
        device = state["device"]
        if not device:
            return

        result, error = await run(lambda: reset_animation_scales(device))
        await load_animations()

        if result is None:
            show_alert("Couldn't reset the animation scales", error or "The phone refused the change.")
        else:
            set_status("Animation scale reset to 1.0x.", "green")

    def format_timeout_minutes(ms):
        minutes = ms // 60_000
        return f"{minutes}min" if minutes == 1 else f"{minutes}mins"

    def render_timeout_buttons(active_ms):
        timeout_current.value = (
            f"Current: {format_timeout_minutes(active_ms)}" if active_ms else "Current: Unknown"
        )
        timeout_row.controls = [
            (ft.FilledButton if ms == active_ms else ft.OutlinedButton)(
                label, data=ms, on_click=on_set_timeout
            )
            for label, ms in TIMEOUT_PRESETS
        ]

    async def on_open_timeout(e):
        device = state["device"]
        if not device:
            return
        show_timeout_screen()
        ms, error = await run(lambda: get_screen_timeout(device))
        if error:
            show_alert("Couldn't read screen timeout", error)
            return
        render_timeout_buttons(ms)
        page.update()

    async def on_set_timeout(e):
        device = state["device"]
        if not device:
            return
        ms = e.control.data
        _, error = await run(lambda: set_screen_timeout(device, ms))
        if error:
            show_alert("Couldn't set screen timeout", error)
            return
        render_timeout_buttons(ms)
        set_status(f"Screen timeout set to {format_timeout_minutes(ms)}.", "green")

    async def on_screenshot(e):
        device = state["device"]
        if not device:
            return
        set_status("Taking screenshot...")
        path, error = await run(lambda: take_screenshot(device))
        if error:
            set_status("")
            show_alert("Screenshot failed", error)
        else:
            set_status(f"Saved: {path}", "green")

    async def on_global_clean(e):
        device = state["device"]
        if not device:
            return
        if not await confirm_dialog("System cleaner", "Clear cached files across all apps?"):
            return
        set_status("Clearing global cache...")
        _, error = await run(lambda: clear_global_cache(device))
        if error:
            set_status("")
            show_alert("System cleaner failed", error)
        else:
            set_status("Global cache cleared.", "green")

    def stop_logcat():
        state["log_running"] = False
        task = state.get("log_task")
        if task is not None and not task.done():
            task.cancel()
        state["log_task"] = None

        proc = state.get("log_proc")
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            state["log_proc"] = None

        log_toggle_btn.content = "Start"
        log_toggle_btn.icon = ft.Icons.PLAY_ARROW

    def filtered_log_lines():
        query = (state.get("log_query") or "").strip().lower()
        if not query:
            return state["log_lines"]
        return [line for line in state["log_lines"] if query in line.lower()]

    def sync_log_controls():
        log_list.controls = [
            ft.Text(line, font_family="Consolas", size=11, color=c["text"], selectable=True)
            for line in filtered_log_lines()
        ]

    def on_log_search_change(e):
        state["log_query"] = log_search_field.value or ""
        if state["screen"] == "logs":
            sync_log_controls()
            page.update()

    async def pump_logcat(proc):
        batch: list[str] = []
        try:
            while state["log_running"] and proc.poll() is None:
                line = await asyncio.to_thread(proc.stdout.readline) if proc.stdout else ""
                if line:
                    batch.append(line.rstrip("\r\n"))
                if len(batch) >= 25 or (not line and batch):
                    state["log_lines"].extend(batch)
                    state["log_lines"] = state["log_lines"][-1500:]
                    batch.clear()
                    if state["screen"] == "logs":
                        sync_log_controls()
                        page.update()
                elif not line:
                    await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            pass
        finally:
            if batch:
                state["log_lines"].extend(batch)
                state["log_lines"] = state["log_lines"][-1500:]
            stop_logcat()
            if state["screen"] == "logs":
                sync_log_controls()
                page.update()

    async def on_open_logs(e):
        state["screen"] = "logs"
        sync_log_controls()
        render_screen()

    async def on_toggle_logcat(e):
        if state["log_running"]:
            stop_logcat()
            page.update()
            return

        device = state["device"]
        if not device:
            return

        state["log_buffer"] = log_buffer_dd.value or "main,events"
        state["log_level"] = log_level_dd.value or "I"
        proc, error = await run(lambda: start_logcat(device, state["log_buffer"], state["log_level"]))
        if error or proc is None:
            show_alert("Couldn't start log viewer", error or "ADB logcat failed to start.")
            return

        state["log_proc"] = proc
        state["log_running"] = True
        log_toggle_btn.content = "Stop"
        log_toggle_btn.icon = ft.Icons.STOP
        state["log_task"] = asyncio.create_task(pump_logcat(proc))
        page.update()

    async def on_clear_logs(e):
        device = state["device"]
        if not device:
            return
        ok, output = await run(lambda: clear_logcat(device))
        state["log_lines"].clear()
        sync_log_controls()
        page.update()
        if ok:
            set_status("Cleared device logs.", "green")
        else:
            show_alert("Couldn't clear logs", output or "ADB rejected logcat -c.")

    async def on_back(e):
        stop_logcat()
        show_tools_screen()

    async def on_tab(e):
        if e.control.data == "dashboard":
            show_dashboard_screen()
            await load_info()
        elif e.control.data == "control":
            show_control_screen()
            await load_controls()
        else:
            show_tools_screen()

    def apply_controls(info):
        state["controls"] = info
        wifi_switch.value = info["wifi"]
        bluetooth_switch.value = info["bluetooth"]
        airplane_switch.value = info["airplane"]
        grayscale_switch.value = info["grayscale"]
        vibration_switch.value = info["vibration_off"]
        rotate_switch.value = info["auto_rotate"]
        stay_awake_switch.value = info["stay_awake"]

        for slider, label, key in (
            (brightness_slider, brightness_text, "brightness"),
            (volume_slider, volume_text, "volume"),
        ):
            value = info[key]
            slider.disabled = value is None
            if value is None:
                label.value = "N/A"
            else:
                slider.value = value
                label.value = f"{value}%"

    async def load_controls():
        device = state["device"]
        if not device:
            return

        result, error = await run(lambda: get_controls(device))

        if state["device"] != device:
            return

        if result is None:
            show_alert("Couldn't read the phone's controls", error or "The phone didn't report its settings.")
            return

        apply_controls(result)
        if state["screen"] == "control":
            render_screen()
        else:
            page.update()

    async def run_toggle(switch, key, action, title):
        device = state["device"]
        if not device:
            return

        wanted = bool(switch.value)
        if state["via"] == "wireless" and ((key == "wifi" and not wanted) or (key == "airplane" and wanted)):
            switch.value = not wanted
            page.update()
            show_alert(
                "This would disconnect you",
                "You're connected over Wi-Fi, so turning it off would cut the connection. Connect with a USB cable first.",
            )
            return

        switch.disabled = True
        page.update()

        output, error = await run(lambda: action(device, wanted))
        if key in ("wifi", "bluetooth", "airplane"):
            await asyncio.sleep(1.5)
        fresh, _ = await run(lambda: get_controls(device))

        switch.disabled = False
        if fresh is not None:
            apply_controls(fresh)
        page.update()

        if error is not None or (fresh is not None and fresh[key] != wanted):
            show_alert(
                f"Couldn't change {title}",
                error or "The phone didn't accept the change.",
                detail=output or None,
            )

    async def on_wifi(e):
        await run_toggle(wifi_switch, "wifi", set_wifi, "Wi-Fi")

    async def on_bluetooth(e):
        await run_toggle(bluetooth_switch, "bluetooth", set_bluetooth, "Bluetooth")

    async def on_airplane(e):
        await run_toggle(airplane_switch, "airplane", set_airplane, "airplane mode")

    async def on_grayscale(e):
        await run_toggle(grayscale_switch, "grayscale", set_grayscale, "the grayscale filter")

    async def on_vibration(e):
        await run_toggle(vibration_switch, "vibration_off", set_vibration_off, "vibration")

    async def on_rotate(e):
        await run_toggle(rotate_switch, "auto_rotate", set_auto_rotate, "auto-rotate")

    async def on_stay_awake(e):
        await run_toggle(stay_awake_switch, "stay_awake", set_stay_awake, "stay awake")

    async def on_inspect_package(e):
        device = state["device"]
        if not device or len(state["selection"]) != 1:
            return
        pkg = next(iter(state["selection"]))
        set_status(f"Inspecting {pkg}...")
        info, error = await run(lambda: get_package_inspector(device, pkg))
        set_status("")
        if error or not info:
            show_alert("Inspector failed", error or f"Couldn't read details for {pkg}.")
            return
        perms = "\n".join(info["permissions"][:60]) or "None listed"
        detail = (
            f"Version: {info['version_name']} ({info['version_code']})\n"
            f"Installed: {info['first_install']}\n"
            f"Updated: {info['last_update']}\n\n"
            f"Granted permissions ({len(info['permissions'])}):\n{perms}"
        )
        show_alert(info["package"], "Package summary", detail=detail)

    async def on_media_play_pause(e):
        if state["device"]:
            await run(lambda: media_play_pause(state["device"]))
            set_status("Sent Play/Pause.")

    async def on_media_prev(e):
        if state["device"]:
            await run(lambda: media_previous(state["device"]))
            set_status("Sent Previous track.")

    async def on_media_next(e):
        if state["device"]:
            await run(lambda: media_next(state["device"]))
            set_status("Sent Next track.")

    async def on_media_mute(e):
        if state["device"]:
            await run(lambda: media_mute(state["device"]))
            set_status("Toggled Mute.")

    async def on_expand_notifications(e):
        device = state["device"]
        if not device:
            return
        out, error = await run(lambda: expand_notifications(device))
        if error or (out and "Error" in out):
            show_alert("Couldn't expand shade", error or out)
        else:
            set_status("Expanded notifications.")

    async def on_expand_qs(e):
        device = state["device"]
        if not device:
            return
        out, error = await run(lambda: expand_quick_settings(device))
        if error or (out and "Error" in out):
            show_alert("Couldn't expand Quick Settings", error or out)
        else:
            set_status("Expanded Quick Settings.")

    def on_brightness_slide(e):
        brightness_text.value = f"{round(brightness_slider.value or 0)}%"
        brightness_text.update()

    async def on_brightness_set(e):
        device = state["device"]
        if not device:
            return

        percent = round(brightness_slider.value or 0)
        out, error = await run(lambda: set_brightness_percent(device, percent))
        if error:
            show_alert("Couldn't change brightness", error, detail=out or None)
            return

        fresh, _ = await run(lambda: get_controls(device))
        if fresh is not None:
            apply_controls(fresh)
            page.update()
        set_status(f"Brightness set to {percent}%.", "green")

    def on_volume_slide(e):
        volume_text.value = f"{round(volume_slider.value or 0)}%"
        volume_text.update()

    async def on_volume_set(e):
        device = state["device"]
        info = state["controls"] or {}
        if not device:
            return

        percent = round(volume_slider.value or 0)
        maximum = info.get("volume_max") or 15
        out, error = await run(lambda: set_volume_percent(device, percent, maximum))
        if error:
            show_alert("Couldn't change volume", error, detail=out or None)
            return

        fresh, _ = await run(lambda: get_controls(device))
        if fresh is not None:
            apply_controls(fresh)
            page.update()
        set_status(f"Volume set to {percent}%.", "green")

    async def on_recents(e):
        device = state["device"]
        if not device:
            return

        await run(lambda: press_recents(device))
        set_status("Opened the recent apps screen.")

    async def on_home(e):
        device = state["device"]
        if not device:
            return
        _, error = await run(lambda: press_home(device))
        if error:
            show_alert("Couldn't go home", error)
        else:
            set_status("Went to Home screen.")

    async def on_back_key(e):
        device = state["device"]
        if not device:
            return
        _, error = await run(lambda: press_back(device))
        if error:
            show_alert("Couldn't press Back", error)
        else:
            set_status("Sent Back key.")

    async def on_wake_screen(e):
        device = state["device"]
        if not device:
            return
        _, error = await run(lambda: wake_screen(device))
        if error:
            show_alert("Couldn't wake screen", error)
        else:
            set_status("Woke the screen.")

    async def on_launch_settings(e):
        device = state["device"]
        if not device:
            return

        await run(lambda: launch_phone_settings(device))
        set_status("Opened Settings on the phone.")

    async def on_lock_screen(e):
        device = state["device"]
        if not device:
            return

        _, error = await run(lambda: lock_screen(device))
        if error:
            show_alert("Couldn't lock screen", error)
        else:
            set_status("Locked the screen.")

    async def on_reboot(e):
        device = state["device"]
        if not device:
            return
        if not await confirm_dialog("Reboot phone", "Restart the connected phone now?"):
            return

        _, error = await run(lambda: reboot_phone(device))
        if error:
            show_alert("Couldn't reboot", error)
        else:
            set_status("Rebooting phone...")

    async def on_shutdown(e):
        device = state["device"]
        if not device:
            return
        if not await confirm_dialog("Shut down phone", "Power off the connected phone now?"):
            return

        _, error = await run(lambda: shutdown_phone(device))
        if error:
            show_alert("Couldn't shut down", error)
        else:
            set_status("Shutting down phone...")

    async def refresh_usb():
        set_status("Looking for phones...")
        result, error = await run(get_usb_devices)
        set_status("")

        if result is None:
            show_alert("Couldn't look for phones", error or "Something went wrong.")
            return False

        state["usb"] = result
        serials = [device["serial"] for device in result]
        if state["usb_selected"] not in serials:
            state["usb_selected"] = serials[0] if len(serials) == 1 else None
        render_usb()
        return True

    async def on_mode(e):
        state["mode"] = e.control.data
        show_connect_screen()
        if state["mode"] == "wired":
            await refresh_usb()

    def on_usb_select(e):
        state["usb_selected"] = e.control.data
        render_usb()

    async def on_refresh(e):
        await refresh_usb()

    async def on_wired_connect(e):
        if not await refresh_usb():
            return

        device = next((d for d in state["usb"] if d["serial"] == state["usb_selected"]), None)

        if device is None:
            show_alert(
                "Phone not found",
                "Make sure the phone is plugged in, then press Refresh and select it.",
            )
            return

        if device["status"] == "unauthorized":
            show_alert(
                "Permission needed",
                "Unlock your phone and tap Allow on the \"Allow USB debugging?\" popup, "
                "then press Refresh.",
            )
            return

        if device["status"] != "device":
            show_alert(
                "Phone is offline",
                "Unplug the cable, plug it back in, then press Refresh.",
            )
            return

        state["device"] = device["serial"]
        state["via"] = "wired"
        await enter_dashboard()

    async def on_pair(e):
        addr = (pair_entry.value or "").strip()
        code = (code_entry.value or "").strip()

        if ":" not in addr or not code:
            show_alert(
                "Missing details",
                "Enter the pairing IP:PORT and the 6-digit code shown on your phone.",
            )
            return

        set_status("Pairing...")
        pair_btn.disabled = True
        page.update()
        result, error = await run(lambda: adb_pair(addr, code))
        pair_btn.disabled = False
        set_status("")

        if result is None:
            show_alert("Pairing failed", error or "Something went wrong.")
        elif "Successfully paired" in result:
            ip = addr.split(":")[0]
            code_entry.value = ""
            connect_entry.value = f"{ip}:"
            set_status("Paired! Now enter the connect port.", "green")
        else:
            show_alert(
                "Pairing failed",
                "Check that the pairing popup is still open on your phone and that "
                "the address and code match what it shows.",
                detail=result,
            )

    async def on_connect(e):
        addr = (connect_entry.value or "").strip()
        ip_part, _, port_part = addr.partition(":")

        if not ip_part or not port_part.isdigit():
            show_alert(
                "Check the address",
                "Use the format IP:PORT, for example 192.168.1.5:40561. You can find "
                "it on the main Wireless debugging screen of your phone.",
            )
            return

        set_status("Connecting...")
        connect_btn.disabled = True
        page.update()
        result, error = await run(lambda: adb_connect(addr))
        connect_btn.disabled = False
        set_status("")

        if result is None:
            show_alert("Couldn't connect", error or "Something went wrong.")
        elif "connected to" in result and "cannot" not in result and "failed" not in result:
            state["device"] = addr
            state["via"] = "wireless"
            await enter_dashboard()
        else:
            show_alert(
                "Couldn't connect",
                "Make sure Wireless debugging is on, your phone and computer are on the "
                "same Wi-Fi, and the port is the one on the main Wireless debugging "
                "screen (not the pairing popup).",
                detail=result,
            )

    async def shutdown_adb():
        stop_logcat()
        watcher = state.get("watcher")
        if watcher is not None and not watcher.done():
            watcher.cancel()
        state["device"] = None
        await run(adb_kill_server)

    async def on_window_event(e):
        close_type = getattr(ft.WindowEventType, "CLOSE", "close")
        event_name = getattr(e, "type", None) or getattr(e, "data", None)
        if event_name == close_type or e.data == "close":
            page.window.prevent_close = True
            try:
                await asyncio.wait_for(shutdown_adb(), timeout=5)
            except Exception:
                pass
            page.window.prevent_close = False
            page.window.on_event = None
            try:
                await page.window.close()
            except Exception:
                await page.window.destroy()

    async def on_disconnect(e):
        stop_logcat()
        set_status("Disconnecting...")
        if state["via"] == "wired":
            result, error = "", None
        else:
            result, error = await run(adb_disconnect)

        state["device"] = None
        state["packages"] = []
        state["info"] = None
        set_status("")
        show_connect_screen()

        if result is None:
            show_alert("Disconnect problem", error or "Something went wrong.")
        elif state["mode"] == "wired":
            await refresh_usb()

    pair_btn.on_click = on_pair
    connect_btn.on_click = on_connect
    connect_entry.on_submit = on_connect
    disconnect_btn.on_click = on_disconnect
    about_btn.on_click = open_about
    settings_btn.on_click = open_settings
    usb_refresh_btn.on_click = on_refresh
    usb_connect_btn.on_click = on_wired_connect
    back_btn.on_click = on_back
    log_toggle_btn.on_click = on_toggle_logcat
    log_search_field.on_change = on_log_search_change
    log_clear_btn.on_click = on_clear_logs
    display_apply_btn.on_click = on_display_apply
    display_reset_btn.on_click = on_display_reset
    wifi_switch.on_change = on_wifi
    bluetooth_switch.on_change = on_bluetooth
    airplane_switch.on_change = on_airplane
    grayscale_switch.on_change = on_grayscale
    vibration_switch.on_change = on_vibration
    rotate_switch.on_change = on_rotate
    stay_awake_switch.on_change = on_stay_awake
    brightness_slider.on_change = on_brightness_slide
    brightness_slider.on_change_end = on_brightness_set
    volume_slider.on_change = on_volume_slide
    volume_slider.on_change_end = on_volume_set
    animation_slider.on_change = on_animation_slide
    animation_slider.on_change_end = on_animation_set
    animation_reset_btn.on_click = on_animation_reset
    page.on_platform_brightness_change = on_brightness_change
    page.window.prevent_close = True
    page.window.on_event = on_window_event

    apply_theme()
    show_connect_screen()
    await page.window.center()
    if state["mode"] == "wired":
        await refresh_usb()

if __name__ == "__main__":
    atexit.register(adb_kill_server)
    ft.run(main, assets_dir="assets")