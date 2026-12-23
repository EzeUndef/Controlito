"""Sidebar navigation menu for Controlito."""
import customtkinter as ctk
from ui.theme import (
    ThemeManager, FONT_TITLE, FONT_BODY_BOLD, FONT_SMALL
)


class Sidebar(ctk.CTkFrame):
    def __init__(self, parent, on_navigate, on_import_excel=None, on_toggle_mode=None, on_theme_change=None, initial_theme=None, on_reset_onboarding=None, db=None):
        curr = ThemeManager.get_current_theme()
        super().__init__(parent, fg_color=curr["bg_sidebar"], width=220, corner_radius=0)
        self.on_navigate = on_navigate
        self.on_import_excel = on_import_excel
        self.on_toggle_mode = on_toggle_mode
        self.on_theme_change = on_theme_change
        self.initial_theme = ThemeManager.resolve_theme_name(initial_theme or "☀️ Alabaster Fintech")
        self.on_reset_onboarding = on_reset_onboarding
        self.db = db
        self.buttons = {}
        self.active_tab = "dashboard"

        self.build_ui()

    def build_ui(self):
        for w in self.winfo_children():
            w.destroy()
        self.buttons = {}

        curr = ThemeManager.get_current_theme()
        s_text = curr.get("sidebar_text", curr["text_main"])
        s_muted = curr.get("sidebar_muted", curr["text_muted"])
        s_card = curr.get("sidebar_card", curr["bg_card"])
        self.configure(fg_color=curr["bg_sidebar"])

        # App branding header
        brand_frame = ctk.CTkFrame(self, fg_color="transparent")
        brand_frame.pack(fill="x", padx=15, pady=(16, 12))

        lbl_logo = ctk.CTkLabel(brand_frame, text="🏦 Controlito", font=FONT_TITLE, text_color=curr["primary"])
        lbl_logo.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(brand_frame, text="Gestión Financiera v1.3.0", font=FONT_SMALL, text_color=s_muted)
        lbl_sub.pack(anchor="w")

        # Mode Selector (Modo Simple vs Modo Data)
        lbl_mode = ctk.CTkLabel(self, text="EXPERIENCIA:", font=("Segoe UI", 8, "bold"), text_color=s_muted)
        lbl_mode.pack(anchor="w", padx=15, pady=(0, 2))

        self.mode_var = ctk.StringVar(value="📊 Data")
        self.mode_seg = ctk.CTkSegmentedButton(
            self,
            values=["💬 Simple", "📊 Data"],
            variable=self.mode_var,
            font=FONT_SMALL,
            command=self._on_mode_change
        )
        self.mode_seg.set("📊 Data")
        self.mode_seg.pack(fill="x", padx=12, pady=(0, 10))

        # Navigation menu items
        nav_items = [
            ("chat", "💬 Chat Asistente"),
            ("dashboard", "📊 Dashboard"),
            ("transactions", "💰 Movimientos"),
            ("categories", "🏷️ Categorías"),
            ("services", "⚡ Servicios"),
            ("bank_accounts", "🏦 Bancos & Ahorros"),
            ("budget", "📋 Presupuesto"),
            ("advisor", "🧠 Asesor & Detective"),
            ("settings", "⚙️ Configuración"),
        ]

        for key, label in nav_items:
            is_act = (key == self.active_tab)
            btn = ctk.CTkButton(
                self,
                text=label,
                anchor="w",
                font=FONT_BODY_BOLD,
                height=34,
                corner_radius=8,
                fg_color=curr["primary"] if is_act else "transparent",
                text_color="#ffffff" if is_act else s_muted,
                hover_color=curr["primary_hover"],
                command=lambda k=key: self.select_tab(k)
            )
            btn.pack(fill="x", padx=10, pady=1)
            self.buttons[key] = btn

        # Spacer to push bottom utilities down
        spacer = ctk.CTkFrame(self, fg_color="transparent")
        spacer.pack(fill="both", expand=True)

        # Quick Theme Selector in Sidebar
        bottom_frame = ctk.CTkFrame(self, fg_color="transparent")
        bottom_frame.pack(fill="x", padx=10, pady=(4, 10))

        theme_box = ctk.CTkFrame(bottom_frame, fg_color=s_card, corner_radius=8)
        theme_box.pack(fill="x", pady=(0, 6))

        lbl_theme = ctk.CTkLabel(theme_box, text="🎨 Tema:", font=("Segoe UI", 8, "bold"), text_color=s_muted)
        lbl_theme.pack(anchor="w", padx=10, pady=(4, 1))

        self.cb_theme = ctk.CTkComboBox(
            theme_box,
            values=ThemeManager.get_theme_names(),
            font=FONT_SMALL,
            height=26,
            command=self._on_theme_selected
        )
        self.cb_theme.set(ThemeManager._current_theme_name)
        self.cb_theme.pack(fill="x", padx=6, pady=(0, 6))

        lbl_sec = ctk.CTkLabel(
            bottom_frame,
            text="🔒 100% Local & Open Source",
            font=("Segoe UI", 8),
            text_color=s_muted,
            justify="center"
        )
        lbl_sec.pack(pady=(2, 0))

    def apply_theme(self):
        """Rebuilds sidebar cleanly with the newly selected theme colors."""
        self.initial_theme = ThemeManager._current_theme_name
        self.build_ui()

    def open_settings_dialog(self):
        self.select_tab("settings")

    def _on_theme_selected(self, val):
        ThemeManager.set_theme(val)
        if self.db:
            self.db.set_setting("theme", val)
        if self.on_theme_change:
            self.on_theme_change(val)

    def _on_mode_change(self, val):
        if self.on_toggle_mode:
            mode = "simple" if "Simple" in val else "data"
            self.on_toggle_mode(mode)

    def select_tab(self, key):
        self.active_tab = key
        curr = ThemeManager.get_current_theme()
        s_muted = curr.get("sidebar_muted", curr["text_muted"])
        for k, btn in self.buttons.items():
            if k == key:
                btn.configure(fg_color=curr["primary"], text_color="#ffffff")
            else:
                btn.configure(fg_color="transparent", text_color=s_muted)
        self.on_navigate(key)
