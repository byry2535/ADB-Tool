import flet as ft
import asyncio
import atexit
import ctypes
import os
import sys
import subprocess
from connection.adb import ADB_PATH, adb_connect, adb_disconnect, adb_kill_server, adb_pair
from connection.devices import get_usb_devices, is_device_online
from connection.settings import load_settings, save_settings
from features.animations import get_animation_scales, reset_animation_scales, set_all_animation_scales
from features.controls import (
    get_controls, lock_screen, media_mute, media_next, media_play_pause,
    media_previous, press_back, press_home, press_recents, reboot_phone,
    set_airplane, set_auto_rotate, set_bluetooth, set_brightness_percent,
    set_grayscale, set_show_touches, set_stay_awake, set_vibration_off,
    set_volume_percent, set_wifi, shutdown_phone, wake_screen,
)
from features.device_info import get_device_info
from features.display import apply_display, get_display, reset_display, restore_display
from features.packages import get_packages
from features.logcat import clear_logcat, start_logcat
from features.screen_timeout import (
    clear_global_cache, get_screen_timeout,
    set_screen_timeout, take_screenshot,
)
from features.shell import run_shell_command

APP_VERSION = "2.0"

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
    scrollbar = ft.ScrollbarTheme(thickness=1, radius=999)
    page.theme = ft.Theme(
        color_scheme_seed=PALETTES["light"]["blue"],
        scrollbar_theme=scrollbar,
    )
    page.dark_theme = ft.Theme(
        color_scheme_seed=PALETTES["dark"]["blue"],
        scrollbar_theme=scrollbar,
    )
    screen_width, screen_height = screen_size()
    page.window.width = int(screen_width * WINDOW_WIDTH_RATIO)
    page.window.height = int(screen_height * WINDOW_HEIGHT_RATIO)
    page.window.resizable = False
    page.window.maximizable = False

    settings = load_settings()
    if "welcome" not in settings:
        settings["welcome"] = True
    c = dict(PALETTES["dark"])
    state = {
        "device": None,
        "packages": [],
        "kind": "All",
        "selection": set(),
        "tone": "gray",
        "mode": "wired",
        "via": "wired",
        "usb": [],
        "usb_selected": None,
        "screen": "welcome" if settings.get("welcome", True) else "connect",
        "welcome_step": 0,
        "info": None,
        "watcher": None,
        "display": None,
        "log_proc": None,
        "log_task": None,
        "log_running": False,
        "log_buffer": "main,events",
        "log_level": "I",
        "log_lines": [],
        "log_query": "",
    }
    rows = {}

    pair_clear_btn = ft.IconButton(
        icon=ft.Icons.CLOSE,
        icon_size=16,
        tooltip="Clear pairing address",
        visible=False,
    )
    pair_entry = ft.TextField(label="Pairing IP:PORT", expand=True, suffix_icon=pair_clear_btn)

    code_clear_btn = ft.IconButton(
        icon=ft.Icons.CLOSE,
        icon_size=16,
        tooltip="Clear code",
        visible=False,
    )
    code_entry = ft.TextField(label="Code", width=130, suffix_icon=code_clear_btn)
    pair_btn = ft.OutlinedButton("Pair", width=130)

    connect_clear_btn = ft.IconButton(
        icon=ft.Icons.CLOSE,
        icon_size=16,
        tooltip="Clear connect address",
        visible=False,
    )
    connect_entry = ft.TextField(
        label="Connect IP:PORT (from the Wireless debugging screen)",
        expand=True,
        suffix_icon=connect_clear_btn,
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
    show_touches_switch = ft.Switch()
    brightness_slider = ft.Slider(min=0, max=100, value=50, height=24)
    brightness_text = ft.Text("50%", weight=ft.FontWeight.BOLD)
    volume_slider = ft.Slider(min=0, max=100, value=50, height=24)
    volume_text = ft.Text("50%", weight=ft.FontWeight.BOLD)

    animation_slider = ft.Slider(min=0.0, max=10.0, value=1.0, divisions=100, expand=True)
    animation_text = ft.Text("1.0x", weight=ft.FontWeight.BOLD)
    animation_reset_btn = ft.OutlinedButton("Reset to 1.0x", width=160)
    dashboard_col = ft.Column(expand=True, spacing=16, scroll=ft.ScrollMode.AUTO)

    status = ft.Text("Ready", size=12, color=c["gray"])
    status_bar = ft.Container(
        bgcolor=c["card"],
        border_radius=16,
        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
        content=ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(ft.Icons.TERMINAL, size=15, color=c["gray"]),
                ft.Container(status, expand=True),
            ],
        ),
    )

    about_btn = ft.IconButton(icon=ft.Icons.INFO_OUTLINE, tooltip="About")
    settings_btn = ft.IconButton(icon=ft.Icons.SETTINGS, tooltip="Settings")

    connected_label = ft.Text("", color=c["green"])
    disconnect_btn = ft.OutlinedButton("Disconnect", icon=ft.Icons.LINK_OFF, width=150)

    kind_row = ft.Row(spacing=6)

    count_number = ft.Text("0", size=18, weight=ft.FontWeight.BOLD, color=c["blue"])
    count_chip = ft.Container(
        content=count_number,
        bgcolor=c["chip"],
        border_radius=4,
        padding=10,
    )

    app_search_clear_btn = ft.IconButton(
        icon=ft.Icons.CLOSE,
        icon_size=16,
        tooltip="Clear search",
        visible=False,
    )
    app_search_field = ft.TextField(
        label="Search apps",
        hint_text="Filter by package name",
        expand=True,
        dense=True,
        suffix_icon=app_search_clear_btn,
    )
    list_view = ft.ListView(expand=True, spacing=2)

    display_default = ft.Text("", color=c["gray"])
    display_current = ft.Text("", weight=ft.FontWeight.BOLD)
    width_entry = ft.TextField(label="Width", width=160)
    height_entry = ft.TextField(label="Height", width=160)
    dpi_entry = ft.TextField(label="Density (dpi)", width=160)
    display_apply_btn = ft.FilledButton("Apply", width=130)
    display_reset_btn = ft.OutlinedButton("Reset to default", width=160)

    theme_row = ft.Row(spacing=6)
    timeout_current = ft.Text("", weight=ft.FontWeight.BOLD)
    timeout_slider = ft.Slider(min=1, max=30, divisions=29, value=3, expand=True)

    log_list = ft.ListView(expand=True, spacing=2, auto_scroll=True)
    shell_clear_text_btn = ft.IconButton(
        icon=ft.Icons.CLOSE,
        icon_size=16,
        tooltip="Clear text",
        visible=False,
    )
    shell_input = ft.TextField(
        label="Shell command",
        hint_text="e.g. wm size or adb shell wm size",
        expand=True,
        dense=True,
        suffix_icon=shell_clear_text_btn,
    )
    shell_run_btn = ft.FilledButton("Run", icon=ft.Icons.PLAY_ARROW)
    shell_clear_btn = ft.OutlinedButton("Clear", icon=ft.Icons.DELETE_SWEEP)
    shell_output = ft.ListView(expand=True, spacing=2, auto_scroll=True)
    state["shell_lines"] = []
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
        status.value = text or "Ready"
        status.color = c[tone] if text else c["gray"]
        try:
            status.update()
            status_bar.update()
        except Exception:
            pass
        page.update()

    def show_alert(title, message, detail=None):
        body = [ft.Text(message)]
        if detail:
            body.append(ft.Text(detail, size=12, color=c["gray"], selectable=True))

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=c["card"],
                shape=ft.RoundedRectangleBorder(radius=24),
                title=ft.Text(title),
                content=ft.Container(
                    width=380,
                    content=ft.Column(body, tight=True, spacing=10),
                ),
                actions=[
                    ft.TextButton(
                        "OK",
                        style=m3_button_style(),
                        on_click=lambda e: page.pop_dialog(),
                    )
                ],
            )
        )

    def m3_button_style(color=None, bgcolor=None, side=None, radius=14):
        return ft.ButtonStyle(
            color=color,
            bgcolor=bgcolor,
            side=side,
            shape=ft.RoundedRectangleBorder(radius=radius),
        )

    def disconnect_style():
        return m3_button_style(color=c["red"], side=ft.BorderSide(1, c["red"]), radius=14)

    def apply_theme():
        mode = settings["theme"]
        page.theme_mode = THEME_MODES[mode]
        is_dark = mode == "dark" or (mode == "auto" and page.platform_brightness != ft.Brightness.LIGHT)
        c.update(PALETTES["dark" if is_dark else "light"])

        page.bgcolor = c["bg"]
        status_bar.bgcolor = c["card"]
        status.color = c[state["tone"]] if status.value and status.value != "Ready" else c["gray"]
        connected_label.color = c["green"]
        count_number.color = c["blue"]
        count_chip.bgcolor = c["chip"]
        disconnect_btn.style = disconnect_style()

        for package in state["selection"]:
            selected_row = rows.get(package)
            if selected_row is not None:
                selected_row.bgcolor = c["selected"]
        page.update()

    def filtered_packages():
        query = (app_search_field.value or "").strip().lower()
        if not query:
            return state["packages"]
        return [pkg for pkg in state["packages"] if query in pkg.lower()]

    def render_packages():
        rows.clear()
        state["selection"] = set()
        visible_packages = filtered_packages()

        for package in visible_packages:
            rows[package] = ft.Container(
                content=ft.Text(package, font_family="Consolas", size=13, selectable=True),
                data=package,
                padding=8,
                border_radius=4,
            )
        list_view.controls = list(rows.values())
        count_number.value = str(len(visible_packages))
        page.update()

    def render_kinds():
        kind_row.controls = [
            (ft.FilledButton if label == state["kind"] else ft.OutlinedButton)(
                label,
                data=label,
                style=m3_button_style(radius=999),
                on_click=on_kind,
            )
            for label in KINDS
        ]

    def render_modes():
        mode_row.controls = [
            (ft.FilledButton if value == state["mode"] else ft.OutlinedButton)(
                label,
                data=value,
                style=m3_button_style(radius=999),
                on_click=on_mode,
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
            border_radius=4,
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

    def build_wireless_panel():
        return [
            ft.Text("Pair this computer (first time only)", weight=ft.FontWeight.BOLD),
            ft.Row([pair_entry, code_entry, pair_btn]),
            ft.Text("Connect", weight=ft.FontWeight.BOLD),
            ft.Row([connect_entry, connect_btn]),
        ]

    def build_wired_panel():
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
        field_border = ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(14))
        for field in (pair_entry, code_entry, connect_entry):
            field.border = field_border
        for btn in (pair_btn, connect_btn, usb_refresh_btn, usb_connect_btn):
            btn.style = m3_button_style(radius=14)
        panel = build_wired_panel() if state["mode"] == "wired" else build_wireless_panel()
        return ft.Container(
            bgcolor=c["card"], border_radius=24, padding=20, expand=True,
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
        count_chip.bgcolor = c["accent_bg"]
        count_chip.border_radius = 999
        count_chip.padding = ft.Padding.symmetric(horizontal=14, vertical=6)
        count_number.size = 14

        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.APPS, tint=c["blue"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("App lists", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Browse all, user and system apps", size=12, color=c["gray"]),
                    ],
                ),
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text("Total", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                        count_chip,
                    ],
                ),
            ],
        )

        app_search_field.border = ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(12))
        app_search_field.bgcolor = c["card"]

        filter_bar = ft.Container(
            bgcolor=c["chip"],
            border_radius=16,
            padding=10,
            content=ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(content=app_search_field, expand=True),
                    ft.Row(
                        wrap=True,
                        spacing=6,
                        run_spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[kind_row],
                    ),
                ],
            ),
        )

        list_panel = ft.Container(
            bgcolor=c["chip"],
            border_radius=18,
            padding=12,
            expand=True,
            content=list_view,
        )

        return ft.Container(
            bgcolor=c["card"], border_radius=24, padding=18, expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    header,
                    filter_bar,
                    list_panel,
                ],
            ),
        )

    def card_width():
        inner = (page.window.width or 1000) - 2 * PAGE_PADDING - 2 * 16 - 48
        columns = 4 if inner >= 1000 else 3 if inner >= 650 else 2
        return int((inner - 12 * (columns - 1)) / columns)

    def feature_card(icon, title, subtitle, on_click, tint=None, expand=False, height=None):
        accent = tint or c["blue"]
        return ft.Container(
            bgcolor=c["chip_high"],
            border_radius=4,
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

    def m3_pill(icon, text, tint=None, bg=None, icon_size=14, text_size=12, pad_x=12, pad_y=6):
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
            width=38,
            height=38,
            border_radius=14,
            bgcolor=bg or c["accent_bg"],
            alignment=ft.Alignment(0, 0),
            content=ft.Icon(icon, size=18, color=tint or c["blue"]),
        )

    def fill_dashboard():
        info = state["info"]
        via_label = "USB" if state["via"] == "wired" else "Wi-Fi"
        device_sub.color = c["gray"]

        if info is None:
            device_sub.value = f"{via_label} · {state['device']}"
            device_name.value = "Reading device info..."
            sections_col.controls = [
                ft.Container(
                    padding=24,
                    alignment=ft.Alignment(0, 0),
                    content=ft.ProgressRing(width=28, height=28, stroke_width=3, color=c["blue"]),
                )
            ]
            return

        model_label = info.get("model_name")
        if model_label and model_label != info["name"]:
            device_sub.value = f"{model_label} · {via_label} · {state['device']}"
        else:
            device_sub.value = f"{via_label} · {state['device']}"

        device_name.value = info["name"]

        hero_strip = ft.Container(
            bgcolor=c["selected"],
            border_radius=18,
            padding=14,
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    m3_icon_badge(ft.Icons.SMARTPHONE, tint=c["blue"], bg=c["card"]),
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            ft.Text(info["name"], size=19, weight=ft.FontWeight.BOLD, color=c["text"]),
                            ft.Text(device_sub.value, size=12, color=c["gray"]),
                        ],
                    ),
                    m3_pill(
                        ft.Icons.ANDROID,
                        f"Android {info['android']}",
                        tint=c["green"],
                        bg=c["card"],
                        icon_size=18,
                        text_size=13,
                        pad_x=12,
                        pad_y=6,
                    ),
                ],
            ),
        )

        dashboard_col.scroll = ft.ScrollMode.AUTO
        sections_col.spacing = 0
        sections_col.controls = [hero_strip]

    def tab_width(label):
        return max(80, 12 + 9 * len(label))

    def tabs_header():
        return ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(connected_label, expand=True),
                about_btn,
                settings_btn,
                disconnect_btn,
            ],
        )

    async def on_open_controls(e):
        show_control_screen()
        await load_controls()

    def build_tools_rows():
        tools = sorted(
            [
                ("Animation scales", ft.Icons.ANIMATION, "Speed up or slow down animations", on_open_animations, c["amber"]),
                ("App lists", ft.Icons.APPS, "Browse all, user and system apps", on_open_apps, c["blue"]),
                ("Control center", ft.Icons.TUNE, "Quick toggles, media and power", on_open_controls, c["blue"]),
                ("Device info", ft.Icons.MEMORY, "Inspect your device's specifications", on_open_device_info, c["green"]),
                ("Display", ft.Icons.ASPECT_RATIO, "Change resolution and density", on_open_display, c["blue"]),
                ("Log viewer", ft.Icons.ARTICLE_OUTLINED, "Stream device and event logs", on_open_logs, c["blue"]),
                ("Screen timeout", ft.Icons.TIMER_OUTLINED, "Set screen-off delay in minutes", on_open_timeout, c["green"]),
                ("Shell", ft.Icons.TERMINAL, "Run ADB shell commands", on_open_shell, c["blue"]),
                ("System cleaner", ft.Icons.CLEANING_SERVICES, "Trim all app caches globally", on_global_clean, c["red"]),
            ],
            key=lambda tool: tool[0].lower(),
        )

        columns = 4
        rows_ui = []
        for i in range(0, len(tools), columns):
            chunk = tools[i : i + columns]
            cards = [
                feature_card(icon, title, subtitle, handler, tint=tint, expand=True, height=132)
                for title, icon, subtitle, handler, tint in chunk
            ]
            while len(cards) < columns:
                cards.append(ft.Container(expand=True, height=132))
            rows_ui.append(ft.Row(spacing=10, controls=cards))
        return rows_ui

    def build_device_info_card():
        info = state["info"]
        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.MEMORY, tint=c["green"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Device info", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Inspect your device's specifications", size=12, color=c["gray"]),
                    ],
                ),
                ft.IconButton(
                    icon=ft.Icons.REFRESH,
                    tooltip="Refresh device info",
                    on_click=on_open_device_info,
                ),
            ],
        )

        if info is None:
            body_controls = [
                ft.Container(
                    padding=28,
                    alignment=ft.Alignment(0, 0),
                    content=ft.ProgressRing(width=28, height=28, stroke_width=3, color=c["blue"]),
                )
            ]
        else:
            def spec_group(title, rows_data):
                tiles = [
                    ft.Container(
                        bgcolor=c["chip_high"],
                        border_radius=12,
                        padding=10,
                        width=card_width(),
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(label, size=11, color=c["gray"]),
                                ft.Text(
                                    str(value or "Unknown"),
                                    size=13,
                                    weight=ft.FontWeight.W_600,
                                    color=c["text"],
                                    selectable=True,
                                ),
                            ],
                        ),
                    )
                    for label, value in rows_data
                ]
                return ft.Container(
                    bgcolor=c["chip"],
                    border_radius=16,
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text(title, size=12, weight=ft.FontWeight.W_600, color=c["blue"]),
                            ft.Row(wrap=True, spacing=8, run_spacing=8, controls=tiles),
                        ],
                    ),
                )

            os_b = info.get("os_build", {})
            hw = info.get("hardware", {})
            chip = info.get("chipset", {})
            storage = info.get("storage", {})
            memory = info.get("memory", {})
            disp = info.get("display", {})
            conn = info.get("connectivity", {})
            bat = info.get("battery", {})

            body_controls = [
                spec_group("Android", [
                    ("Android version", os_b.get("android_version")),
                    ("API level", os_b.get("api_level")),
                    ("Build number", os_b.get("build_number")),
                    ("Security patch", os_b.get("security_patch")),
                    ("Vendor", os_b.get("vendor")),
                    ("Bootloader", os_b.get("bootloader")),
                    ("Boot count", os_b.get("boot_count")),
                    ("Uptime", os_b.get("uptime")),
                    ("USB debugging", os_b.get("usb_debugging")),
                    ("Wireless debugging", os_b.get("wireless_debugging")),
                    ("SELinux", os_b.get("selinux")),
                    ("Treble", os_b.get("treble")),
                    ("Seamless update", os_b.get("seamless_update")),
                ]),
                spec_group("Hardware", [
                    ("Brand", hw.get("brand")),
                    ("Manufacturer", hw.get("manufacturer")),
                    ("Model", hw.get("model")),
                    ("Board", hw.get("board")),
                    ("Architecture", hw.get("architecture")),
                ]),
                spec_group("Chipset", [
                    ("CPU", chip.get("cpu")),
                    ("CPU cores", chip.get("cpu_cores")),
                    ("GPU", chip.get("gpu_name")),
                ]),
                spec_group("Storage", [
                    ("Total", storage.get("total")),
                    ("Used", storage.get("used")),
                    ("Available", storage.get("available")),
                ]),
                spec_group("Memory", [
                    ("Total", memory.get("total")),
                    ("Used", memory.get("used")),
                    ("Available", memory.get("available")),
                ]),
                spec_group("Display", [
                    ("Resolution", disp.get("resolution_current")),
                    ("Resolution override", disp.get("resolution_override")),
                    ("Density", disp.get("density_current")),
                    ("Density override", disp.get("density_override")),
                    ("Refresh rate", disp.get("refresh_rate")),
                    ("Orientation", disp.get("orientation")),
                ]),
                spec_group("Connectivity", [
                    ("Wi-Fi", conn.get("wifi_state")),
                    ("SIM carrier", conn.get("sim_carrier")),
                    ("SIM support", conn.get("sim_support")),
                    ("Mobile network", conn.get("mobile_network")),
                ]),
                spec_group("Battery", [
                    ("Health", bat.get("health")),
                    ("Charging", bat.get("is_charging")),
                    ("Technology", bat.get("technology")),
                    ("Temperature", bat.get("temp")),
                ]),
            ]

        return ft.Container(
            bgcolor=c["card"],
            border_radius=24,
            padding=18,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    header,
                    ft.Column(expand=True, spacing=12, scroll=ft.ScrollMode.AUTO, controls=body_controls),
                ],
            ),
        )

    def build_dashboard_card():
        fill_dashboard()
        dashboard_col.scroll = ft.ScrollMode.AUTO
        dashboard_col.controls = [
            sections_col,
            *build_tools_rows(),
        ]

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

    def slider_card(icon, value_text, slider):
        value_text.size = 12
        value_text.weight = ft.FontWeight.W_600
        value_text.color = c["blue"]
        slider.expand = True
        return ft.Container(
            bgcolor=c["chip_high"],
            border_radius=4,
            padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Icon(icon, size=18, color=c["blue"]),
                    slider,
                    ft.Container(
                        bgcolor=c["card"],
                        border_radius=999,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                        content=value_text,
                    ),
                ],
            ),
        )

    def shortcut_card(icon, title, on_click, tint=None):
        accent = tint or c["blue"]
        return ft.Container(
            bgcolor=c["chip_high"],
            border_radius=4,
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

    def shortcut_group(title, cards, expand=False):
        return ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=12,
            expand=expand,
            content=ft.Column(
                spacing=8,
                tight=True,
                controls=[
                    ft.Text(title, size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    ft.Row(spacing=8, controls=cards),
                ],
            ),
        )

    def build_control_card():
        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.TUNE, tint=c["blue"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Control center", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Quick toggles, media and power", size=12, color=c["gray"]),
                    ],
                ),
            ],
        )

        tile_height = 54

        toggles_card = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=12,
            content=ft.Column(
                spacing=8,
                tight=True,
                controls=[
                    ft.Text("Toggles", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    ft.Row(
                        spacing=8,
                        controls=[
                            toggle_card(ft.Icons.WIFI, "Wi-Fi", wifi_switch, expand=True, height=tile_height),
                            toggle_card(ft.Icons.BLUETOOTH, "Bluetooth", bluetooth_switch, expand=True, height=tile_height),
                            toggle_card(ft.Icons.AIRPLANEMODE_ACTIVE, "Airplane Mode", airplane_switch, expand=True, height=tile_height),
                            toggle_card(ft.Icons.SCREEN_ROTATION, "Auto-Rotate", rotate_switch, expand=True, height=tile_height),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            toggle_card(ft.Icons.FILTER_B_AND_W, "Grayscale Filter", grayscale_switch, expand=True, height=tile_height),
                            toggle_card(ft.Icons.BATTERY_STD, "Stay Awake", stay_awake_switch, expand=True, height=tile_height),
                            toggle_card(ft.Icons.TOUCH_APP, "Show Touches", show_touches_switch, expand=True, height=tile_height),
                            toggle_card(ft.Icons.VIBRATION, "Disable Vibration", vibration_switch, expand=True, height=tile_height),
                        ],
                    ),
                ],
            ),
        )

        sliders_col = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=12,
            content=ft.Column(
                spacing=8,
                tight=True,
                controls=[
                    ft.Text("Brightness & Volume", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    slider_card(ft.Icons.BRIGHTNESS_6, brightness_text, brightness_slider),
                    slider_card(ft.Icons.VOLUME_UP, volume_text, volume_slider),
                ],
            ),
        )

        navigation = shortcut_group(
            "Navigation",
            [
                shortcut_card(ft.Icons.ARROW_BACK, "Back", on_back_key),
                shortcut_card(ft.Icons.HOME, "Home", on_home),
                shortcut_card(ft.Icons.HISTORY, "Recents", on_recents),
            ],
            expand=True,
        )

        media_playback = shortcut_group(
            "Media Playback",
            [
                shortcut_card(ft.Icons.SKIP_PREVIOUS, "Prev", on_media_prev),
                shortcut_card(ft.Icons.PLAY_ARROW, "Play/Pause", on_media_play_pause),
                shortcut_card(ft.Icons.SKIP_NEXT, "Next", on_media_next),
            ],
            expand=True,
        )

        system_control = shortcut_group(
            "System Control",
            [
                shortcut_card(ft.Icons.VOLUME_OFF, "Mute", on_media_mute),
                shortcut_card(ft.Icons.SCREENSHOT, "Screenshot", on_screenshot),
                shortcut_card(ft.Icons.LIGHT_MODE, "Wake", on_wake_screen, tint=c["amber"]),
                shortcut_card(ft.Icons.LOCK, "Lock", on_lock_screen),
                shortcut_card(ft.Icons.RESTART_ALT, "Reboot", on_reboot, tint=c["amber"]),
                shortcut_card(ft.Icons.POWER_SETTINGS_NEW, "Shutdown", on_shutdown, tint=c["red"]),
            ],
            expand=True,
        )

        return ft.Container(
            bgcolor=c["card"],
            border_radius=4,
            padding=14,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    header,
                    toggles_card,
                    sliders_col,
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[navigation, media_playback],
                    ),
                    system_control,
                ],
            ),
        )

    def fill_display():
        info = state["display"]
        display_default.size = 15
        display_default.weight = ft.FontWeight.W_600
        display_default.color = c["gray"]
        display_current.size = 15
        display_current.weight = ft.FontWeight.BOLD
        display_current.color = c["text"]

        if info is None:
            display_default.value = "Reading..."
            display_current.value = "Reading..."
            return

        def_w, _, def_h = info["default_size"].partition("x")
        cur_w, _, cur_h = info["size"].partition("x")
        display_default.value = f"{def_w} × {def_h} · {info['default_density']} DPI"
        display_current.value = f"{cur_w} × {cur_h} · {info['density']} DPI"

    def build_display_card():
        fill_display()

        field_border = ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(14))

        width_entry.expand = True
        width_entry.width = None
        width_entry.border = field_border
        width_entry.bgcolor = c["card"]

        height_entry.expand = True
        height_entry.width = None
        height_entry.border = field_border
        height_entry.bgcolor = c["card"]

        dpi_entry.expand = True
        dpi_entry.width = None
        dpi_entry.border = field_border
        dpi_entry.bgcolor = c["card"]

        display_apply_btn.width = None
        display_apply_btn.expand = True
        display_apply_btn.height = 44
        display_apply_btn.icon = ft.Icons.CHECK
        display_apply_btn.style = ft.ButtonStyle(
            bgcolor=c["selected"],
            color=c["blue"],
            shape=ft.RoundedRectangleBorder(radius=14),
        )

        display_reset_btn.width = None
        display_reset_btn.expand = True
        display_reset_btn.height = 44
        display_reset_btn.icon = ft.Icons.RESTORE
        display_reset_btn.style = ft.ButtonStyle(
            bgcolor=c["chip"],
            color=c["text"],
            side=ft.BorderSide(1, c["chip_high"]),
            shape=ft.RoundedRectangleBorder(radius=4),
        )

        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.ASPECT_RATIO, tint=c["blue"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Display", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Change resolution and density", size=12, color=c["gray"]),
                    ],
                ),
            ],
        )

        metrics = ft.Row(
            spacing=10,
            controls=[
                ft.Container(
                    bgcolor=c["chip"],
                    border_radius=4,
                    padding=14,
                    expand=True,
                    content=ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.PHONE_ANDROID, size=15, color=c["blue"]),
                                    ft.Text("Current", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                                ],
                            ),
                            display_current,
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=c["chip"],
                    border_radius=4,
                    padding=14,
                    expand=True,
                    content=ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.RESTORE, size=15, color=c["gray"]),
                                    ft.Text("Default", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                                ],
                            ),
                            display_default,
                        ],
                    ),
                ),
            ],
        )

        editor = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=16,
            content=ft.Column(
                spacing=14,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.CROP, size=16, color=c["blue"]),
                            ft.Text("Resolution", size=13, weight=ft.FontWeight.W_600, color=c["text"]),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            width_entry,
                            ft.Text("×", size=18, weight=ft.FontWeight.BOLD, color=c["gray"]),
                            height_entry,
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.GRID_4X4, size=16, color=c["blue"]),
                            ft.Text("Density", size=13, weight=ft.FontWeight.W_600, color=c["text"]),
                        ],
                    ),
                    dpi_entry,
                ],
            ),
        )

        actions = ft.Row(
            spacing=10,
            controls=[display_apply_btn, display_reset_btn],
        )

        return ft.Container(
            bgcolor=c["card"], border_radius=4, padding=18, expand=True,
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
                                spacing=14,
                                controls=[header, metrics, editor, actions],
                            ),
                        ],
                    ),
                ],
            ),
        )

    def build_timeout_card():
        timeout_current.size = 13
        timeout_current.weight = ft.FontWeight.BOLD
        timeout_current.color = c["green"]

        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.TIMER_OUTLINED, tint=c["green"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Screen timeout", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Set screen-off delay in minutes", size=12, color=c["gray"]),
                    ],
                ),
            ],
        )

        status_card = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=14,
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.SCHEDULE, size=16, color=c["green"]),
                    ft.Text("Current", size=12, weight=ft.FontWeight.W_600, color=c["gray"]),
                    ft.Container(expand=True),
                    ft.Container(
                        bgcolor=c["card"],
                        border_radius=4,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                        content=timeout_current,
                    ),
                ],
            ),
        )

        presets_card = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=16,
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.TUNE, size=16, color=c["green"]),
                            ft.Text("Duration", size=13, weight=ft.FontWeight.W_600, color=c["text"]),
                        ],
                    ),
                    ft.Row(controls=[timeout_slider]),
                    ft.Row(
                        controls=[
                            ft.Text("1min", size=11, color=c["gray"]),
                            ft.Container(expand=True),
                            ft.Text("30mins", size=11, color=c["gray"]),
                        ],
                    ),
                ],
            ),
        )

        return ft.Container(
            bgcolor=c["card"], border_radius=4, padding=18, expand=True,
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
                                spacing=14,
                                controls=[header, status_card, presets_card],
                            ),
                        ],
                    ),
                ],
            ),
        )

    def build_animations_card():
        animation_text.size = 13
        animation_text.weight = ft.FontWeight.BOLD
        animation_text.color = c["amber"]

        animation_reset_btn.width = None
        animation_reset_btn.expand = True
        animation_reset_btn.height = 44
        animation_reset_btn.icon = ft.Icons.RESTORE
        animation_reset_btn.style = ft.ButtonStyle(
            bgcolor=c["chip"],
            color=c["text"],
            side=ft.BorderSide(1, c["chip_high"]),
            shape=ft.RoundedRectangleBorder(radius=4),
        )

        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.ANIMATION, tint=c["amber"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Animation scales", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Speed up or slow down animations", size=12, color=c["gray"]),
                    ],
                ),
            ],
        )

        slider_card_box = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=16,
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.SPEED, size=16, color=c["amber"]),
                            ft.Text("Animation scale", size=13, weight=ft.FontWeight.W_600, color=c["text"]),
                            ft.Container(expand=True),
                            ft.Container(
                                bgcolor=c["card"],
                                border_radius=4,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                                content=animation_text,
                            ),
                        ],
                    ),
                    ft.Row(controls=[animation_slider]),
                    ft.Text(
                        "0.0x turns animations off, lower values speed them up, and higher values slow them down.",
                        size=12,
                        color=c["gray"],
                    ),
                ],
            ),
        )

        actions = ft.Row(
            spacing=10,
            controls=[animation_reset_btn],
        )

        return ft.Container(
            bgcolor=c["card"], border_radius=4, padding=18, expand=True,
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
                                spacing=14,
                                controls=[header, slider_card_box, actions],
                            ),
                        ],
                    ),
                ],
            ),
        )

    def build_logs_card():
        log_toggle_btn.height = 42
        log_toggle_btn.style = ft.ButtonStyle(
            bgcolor=c["selected"],
            color=c["blue"],
            shape=ft.RoundedRectangleBorder(radius=4),
        )

        log_clear_btn.height = 42
        log_clear_btn.style = ft.ButtonStyle(
            bgcolor=c["chip"],
            color=c["text"],
            side=ft.BorderSide(1, c["chip_high"]),
            shape=ft.RoundedRectangleBorder(radius=4),
        )

        dd_border = ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(4))
        log_buffer_dd.bgcolor = c["chip"]
        log_buffer_dd.border = dd_border
        log_level_dd.bgcolor = c["chip"]
        log_level_dd.border = dd_border
        log_search_field.bgcolor = c["chip"]
        log_search_field.border = dd_border

        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.ARTICLE_OUTLINED, tint=c["blue"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Log viewer", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Stream device and event logs", size=12, color=c["gray"]),
                    ],
                ),
            ],
        )

        toolbar = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=10,
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[log_toggle_btn, log_buffer_dd, log_level_dd, log_search_field, log_clear_btn],
            ),
        )

        return ft.Container(
            bgcolor=c["card"], border_radius=4, padding=18, expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    header,
                    toolbar,
                    ft.Container(
                        bgcolor=c["chip"],
                        border_radius=4,
                        padding=12,
                        expand=True,
                        content=log_list,
                    ),
                ],
            ),
        )

    def sync_shell_output():
        shell_output.controls = [
            ft.Text(line, font_family="Consolas", size=11, color=c["text"], selectable=True)
            for line in state["shell_lines"]
        ]

    def build_shell_card():
        sync_shell_output()
        shell_input.border = ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(4))
        shell_input.bgcolor = c["chip"]
        shell_run_btn.style = m3_button_style(radius=4)
        shell_clear_btn.style = m3_button_style(radius=4)

        header = ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                m3_icon_badge(ft.Icons.TERMINAL, tint=c["blue"], bg=c["accent_bg"]),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text("Shell", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                        ft.Text("Run ADB shell commands", size=12, color=c["gray"]),
                    ],
                ),
            ],
        )

        toolbar = ft.Container(
            bgcolor=c["chip"],
            border_radius=4,
            padding=10,
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[shell_input, shell_run_btn, shell_clear_btn],
            ),
        )

        return ft.Container(
            bgcolor=c["card"], border_radius=4, padding=18, expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[back_btn, ft.Container(connected_label, expand=True), about_btn, settings_btn, disconnect_btn],
                    ),
                    header,
                    toolbar,
                    ft.Container(
                        bgcolor=c["chip"],
                        border_radius=4,
                        padding=12,
                        expand=True,
                        content=shell_output,
                    ),
                ],
            ),
        )

    async def on_open_shell(e):
        state["screen"] = "shell"
        render_screen()

    async def on_run_shell(e):
        device = state["device"]
        cmd = (shell_input.value or "").strip()
        if not device or not cmd:
            return
        shell_run_btn.disabled = True
        set_status("Running shell command...")
        page.update()
        out, err = await run(lambda: run_shell_command(device, cmd))
        shell_run_btn.disabled = False
        set_status("")
        state["shell_lines"].append(f"$ {cmd}")
        if err:
            state["shell_lines"].append(f"[error] {err}")
        elif out:
            state["shell_lines"].extend(out.splitlines())
        state["shell_lines"] = state["shell_lines"][-1500:]
        sync_shell_output()
        page.update()

    def on_clear_shell(e):
        state["shell_lines"].clear()
        sync_shell_output()
        page.update()

    def welcome_requirement_row(text):
        return ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=[
                ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=18, color=c["green"]),
                ft.Text(text, size=13, color=c["text"], expand=True),
            ],
        )

    def build_welcome_card():
        step = state["welcome_step"]
        render_theme_buttons()

        if step == 0:
            body = ft.Column(
                tight=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Image(src="adbtool.png", width=64, height=64, fit=ft.BoxFit.CONTAIN),
                    ft.Text("Welcome to ADB Tool", size=24, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        "Inspect telemetry, manage packages, adjust display and system settings, "
                        "and control your Android device over USB or Wi-Fi.",
                        size=13,
                        color=c["gray"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
            )
            nav = ft.Row(
                alignment=ft.MainAxisAlignment.END,
                controls=[
                    ft.FilledButton("Next", style=m3_button_style(), on_click=on_welcome_next)
                ],
            )
        elif step == 1:
            render_theme_buttons()
            body = ft.Column(
                tight=True,
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Choose your theme", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                    ft.Text(
                        "Pick Auto to match your system, or choose Light or Dark.",
                        size=13,
                        color=c["gray"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=6, controls=theme_row.controls),
                ],
            )
            nav = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.OutlinedButton("Back", style=m3_button_style(), on_click=on_welcome_back),
                    ft.FilledButton("Next", style=m3_button_style(), on_click=on_welcome_next),
                ],
            )
        elif step == 2:
            reqs = [
                "Windows 10 / 11",
                "Android phone",
                "Developer options enabled",
                "USB debugging or Wireless debugging enabled",
                "Wired USB connector / cable (for USB debugging)",
                "Internet connection (for Wireless debugging; both devices must be on the same network)",
            ]
            body = ft.Column(
                tight=True,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Text("Requirements", size=22, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                    ft.Container(
                        bgcolor=c["chip"],
                        border_radius=4,
                        padding=16,
                        content=ft.Column(
                            tight=True,
                            spacing=10,
                            controls=[welcome_requirement_row(item) for item in reqs],
                        ),
                    ),
                ],
            )
            nav = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.OutlinedButton("Back", style=m3_button_style(), on_click=on_welcome_back),
                    ft.FilledButton("Next", style=m3_button_style(), on_click=on_welcome_next),
                ],
            )
        else:
            body = ft.Column(
                tight=True,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.VERIFIED_USER, size=56, color=c["green"]),
                    ft.Text("You're ready to use ADB Tool", size=24, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        "Goodluck! Connect your device on the next screen to get started.",
                        size=13,
                        color=c["gray"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
            )
            nav = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.OutlinedButton("Back", style=m3_button_style(), on_click=on_welcome_back),
                    ft.FilledButton("Next", style=m3_button_style(), on_click=on_welcome_finish),
                ],
            )

        dots = ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.Container(
                    width=24 if i == step else 8,
                    height=8,
                    border_radius=999,
                    bgcolor=c["blue"] if i == step else c["chip_high"],
                )
                for i in range(4)
            ],
        )

        return ft.Container(
            bgcolor=c["card"],
            border_radius=24,
            padding=24,
            expand=True,
            content=ft.Column(
                expand=True,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(),
                    ft.Container(width=PANEL_WIDTH, content=body),
                    ft.Column(
                        tight=True,
                        spacing=14,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[dots, nav],
                    ),
                ],
            ),
        )

    async def on_open_device_info(e):
        state["screen"] = "device_info"
        render_screen()
        await load_info()

    def render_screen():
        builders = {
            "welcome": build_welcome_card,
            "connect": build_connect_card,
            "dashboard": build_dashboard_card,
            "device_info": build_device_info_card,
            "control": build_control_card,
            "animations": build_animations_card,
            "apps": build_apps_card,
            "display": build_display_card,
            "logs": build_logs_card,
            "shell": build_shell_card,
            "timeout": build_timeout_card,
        }
        page.clean()
        page.add(builders[state["screen"]](), status_bar)

    def show_connect_screen():
        state["screen"] = "connect"
        render_screen()

    def show_dashboard_screen():
        state["screen"] = "dashboard"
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
            (
                ft.FilledButton(
                    label,
                    data=value,
                    style=m3_button_style(
                        color=c["card"],
                        bgcolor=c["blue"],
                        radius=999,
                    ),
                    on_click=on_theme,
                )
                if value == settings["theme"]
                else ft.OutlinedButton(
                    label,
                    data=value,
                    style=m3_button_style(
                        color=c["text"],
                        side=ft.BorderSide(1, c["gray"]),
                        radius=999,
                    ),
                    on_click=on_theme,
                )
            )
            for value, label in THEME_LABELS.items()
        ]

    def close_settings_dialog(e=None):
        state["settings_open"] = False
        page.pop_dialog()

    def build_theme_buttons():
        return [
            (
                ft.FilledButton(
                    label,
                    data=value,
                    style=m3_button_style(
                        color=c["card"],
                        bgcolor=c["blue"],
                        radius=999,
                    ),
                    on_click=on_theme,
                )
                if value == settings["theme"]
                else ft.OutlinedButton(
                    label,
                    data=value,
                    style=m3_button_style(
                        color=c["text"],
                        side=ft.BorderSide(1, c["gray"]),
                        radius=999,
                    ),
                    on_click=on_theme,
                )
            )
            for value, label in THEME_LABELS.items()
        ]

    def open_settings(e):
        state["settings_open"] = True
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=c["card"],
                shape=ft.RoundedRectangleBorder(radius=24),
                title=ft.Text("Settings", color=c["text"]),
                content=ft.Container(
                    width=380,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        controls=[
                            ft.Text("Theme", weight=ft.FontWeight.BOLD, color=c["text"]),
                            ft.Row(spacing=6, controls=build_theme_buttons()),
                        ],
                    ),
                ),
                actions=[
                    ft.TextButton(
                        "Close",
                        style=m3_button_style(color=c["blue"]),
                        on_click=close_settings_dialog,
                    )
                ],
                on_dismiss=lambda e: state.update({"settings_open": False}),
            )
        )

    async def on_theme(e):
        selected = e.control.data
        if selected == settings["theme"]:
            return

        settings["theme"] = selected
        saved = save_settings(settings)
        was_open = bool(state.get("settings_open"))

        apply_theme()
        if was_open:
            state["settings_open"] = False
            page.pop_dialog()
            page.update()
            await asyncio.sleep(0.05)

        render_screen()
        page.update()

        if not saved:
            set_status("Couldn't save your settings.", "red")
        if state["device"] and state["screen"] == "dashboard":
            await load_info()

    def on_welcome_next(e):
        state["welcome_step"] = min(3, state["welcome_step"] + 1)
        render_screen()

    def on_welcome_back(e):
        state["welcome_step"] = max(0, state["welcome_step"] - 1)
        render_screen()

    async def on_welcome_finish(e):
        settings["welcome"] = False
        saved = save_settings(settings)
        show_connect_screen()
        if not saved:
            set_status("Couldn't save your settings.", "red")
        if state["mode"] == "wired":
            await refresh_usb()

    def get_adb_version():
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [ADB_PATH, "version"],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=creationflags,
            )
            text = (proc.stdout or proc.stderr or "").strip()
            for line in text.splitlines():
                if "version" in line.lower():
                    parts = line.split()
                    if "version" in parts:
                        idx = parts.index("version")
                        if idx + 1 < len(parts):
                            return parts[idx + 1]
                    return line.strip()
            return "Unavailable"
        except Exception:
            return "Unavailable"

    def about_meta_row(label, value):
        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Text(label, size=12, color=c["gray"]),
                ft.Text(value, size=12, weight=ft.FontWeight.W_600, color=c["text"], selectable=True),
            ],
        )

    def get_os_label():
        if sys.platform.startswith("win"):
            try:
                build = sys.getwindowsversion().build
                return "Windows 11" if build >= 22000 else "Windows 10"
            except AttributeError:
                return "Windows"
        return sys.platform

    def open_about(e):
        adb_version = get_adb_version()
        os_label = get_os_label()
        python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        page.show_dialog(
            ft.AlertDialog(
                bgcolor=c["card"],
                shape=ft.RoundedRectangleBorder(radius=24),
                content=ft.Container(
                    width=340,
                    padding=ft.Padding.symmetric(vertical=6),
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Image(src="adbtool.png", width=64, height=64, fit=ft.BoxFit.CONTAIN),
                            ft.Column(
                                tight=True,
                                spacing=2,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Text("ADB Tool", size=22, weight=ft.FontWeight.BOLD, color=c["text"]),
                                    ft.Text(
                                        "Manage Android devices over USB or Wi-Fi.",
                                        size=12,
                                        color=c["gray"],
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                ],
                            ),
                            ft.Container(
                                bgcolor=c["chip"],
                                border_radius=16,
                                padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                                width=340,
                                content=ft.Column(
                                    tight=True,
                                    spacing=8,
                                    controls=[
                                        about_meta_row("Developed by", "Byry"),
                                        ft.Divider(height=1, color=c["chip_high"]),
                                        about_meta_row("App version", APP_VERSION),
                                        ft.Divider(height=1, color=c["chip_high"]),
                                        about_meta_row("Python version", python_version),
                                        ft.Divider(height=1, color=c["chip_high"]),
                                        about_meta_row("ADB version", adb_version),
                                        ft.Divider(height=1, color=c["chip_high"]),
                                        about_meta_row("Platform", os_label),
                                    ],
                                ),
                            ),
                        ],
                    ),
                ),
                actions=[
                    ft.FilledButton(
                        "Close",
                        style=m3_button_style(),
                        on_click=lambda e: page.pop_dialog(),
                    )
                ],
                actions_alignment=ft.MainAxisAlignment.CENTER,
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

    async def load_hero_info():
        device = state["device"]
        if not device:
            return
        result, _ = await run(lambda: get_device_info(device, summary_only=True))
        if state["device"] != device or not result:
            return
        if state["info"] is None:
            state["info"] = result
        else:
            for key in ("name", "model_name", "brand", "model", "android"):
                if result.get(key):
                    state["info"][key] = result[key]
        if state["screen"] == "dashboard":
            fill_dashboard()
            page.update()

    async def enter_dashboard():
        state["packages"] = []
        state["info"] = None
        state["controls"] = None
        list_view.controls = []
        count_number.value = "0"
        connected_label.value = "●  Connected via USB" if state["via"] == "wired" else "●  Connected via Wi-Fi"
        show_dashboard_screen()
        start_watcher()
        asyncio.create_task(load_hero_info())
        asyncio.create_task(load_info())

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
        elif state["screen"] == "device_info":
            render_screen()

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

    def on_app_search_change(e):
        app_search_clear_btn.visible = bool(app_search_field.value)
        app_search_clear_btn.update()
        render_packages()

    def on_clear_app_search(e):
        app_search_field.value = ""
        app_search_clear_btn.visible = False
        app_search_clear_btn.update()
        render_packages()

    async def on_open_apps(e):
        state["selection"] = set()
        app_search_field.value = ""
        app_search_clear_btn.visible = False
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
                bgcolor=c["card"],
                shape=ft.RoundedRectangleBorder(radius=24),
                title=ft.Text(title),
                content=ft.Container(width=380, content=ft.Text(message)),
                actions=[
                    ft.TextButton("Cancel", style=m3_button_style(), on_click=answer(False)),
                    ft.FilledButton(
                        "Continue",
                        bgcolor=c["red"],
                        style=m3_button_style(bgcolor=c["red"]),
                        on_click=answer(True),
                    ),
                ],
            )
        )
        return await decision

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
            format_timeout_minutes(active_ms) if active_ms else "Unknown"
        )
        if active_ms:
            minutes = max(1, min(30, round(active_ms / 60_000)))
            timeout_slider.value = minutes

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

    def on_timeout_slide(e):
        minutes = round(timeout_slider.value or 1)
        timeout_current.value = format_timeout_minutes(minutes * 60_000)
        timeout_current.update()

    async def on_timeout_set(e):
        device = state["device"]
        if not device:
            return
        minutes = max(1, min(30, round(timeout_slider.value or 1)))
        ms = minutes * 60_000
        _, error = await run(lambda: set_screen_timeout(device, ms))
        if error:
            show_alert("Couldn't set screen timeout", error)
            return
        render_timeout_buttons(ms)
        page.update()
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
            await asyncio.sleep(0)
            page.update()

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
        batch = []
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
        show_dashboard_screen()
        if state["info"] is None and state["device"]:
            await load_info()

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
        show_touches_switch.value = info["show_touches"]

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

    async def on_show_touches(e):
        await run_toggle(show_touches_switch, "show_touches", set_show_touches, "show touches")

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
            code_clear_btn.visible = False
            connect_entry.value = f"{ip}:"
            connect_clear_btn.visible = True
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

    def bind_clear_button(field, clear_btn):
        def on_change(e):
            clear_btn.visible = bool(field.value)
            field.update()

        def on_clear(e):
            field.value = ""
            clear_btn.visible = False
            field.update()

        field.on_change = on_change
        clear_btn.on_click = on_clear

    bind_clear_button(pair_entry, pair_clear_btn)
    bind_clear_button(code_entry, code_clear_btn)
    bind_clear_button(connect_entry, connect_clear_btn)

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
    app_search_field.on_change = on_app_search_change
    app_search_clear_btn.on_click = on_clear_app_search

    def on_shell_input_change(e):
        shell_clear_text_btn.visible = bool(shell_input.value)
        shell_input.update()

    def on_clear_shell_input(e):
        shell_input.value = ""
        shell_clear_text_btn.visible = False
        shell_input.update()

    shell_input.on_change = on_shell_input_change
    shell_clear_text_btn.on_click = on_clear_shell_input
    shell_input.on_submit = on_run_shell
    shell_run_btn.on_click = on_run_shell
    shell_clear_btn.on_click = on_clear_shell
    display_apply_btn.on_click = on_display_apply
    display_reset_btn.on_click = on_display_reset
    wifi_switch.on_change = on_wifi
    bluetooth_switch.on_change = on_bluetooth
    airplane_switch.on_change = on_airplane
    grayscale_switch.on_change = on_grayscale
    vibration_switch.on_change = on_vibration
    rotate_switch.on_change = on_rotate
    stay_awake_switch.on_change = on_stay_awake
    show_touches_switch.on_change = on_show_touches
    brightness_slider.on_change = on_brightness_slide
    brightness_slider.on_change_end = on_brightness_set
    volume_slider.on_change = on_volume_slide
    volume_slider.on_change_end = on_volume_set
    animation_slider.on_change = on_animation_slide
    animation_slider.on_change_end = on_animation_set
    animation_reset_btn.on_click = on_animation_reset
    timeout_slider.on_change = on_timeout_slide
    timeout_slider.on_change_end = on_timeout_set
    page.window.prevent_close = True
    page.window.on_event = on_window_event

    apply_theme()
    render_screen()
    await page.window.center()
    if state["screen"] != "welcome" and state["mode"] == "wired":
        await refresh_usb()

if __name__ == "__main__":
    atexit.register(adb_kill_server)
    ft.run(main, assets_dir="assets")