"""Constants, hardware button definitions, action catalogs, and templates."""

from pathlib import Path

APP_NAME = "ELECOM HUGE Control"
APP_ID = "elecom-huge-control"
VIRTUAL_DEVICE_NAME = "ELECOM HUGE Filtered Pointer"
ASSET_MOUSE_PNG = Path(__file__).resolve().parent / "assets" / "elecom_huge.png"
CONFIG_DIR = Path.home() / ".config" / APP_ID
CONFIG_PATH = CONFIG_DIR / "config.json"
CACHE_DIR = Path.home() / ".cache" / APP_ID
SOCKET_PATH = CACHE_DIR / "daemon.sock"
PID_PATH = CACHE_DIR / "daemon.pid"
LOG_PATH = CACHE_DIR / "daemon.log"
AUTOSTART_PATH = Path.home() / ".config" / "autostart" / f"{APP_ID}.desktop"
DESKTOP_ENTRY_PATH = Path.home() / ".local" / "share" / "applications" / f"{APP_ID}.desktop"
ICON_PATH = Path.home() / ".local" / "share" / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png"

ELECOM_VENDOR_ID = 0x056E  # 1390
ELECOM_HUGE_PRODUCTS = {
    0x010C: "ELECOM HUGE Wired (M-HT1URBK)",
    0x010D: "ELECOM HUGE Wireless (M-HT1DRBK)",
}

# All 8 discrete clickable physical buttons on the ELECOM HUGE (plus wheel/tilt axes 4-7)
BUTTON_ORDER = [1, 2, 3, 8, 9, 10, 11, 12]

BUTTONS = {
    1: {
        "id": 1,
        "code": "L",
        "name": "Left Click",
        "zone": "Thumb Lower Curve (L)",
        "description": "Sculpted thumb button below the scroll wheel",
        "default_label": "Left Click",
    },
    2: {
        "id": 2,
        "code": "M",
        "name": "Middle Click",
        "zone": "Thumb Scroll Wheel",
        "description": "Pressing the thumb scroll wheel straight in",
        "default_label": "Middle Click",
    },
    3: {
        "id": 3,
        "code": "R",
        "name": "Right Click",
        "zone": "Top-Right Inner Key (R)",
        "description": "Long vertical key directly right of the trackball",
        "default_label": "Right Click",
    },
    8: {
        "id": 8,
        "code": "Back",
        "name": "Back Button",
        "zone": "Thumb Side (Lower)",
        "description": "Lower thumb navigation button just above the scroll wheel",
        "default_label": "Browser Back (Btn 8)",
    },
    9: {
        "id": 9,
        "code": "Fwd",
        "name": "Forward Button",
        "zone": "Thumb Side (Upper)",
        "description": "Upper thumb navigation button below Fn1/Fn2",
        "default_label": "Browser Forward (Btn 9)",
    },
    10: {
        "id": 10,
        "code": "Fn1",
        "name": "Fn1",
        "zone": "Ball Rim Outer-Left",
        "description": "Outer-left angled button along the trackball rim",
        "default_label": "Unassigned (Btn 10)",
    },
    11: {
        "id": 11,
        "code": "Fn2",
        "name": "Fn2",
        "zone": "Ball Rim Lower-Left",
        "description": "Inner angled button below Fn1 along the trackball rim",
        "default_label": "Unassigned (Btn 11)",
    },
    12: {
        "id": 12,
        "code": "Fn3",
        "name": "Fn3",
        "zone": "Top-Right Outer Key",
        "description": "Outer long vertical key to the right of Right Click",
        "default_label": "Unassigned (Btn 12)",
    },
}

ACTION_TYPES = [
    ("default", "Default (Native)"),
    ("mouse_button", "Mouse Button"),
    ("double_click", "Double Click"),
    ("triple_click", "Triple Click"),
    ("drag_lock", "Drag Lock (Toggle Left-Click Hold)"),
    ("ball_scroll", "Ball Scroll (Drag-to-Scroll)"),
    ("precision_hold", "Precision Slow Mode (Hold)"),
    ("precision_toggle", "Precision Slow Mode (Toggle)"),
    ("shortcut", "Keyboard Shortcut"),
    ("hold_key", "Hold Key / Modifier"),
    ("media", "Media & System Key"),
    ("command", "Run Custom Command"),
    ("disabled", "Disabled"),
]

MOUSE_TARGET_BUTTONS = [
    (1, "Left Click (Button 1)"),
    (2, "Middle Click (Button 2)"),
    (3, "Right Click (Button 3)"),
    (8, "Back (Button 8)"),
    (9, "Forward (Button 9)"),
    (10, "Button 10 (Raw)"),
    (11, "Button 11 (Raw)"),
    (12, "Button 12 (Raw)"),
]

SHORTCUT_PRESETS = [
    ("Copy (Ctrl+C)", "Ctrl+C"),
    ("Paste (Ctrl+V)", "Ctrl+V"),
    ("Cut (Ctrl+X)", "Ctrl+X"),
    ("Undo (Ctrl+Z)", "Ctrl+Z"),
    ("Redo (Ctrl+Shift+Z)", "Ctrl+Shift+Z"),
    ("Select All (Ctrl+A)", "Ctrl+A"),
    ("Close Tab (Ctrl+W)", "Ctrl+W"),
    ("Reopen Closed Tab (Ctrl+Shift+T)", "Ctrl+Shift+T"),
    ("New Tab (Ctrl+T)", "Ctrl+T"),
    ("Next Tab (Ctrl+Tab)", "Ctrl+Tab"),
    ("Previous Tab (Ctrl+Shift+Tab)", "Ctrl+Shift+Tab"),
    ("Switch Window (Alt+Tab)", "Alt+Tab"),
    ("Close Window (Alt+F4)", "Alt+F4"),
    ("Show Desktop (Super+D)", "Super+D"),
    ("Page Up", "Page_Up"),
    ("Page Down", "Page_Down"),
    ("Enter / Return", "Return"),
    ("Escape", "Escape"),
    ("Delete", "Delete"),
]

HOLD_KEY_PRESETS = [
    ("Shift (Pan / Constrain)", "Shift_L"),
    ("Ctrl (Snap / Multi-Select)", "Control_L"),
    ("Alt (Orbit / Inspect)", "Alt_L"),
    ("Space (Pan Canvas / Play)", "space"),
    ("Super (Window Drag)", "Super_L"),
    ("Tab", "Tab"),
]

MEDIA_ACTIONS = {
    "vol_up": ("Volume Up", "XF86_AudioRaiseVolume"),
    "vol_down": ("Volume Down", "XF86_AudioLowerVolume"),
    "mute": ("Mute / Unmute", "XF86_AudioMute"),
    "play_pause": ("Play / Pause", "XF86_AudioPlay"),
    "next_track": ("Next Track", "XF86_AudioNext"),
    "prev_track": ("Previous Track", "XF86_AudioPrev"),
    "browser_back": ("Browser Back", "XF86_Back"),
    "browser_forward": ("Browser Forward", "XF86_Forward"),
    "screenshot": ("Screenshot (Print Screen)", "Print"),
}

# Mapping human-readable key tokens -> X11 keysym names
KEY_TOKEN_TO_KEYSYM = {
    "ctrl": "Control_L",
    "control": "Control_L",
    "control_l": "Control_L",
    "control_r": "Control_R",
    "shift": "Shift_L",
    "shift_l": "Shift_L",
    "shift_r": "Shift_R",
    "alt": "Alt_L",
    "alt_l": "Alt_L",
    "alt_r": "Alt_R",
    "super": "Super_L",
    "meta": "Super_L",
    "super_l": "Super_L",
    "super_r": "Super_R",
    "enter": "Return",
    "return": "Return",
    "esc": "Escape",
    "escape": "Escape",
    "space": "space",
    "tab": "Tab",
    "backspace": "BackSpace",
    "del": "Delete",
    "delete": "Delete",
    "ins": "Insert",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "pgup": "Prior",
    "pageup": "Prior",
    "page_up": "Prior",
    "prior": "Prior",
    "pgdn": "Next",
    "pagedown": "Next",
    "page_down": "Next",
    "next": "Next",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
    "print": "Print",
    "prtsc": "Print",
    "menu": "Menu",
    "-": "minus",
    "=": "equal",
    "+": "plus",
    "/": "slash",
    "\\": "backslash",
    "[": "bracketleft",
    "]": "bracketright",
    ",": "comma",
    ".": "period",
    ";": "semicolon",
    "'": "apostrophe",
    "`": "grave",
}

MODIFIER_TOKENS = {"ctrl", "control", "control_l", "control_r", "shift", "shift_l", "shift_r", "alt", "alt_l", "alt_r", "super", "meta", "super_l", "super_r"}


def default_action() -> dict:
    return {"type": "default"}


def make_default_buttons() -> dict:
    return {str(btn_id): default_action() for btn_id in BUTTON_ORDER}


def make_default_pointer() -> dict:
    return {
        "accel_speed": 0.0,
        "accel_profile": "adaptive",  # "adaptive" | "flat"
        "precision_speed": -0.85,
        "ball_scroll_enabled": False,
        "ball_scroll_button": 12,
        "ball_scroll_lock": False,
        "natural_scrolling": False,
        "horizontal_scroll": True,
        "scroll_distance": 15,
        "rotation_angle": 0.0,
        "left_handed": False,
        "middle_emulation": False,
    }


def make_default_fixes() -> dict:
    return {
        "scroll_antijitter_enabled": True,
        "scroll_mute_wheel": False,
        "scroll_reversal_lock_ms": 180,
        "scroll_debounce_ms": 25,
        "scroll_require_confirm": False,
        "left_debounce_enabled": True,
        "left_release_debounce_ms": 55,
        "left_chatter_guard_ms": 50,
        "right_debounce_enabled": False,
        "middle_debounce_enabled": False,
        "other_release_debounce_ms": 40,
        "other_chatter_guard_ms": 40,
    }


PROFILE_TEMPLATES = {
    "Default (Clean)": {
        "buttons": make_default_buttons(),
        "pointer": {},
    },
    "Hardware Rescue (Backup Left on Fn1 + Ball-Scroll on Fn3)": {
        "buttons": {
            "1": {"type": "default"},
            "2": {"type": "default"},
            "3": {"type": "default"},
            "8": {"type": "default"},
            "9": {"type": "default"},
            "10": {"type": "mouse_button", "button": 1},
            "11": {"type": "drag_lock"},
            "12": {"type": "ball_scroll"},
        },
        "pointer": {
            "ball_scroll_enabled": True,
            "ball_scroll_button": 12,
            "ball_scroll_lock": False,
        },
    },
    "Productivity (Copy / Paste / Ball-Scroll)": {
        "buttons": {
            "1": {"type": "default"},
            "2": {"type": "default"},
            "3": {"type": "default"},
            "8": {"type": "default"},
            "9": {"type": "default"},
            "10": {"type": "shortcut", "value": "Ctrl+C"},
            "11": {"type": "shortcut", "value": "Ctrl+V"},
            "12": {"type": "ball_scroll"},
        },
        "pointer": {
            "ball_scroll_enabled": True,
            "ball_scroll_button": 12,
            "ball_scroll_lock": False,
        },
    },
    "Browser & Tabs": {
        "buttons": {
            "1": {"type": "default"},
            "2": {"type": "default"},
            "3": {"type": "default"},
            "8": {"type": "default"},
            "9": {"type": "default"},
            "10": {"type": "shortcut", "value": "Ctrl+Shift+T"},
            "11": {"type": "shortcut", "value": "Ctrl+W"},
            "12": {"type": "ball_scroll"},
        },
        "pointer": {
            "ball_scroll_enabled": True,
            "ball_scroll_button": 12,
        },
    },
    "3D / CAD (Blender & OrcaSlicer)": {
        "buttons": {
            "1": {"type": "default"},
            "2": {"type": "default"},
            "3": {"type": "default"},
            "8": {"type": "default"},
            "9": {"type": "default"},
            "10": {"type": "hold_key", "value": "Shift_L"},
            "11": {"type": "precision_hold"},
            "12": {"type": "ball_scroll"},
        },
        "pointer": {
            "ball_scroll_enabled": True,
            "ball_scroll_button": 12,
            "precision_speed": -0.85,
        },
    },
}
