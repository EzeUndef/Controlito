"""Theme and styling configuration for Controlito UI — Light, Hybrid Fintech & Minimal Dark themes."""
import sys
from tkinter import ttk
import customtkinter as ctk

THEMES = {
    "☀️ Alabaster Fintech": {
        "name": "☀️ Alabaster Fintech",
        "mode": "light",
        "primary": "#2563eb",         # Electric Royal Blue
        "primary_hover": "#1d4ed8",
        "secondary": "#475569",
        "success": "#059669",
        "danger": "#dc2626",
        "warning": "#d97706",
        "purple": "#7c3aed",
        "bg_sidebar": "#0f172a",      # Hybrid Dark Navy Sidebar
        "sidebar_card": "#1e293b",
        "sidebar_text": "#f8fafc",
        "sidebar_muted": "#94a3b8",
        "bg_main": "#f1f5f9",         # Crisp Cool Slate Canvas
        "bg_card": "#ffffff",         # Pure White Elevated Card
        "bg_card_alt": "#f8fafc",
        "bg_input": "#f8fafc",
        "border": "#cbd5e1",
        "text_main": "#0f172a",       # Deep Ink Slate
        "text_muted": "#64748b",
        "text_accent": "#2563eb",
        "chart_bg": "#ffffff",
        "chart_palette": ["#2563eb", "#059669", "#dc2626", "#d97706", "#7c3aed", "#0891b2"]
    },
    "🌿 Mint Banking": {
        "name": "🌿 Mint Banking",
        "mode": "light",
        "primary": "#0d9488",         # Crisp Banking Teal
        "primary_hover": "#0f766e",
        "secondary": "#64748b",
        "success": "#10b981",
        "danger": "#e11d48",
        "warning": "#d97706",
        "purple": "#6366f1",
        "bg_sidebar": "#ffffff",      # Pure White Minimal Sidebar
        "sidebar_card": "#f1f5f9",
        "sidebar_text": "#0f172a",
        "sidebar_muted": "#64748b",
        "bg_main": "#f3f7f5",         # Soft Mint Tint Canvas
        "bg_card": "#ffffff",
        "bg_card_alt": "#f8faf9",
        "bg_input": "#f8fafc",
        "border": "#cbd5e1",
        "text_main": "#0f172a",
        "text_muted": "#64748b",
        "text_accent": "#0d9488",
        "chart_bg": "#ffffff",
        "chart_palette": ["#0d9488", "#2563eb", "#e11d48", "#d97706", "#6366f1", "#10b981"]
    },
    "📄 Editorial Ivory": {
        "name": "📄 Editorial Ivory",
        "mode": "light",
        "primary": "#b45309",         # Warm Bronze Accent
        "primary_hover": "#92400e",
        "secondary": "#78716c",
        "success": "#15803d",
        "danger": "#b91c1c",
        "warning": "#d97706",
        "purple": "#7c3aed",
        "bg_sidebar": "#1c1917",      # Warm Stone Charcoal Sidebar
        "sidebar_card": "#292524",
        "sidebar_text": "#fafaf9",
        "sidebar_muted": "#a8a29e",
        "bg_main": "#f5f4f0",         # Daylight Alabaster Paper
        "bg_card": "#ffffff",
        "bg_card_alt": "#faf9f6",
        "bg_input": "#fafaf9",
        "border": "#d6d3d1",
        "text_main": "#1c1917",
        "text_muted": "#78716c",
        "text_accent": "#b45309",
        "chart_bg": "#ffffff",
        "chart_palette": ["#b45309", "#15803d", "#b91c1c", "#0284c7", "#7c3aed", "#57534e"]
    },
    "⚫ Carbon Minimal": {
        "name": "⚫ Carbon Minimal",
        "mode": "dark",
        "primary": "#3b82f6",         # Electric Blue on True Black
        "primary_hover": "#2563eb",
        "secondary": "#52525b",
        "success": "#10b981",
        "danger": "#ef4444",
        "warning": "#f59e0b",
        "purple": "#8b5cf6",
        "bg_sidebar": "#09090b",      # True Matte Black
        "sidebar_card": "#18181b",
        "sidebar_text": "#fafafa",
        "sidebar_muted": "#a1a1aa",
        "bg_main": "#0f0f12",         # Deep Obsidian Zinc
        "bg_card": "#18181b",         # Elevated Zinc 900
        "bg_card_alt": "#131316",
        "bg_input": "#09090b",
        "border": "#27272a",
        "text_main": "#fafafa",
        "text_muted": "#a1a1aa",
        "text_accent": "#60a5fa",
        "chart_bg": "#18181b",
        "chart_palette": ["#3b82f6", "#10b981", "#ef4444", "#f59e0b", "#8b5cf6", "#06b6d4"]
    },
    "💼 Corporate Slate": {
        "name": "💼 Corporate Slate",
        "mode": "dark",
        "primary": "#2563eb",
        "primary_hover": "#1d4ed8",
        "secondary": "#475569",
        "success": "#059669",
        "danger": "#dc2626",
        "warning": "#d97706",
        "purple": "#7c3aed",
        "bg_sidebar": "#0b1120",
        "sidebar_card": "#1e293b",
        "sidebar_text": "#f8fafc",
        "sidebar_muted": "#94a3b8",
        "bg_main": "#0f172a",
        "bg_card": "#1e293b",
        "bg_card_alt": "#172033",
        "bg_input": "#0b1120",
        "border": "#334155",
        "text_main": "#f8fafc",
        "text_muted": "#94a3b8",
        "text_accent": "#38bdf8",
        "chart_bg": "#1e293b",
        "chart_palette": ["#2563eb", "#059669", "#dc2626", "#d97706", "#7c3aed", "#0891b2"]
    },
    "🌲 Nordic Forest": {
        "name": "🌲 Nordic Forest",
        "mode": "dark",
        "primary": "#10b981",         # Private Banking Emerald
        "primary_hover": "#059669",
        "secondary": "#2d6a4f",
        "success": "#34d399",
        "danger": "#f43f5e",
        "warning": "#f59e0b",
        "purple": "#6366f1",
        "bg_sidebar": "#06100c",
        "sidebar_card": "#11241c",
        "sidebar_text": "#ecfdf5",
        "sidebar_muted": "#6ee7b7",
        "bg_main": "#0a1712",
        "bg_card": "#11241c",
        "bg_card_alt": "#0d1c16",
        "bg_input": "#06100c",
        "border": "#1f3d30",
        "text_main": "#ecfdf5",
        "text_muted": "#86efac",
        "text_accent": "#34d399",
        "chart_bg": "#11241c",
        "chart_palette": ["#10b981", "#38bdf8", "#f43f5e", "#f59e0b", "#6366f1", "#34d399"]
    }
}

# Backwards-compatible mapping for previously saved theme names
LEGACY_THEME_MAP = {
    "🏛️ Executive Charcoal": "⚫ Carbon Minimal",
    "🌊 Midnight Navy": "💼 Corporate Slate",
    "🌊 Midnight Blue": "💼 Corporate Slate",
    "🌲 Nordic Enterprise": "🌲 Nordic Forest",
    "💎 Obsidian Tech": "⚫ Carbon Minimal",
    "💎 Next-Gen Obsidian": "⚫ Carbon Minimal",
    "☕ Warm Executive": "📄 Editorial Ivory",
    "❄️ Arctic Corporate": "☀️ Alabaster Fintech",
    "🏢 Office Steel": "💼 Corporate Slate",
}


def configure_treeview_style(theme=None):
    """Configures modern corporate styling for all ttk.Treeview tables (Light & Dark)."""
    if theme is None:
        theme = ThemeManager.get_current_theme()

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    is_light = theme.get("mode", "dark") == "light"
    bg_card = theme.get("bg_card", "#1e293b")
    primary = theme.get("primary", "#2563eb")
    text_main = theme.get("text_main", "#f8fafc")
    header_bg = theme.get("bg_card_alt", "#f8fafc") if is_light else theme.get("bg_sidebar", "#0b1120")
    border_col = theme.get("border", "#334155")

    style.configure(
        "Custom.Treeview",
        background=bg_card,
        foreground=text_main,
        rowheight=32,
        fieldbackground=bg_card,
        borderwidth=0,
        relief="flat",
        font=("Segoe UI", 10)
    )

    style.configure(
        "Custom.Treeview.Heading",
        background=header_bg,
        foreground=primary,
        relief="flat",
        font=("Segoe UI Semibold", 10, "bold"),
        padding=(10, 8),
        borderwidth=0
    )

    style.map(
        "Custom.Treeview.Heading",
        background=[("active", border_col)],
        foreground=[("active", text_main)]
    )

    style.map(
        "Custom.Treeview",
        background=[("selected", primary)],
        foreground=[("selected", "#ffffff")]
    )


class ThemeManager:
    """Manages dynamic UI styling and instant theme switching across all modules."""
    _current_theme_name = "☀️ Alabaster Fintech"
    _listeners = []

    @classmethod
    def resolve_theme_name(cls, name):
        if name in THEMES:
            return name
        if name in LEGACY_THEME_MAP:
            return LEGACY_THEME_MAP[name]
        return cls._current_theme_name

    @classmethod
    def get_current_theme(cls):
        return THEMES.get(cls._current_theme_name, THEMES["☀️ Alabaster Fintech"])

    @classmethod
    def get_theme_names(cls):
        return list(THEMES.keys())

    @classmethod
    def set_theme(cls, name):
        resolved = cls.resolve_theme_name(name)
        cls._current_theme_name = resolved
        t = THEMES[resolved]

        try:
            ctk.set_appearance_mode(t.get("mode", "dark"))
        except Exception:
            pass

        updates = {
            "COLOR_PRIMARY": t["primary"],
            "COLOR_PRIMARY_HOVER": t["primary_hover"],
            "COLOR_SECONDARY": t["secondary"],
            "COLOR_SUCCESS": t["success"],
            "COLOR_DANGER": t["danger"],
            "COLOR_WARNING": t["warning"],
            "COLOR_PURPLE": t["purple"],
            "BG_SIDEBAR": t["bg_sidebar"],
            "BG_MAIN": t["bg_main"],
            "BG_CARD": t["bg_card"],
            "BG_CARD_ALT": t.get("bg_card_alt", t["bg_main"]),
            "BG_INPUT": t["bg_input"],
            "BORDER_COLOR": t["border"],
            "TEXT_MAIN": t["text_main"],
            "TEXT_MUTED": t["text_muted"],
            "TEXT_ACCENT": t["text_accent"],
        }

        # Update globals in ui.theme AND sync across already-imported ui.* modules
        globals().update(updates)
        for mod_name, mod in list(sys.modules.items()):
            if mod and mod_name.startswith("ui."):
                for attr, val in updates.items():
                    if hasattr(mod, attr):
                        setattr(mod, attr, val)

        try:
            configure_treeview_style(t)
        except Exception:
            pass

        for listener in cls._listeners:
            try:
                listener(t)
            except Exception:
                pass

    @classmethod
    def subscribe(cls, listener):
        if listener not in cls._listeners:
            cls._listeners.append(listener)


# Initial constants
_default = THEMES["☀️ Alabaster Fintech"]
COLOR_PRIMARY = _default["primary"]
COLOR_PRIMARY_HOVER = _default["primary_hover"]
COLOR_SECONDARY = _default["secondary"]
COLOR_SUCCESS = _default["success"]
COLOR_DANGER = _default["danger"]
COLOR_WARNING = _default["warning"]
COLOR_INFO = "#0284c7"
COLOR_PURPLE = _default["purple"]

BG_SIDEBAR = _default["bg_sidebar"]
BG_MAIN = _default["bg_main"]
BG_CARD = _default["bg_card"]
BG_CARD_ALT = _default.get("bg_card_alt", _default["bg_main"])
BG_INPUT = _default["bg_input"]
BORDER_COLOR = _default["border"]

TEXT_MAIN = _default["text_main"]
TEXT_MUTED = _default["text_muted"]
TEXT_ACCENT = _default["text_accent"]

# Enterprise Corporate Typography: Segoe UI Semibold for Titles & Headers, Segoe UI for Body & Tables
FONT_FAMILY_TITLE = "Segoe UI Semibold"
FONT_FAMILY_BODY = "Segoe UI"

FONT_TITLE = (FONT_FAMILY_TITLE, 20, "bold")
FONT_SUBTITLE = (FONT_FAMILY_TITLE, 15, "bold")
FONT_HEADER = (FONT_FAMILY_TITLE, 13, "bold")
FONT_BODY = (FONT_FAMILY_BODY, 11)
FONT_BODY_BOLD = (FONT_FAMILY_TITLE, 11)
FONT_SMALL = (FONT_FAMILY_BODY, 9)
FONT_STAT_NUM = (FONT_FAMILY_TITLE, 22, "bold")
