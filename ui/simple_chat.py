"""Simple Mode view: Natural language conversational chat with Free AI (Google Gemini & Groq)."""
import re
import threading
import webbrowser
import customtkinter as ctk
from tkinter import messagebox
from utils.chat_engine import FinancialChatEngine
from utils.ai_client import (
    PROVIDERS, validate_ai_key, ask_free_ai, build_web_prompt
)
from ui.theme import (
    ThemeManager, COLOR_PRIMARY, COLOR_PRIMARY_HOVER, COLOR_SUCCESS, COLOR_DANGER,
    BG_CARD, BG_MAIN, BG_SIDEBAR, TEXT_MAIN, TEXT_MUTED,
    FONT_TITLE, FONT_HEADER, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL
)


def _clean_display_text(text):
    """Removes raw markdown tokens that CTkLabel does not render."""
    if not text:
        return ""
    cleaned = re.sub(r'\*\*(.+?)\*\*', r'\1', str(text))
    cleaned = re.sub(r'(?m)^#{1,4}\s*', '', cleaned)
    return cleaned


class SimpleChatView(ctk.CTkFrame):
    def __init__(self, parent, db, on_switch_to_data=None, on_theme_change=None):
        super().__init__(parent, fg_color="transparent")
        self.db = db
        self.on_switch_to_data = on_switch_to_data
        self.on_theme_change = on_theme_change
        self.engine = FinancialChatEngine(db)
        self.chat_history = []
        self.last_user_query = ""
        self._is_busy = False

        self.build_ui()
        self._refresh_ai_status()
        self.after(200, self.post_welcome_message)

    def build_ui(self):
        curr = ThemeManager.get_current_theme()

        # Header banner
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=25, pady=(15, 8))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        lbl_title = ctk.CTkLabel(
            title_box,
            text="💬 Modo Simple — Asistente Financiero",
            font=FONT_TITLE,
            text_color=curr["text_main"]
        )
        lbl_title.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(
            title_box,
            text="Consulta tus finanzas en lenguaje natural. Conecta IA Gratuita (Gemini / Groq) o usa el motor local.",
            font=FONT_SMALL,
            text_color=curr["text_muted"]
        )
        lbl_sub.pack(anchor="w")

        # Right actions
        right_actions = ctk.CTkFrame(header, fg_color="transparent")
        right_actions.pack(side="right")

        if self.on_switch_to_data:
            btn_data = ctk.CTkButton(
                right_actions,
                text="📊 Modo Data",
                width=110,
                fg_color=curr["bg_card"],
                hover_color=curr["border"],
                font=FONT_BODY_BOLD,
                command=self.on_switch_to_data
            )
            btn_data.pack(side="right", padx=(6, 0))

        btn_web_ai = ctk.CTkButton(
            right_actions,
            text="🌐 Gemini Web",
            width=115,
            fg_color=curr["bg_card"],
            hover_color=curr["border"],
            text_color=curr["text_main"],
            font=FONT_BODY_BOLD,
            command=self.open_ai_web_with_context
        )
        btn_web_ai.pack(side="right", padx=4)

        self.btn_ai_auth = ctk.CTkButton(
            right_actions,
            text="✨ Conectar IA Gratis",
            fg_color=curr["primary"],
            hover_color=curr["primary_hover"],
            font=FONT_BODY_BOLD,
            command=self._open_ai_login_dialog
        )
        self.btn_ai_auth.pack(side="right", padx=4)

        # Chat stream scrollable frame
        self.chat_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=curr.get("bg_sidebar", "#070a12"),
            corner_radius=12
        )
        self.chat_scroll.pack(fill="both", expand=True, padx=25, pady=(4, 8))

        # Suggestion chips container (2 rows x 3 columns)
        chips_frame = ctk.CTkFrame(self, fg_color="transparent")
        chips_frame.pack(fill="x", padx=25, pady=(0, 6))
        chips_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="chip_col")

        chips = [
            "💵 ¿Cuánta plata tengo ahora?",
            "💸 ¿Cuánto gasté este mes?",
            "💳 ¿Por qué gasté más en TC que el mes pasado?",
            "🎯 Oportunidades de mejora",
            "📊 Mostrame un cuadro comparativo de gastos",
            "🔍 ¿Qué día gasté en comprar...",
        ]

        for idx, chip_text in enumerate(chips):
            r = idx // 3
            c = idx % 3
            btn_chip = ctk.CTkButton(
                chips_frame,
                text=chip_text,
                font=FONT_SMALL,
                height=28,
                fg_color=curr["bg_card"],
                hover_color=curr["border"],
                text_color=curr["text_muted"],
                command=lambda t=chip_text: self.on_chip_click(t)
            )
            btn_chip.grid(row=r, column=c, padx=3, pady=2, sticky="ew")

        # Input box toolbar
        input_bar = ctk.CTkFrame(self, fg_color=curr["bg_card"], corner_radius=12)
        input_bar.pack(fill="x", padx=25, pady=(0, 15))

        self.input_entry = ctk.CTkEntry(
            input_bar,
            placeholder_text="Escribe tu consulta aquí... (ej: '¿Por qué gasté más en TC?', 'Analizame diciembre')",
            font=FONT_BODY,
            height=44,
            fg_color="transparent",
            border_width=0,
            text_color=curr["text_main"]
        )
        self.input_entry.pack(side="left", fill="x", expand=True, padx=(15, 5), pady=4)
        self.input_entry.bind("<Return>", lambda e: self.send_message())

        self.btn_send = ctk.CTkButton(
            input_bar,
            text="Enviar ➤",
            font=FONT_BODY_BOLD,
            width=95,
            height=36,
            fg_color=curr["primary"],
            hover_color=curr["primary_hover"],
            command=self.send_message
        )
        self.btn_send.pack(side="right", padx=6, pady=4)

    def _get_ai_config(self):
        if not self.db:
            return "gemini", "", "gemini-2.5-flash"
        provider = self.db.get_setting("ai_provider", "gemini")
        if provider not in PROVIDERS:
            provider = "gemini"
        key = self.db.get_setting("ai_api_key", "")
        default_model = PROVIDERS[provider]["default_models"][0]
        model = self.db.get_setting("ai_model", default_model) or default_model
        return provider, key.strip(), model.strip()

    def _is_ai_connected(self):
        _, key, _ = self._get_ai_config()
        return bool(key)

    def _refresh_ai_status(self):
        curr = ThemeManager.get_current_theme()
        provider, key, model = self._get_ai_config()
        if key:
            p_name = PROVIDERS[provider]["short_name"]
            self.btn_ai_auth.configure(
                text=f"🟢 {p_name} ({model})",
                fg_color=curr["success"],
                hover_color="#047857"
            )
        else:
            self.btn_ai_auth.configure(
                text="✨ Conectar IA Gratis",
                fg_color=curr["primary"],
                hover_color=curr["primary_hover"]
            )

    def post_welcome_message(self):
        provider, key, model = self._get_ai_config()
        if key:
            p_name = PROVIDERS[provider]["short_name"]
            mode_line = f"🟢 Sesión activa con {p_name} ({model}) conectada a tu base financiera local."
        else:
            mode_line = (
                "⚪ Actualmente estás usando el motor local offline.\n"
                "💡 Para consultas inteligentes gratis con tu cuenta Google (sin tarjeta de crédito), "
                "hacé clic en '✨ Conectar IA Gratis' arriba a la derecha (o usa '🌐 Gemini Web')."
            )

        welcome_text = (
            "👋 ¡Hola! Bienvenido al Modo Simple de Controlito.\n\n"
            f"{mode_line}\n\n"
            "👉 Ejemplos de lo que podés consultar:\n"
            "• '¿Cuánta plata tengo ahora?'\n"
            "• '¿Cuánto gasté en noviembre?'\n"
            "• '¿Por qué gasté más en TC que el mes pasado?'\n"
            "• '¿Qué día gasté en comprar sube?'\n"
            "• 'Dame oportunidades de mejora y ahorro'"
        )
        self.add_chat_bubble(welcome_text, is_user=False)

    def on_chip_click(self, text):
        clean_text = text.split(" ", 1)[-1]
        if clean_text.endswith("..."):
            self.input_entry.delete(0, "end")
            self.input_entry.insert(0, clean_text.replace("...", " "))
            self.input_entry.focus()
        else:
            self.input_entry.delete(0, "end")
            self.input_entry.insert(0, clean_text)
            self.send_message()

    def send_message(self):
        if self._is_busy:
            return
        msg = self.input_entry.get().strip()
        if not msg:
            return

        self.last_user_query = msg
        self.input_entry.delete(0, "end")
        self.add_chat_bubble(msg, is_user=True)
        self.chat_history.append({"role": "user", "content": msg})

        if self._is_ai_connected():
            self._process_ai_reply(msg)
        else:
            self.after(80, lambda: self._process_local_reply(msg))

    def _process_local_reply(self, user_msg):
        reply = self.engine.process_query(user_msg)
        self.chat_history.append({"role": "assistant", "content": reply})
        self.add_chat_bubble(reply, is_user=False)

    def _process_ai_reply(self, user_msg):
        provider, api_key, model = self._get_ai_config()
        p_name = PROVIDERS[provider]["short_name"]

        self._is_busy = True
        self.btn_send.configure(state="disabled", text="⏳...")

        _, loading_lbl = self.add_chat_bubble(
            f"⏳ Consultando a {p_name} ({model}) con tus datos reales de Controlito...",
            is_user=False,
            return_label=True
        )
        history_snapshot = list(self.chat_history)

        def _worker():
            ok, reply = ask_free_ai(provider, api_key, model, history_snapshot, self.db)

            def _finish():
                self._is_busy = False
                self.btn_send.configure(state="normal", text="Enviar ➤")
                if ok:
                    self.chat_history.append({"role": "assistant", "content": reply})
                    loading_lbl.configure(text=_clean_display_text(reply))
                else:
                    local_reply = self.engine.process_query(user_msg)
                    combined = (
                        f"⚠️ No se pudo responder con {p_name}: {reply}\n\n"
                        f"--- Respuesta del Motor Local ---\n{local_reply}"
                    )
                    loading_lbl.configure(text=_clean_display_text(combined))
                self.after(50, lambda: self.chat_scroll._parent_canvas.yview_moveto(1.0))

            self.after(0, _finish)

        threading.Thread(target=_worker, daemon=True).start()

    def open_ai_web_with_context(self):
        """Copies current financial summary + prompt to clipboard and opens Gemini Web in the browser."""
        q_current = self.input_entry.get().strip() or self.last_user_query
        prompt = build_web_prompt(q_current, self.db)
        try:
            self.clipboard_clear()
            self.clipboard_append(prompt)
            self.update()
        except Exception:
            pass

        webbrowser.open("https://gemini.google.com/app")
        messagebox.showinfo(
            "Gemini Web Listo",
            "Se copió automáticamente tu resumen financiero actualizado (movimientos, categorías, servicios y saldos) al portapapeles.\n\n"
            "En la pestaña de Google Gemini que se abrió en tu navegador, simplemente pegá con Ctrl + V y enviá."
        )

    def _open_ai_login_dialog(self):
        """Modal dialog to connect Free AI (Google Gemini or Groq) via API Key."""
        curr = ThemeManager.get_current_theme()
        dlg = ctk.CTkToplevel(self)
        dlg.title("Conectar IA Gratuita — Google Gemini / Groq")
        dlg.geometry("540x560")
        dlg.minsize(500, 500)
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(fg_color=curr["bg_main"])
        dlg.protocol("WM_DELETE_WINDOW", lambda v=dlg: [v.grab_release(), v.destroy()])

        dlg.update_idletasks()
        try:
            x = self.winfo_rootx() + (self.winfo_width() // 2) - 270
            y = self.winfo_rooty() + (self.winfo_height() // 2) - 280
            dlg.geometry(f"+{max(10, x)}+{max(10, y)}")
        except Exception:
            pass

        ctk.CTkLabel(
            dlg,
            text="✨ Conectar IA Gratuita (Sin Tarjeta de Crédito)",
            font=FONT_HEADER,
            text_color=curr["text_main"]
        ).pack(anchor="w", padx=25, pady=(18, 4))

        ctk.CTkLabel(
            dlg,
            text="Elige un proveedor gratuito (Google Gemini con tu Gmail o Groq Cloud) para analizar tus finanzas con IA dentro de Controlito.",
            font=FONT_SMALL,
            text_color=curr["text_muted"],
            wraplength=490,
            justify="left"
        ).pack(anchor="w", padx=25, pady=(0, 12))

        saved_provider, saved_key, saved_model = self._get_ai_config()

        card = ctk.CTkFrame(dlg, fg_color=curr["bg_card"], corner_radius=10, border_width=1, border_color=curr["border"])
        card.pack(fill="x", padx=25, pady=(0, 12))

        # Provider dropdown
        ctk.CTkLabel(card, text="1. Proveedor de IA Gratuita:", font=FONT_BODY_BOLD, text_color=curr["text_main"]).pack(anchor="w", padx=16, pady=(14, 4))
        label_to_key = {v["label"]: k for k, v in PROVIDERS.items()}
        cb_provider = ctk.CTkComboBox(card, values=list(label_to_key.keys()), font=FONT_BODY)
        cb_provider.pack(fill="x", padx=16, pady=(0, 10))
        cb_provider.set(PROVIDERS[saved_provider]["label"])

        # Steps box
        lbl_steps = ctk.CTkLabel(
            card,
            text=PROVIDERS[saved_provider]["steps"],
            font=FONT_SMALL,
            text_color=curr["text_muted"],
            justify="left",
            wraplength=460
        )
        lbl_steps.pack(anchor="w", padx=16, pady=(0, 8))

        btn_get_key = ctk.CTkButton(
            card,
            text=f"🔗 Obtener API Key Gratis de {PROVIDERS[saved_provider]['short_name']}",
            font=FONT_BODY_BOLD,
            height=32,
            fg_color="transparent",
            border_width=1,
            border_color=curr["primary"],
            text_color=curr["text_accent"],
            hover_color=curr["bg_main"],
            command=lambda: webbrowser.open(PROVIDERS[label_to_key[cb_provider.get()]]["key_url"])
        )
        btn_get_key.pack(fill="x", padx=16, pady=(0, 12))

        # API Key Entry
        ctk.CTkLabel(card, text="2. Pega tu API Key (se guarda 100% local):", font=FONT_BODY_BOLD, text_color=curr["text_main"]).pack(anchor="w", padx=16, pady=(0, 4))
        ent_key = ctk.CTkEntry(
            card,
            font=FONT_BODY,
            show="•",
            placeholder_text=PROVIDERS[saved_provider]["key_placeholder"]
        )
        ent_key.pack(fill="x", padx=16, pady=(0, 10))
        if saved_key:
            ent_key.insert(0, saved_key)

        # Model selection
        ctk.CTkLabel(card, text="3. Modelo:", font=FONT_SMALL, text_color=curr["text_muted"]).pack(anchor="w", padx=16, pady=(0, 4))
        cb_model = ctk.CTkComboBox(card, values=PROVIDERS[saved_provider]["default_models"], font=FONT_BODY)
        cb_model.pack(fill="x", padx=16, pady=(0, 14))
        cb_model.set(saved_model if saved_model in PROVIDERS[saved_provider]["default_models"] else PROVIDERS[saved_provider]["default_models"][0])

        def on_provider_change(_=None):
            pkey = label_to_key[cb_provider.get()]
            pinfo = PROVIDERS[pkey]
            lbl_steps.configure(text=pinfo["steps"])
            btn_get_key.configure(text=f"🔗 Obtener API Key Gratis de {pinfo['short_name']}")
            ent_key.configure(placeholder_text=pinfo["key_placeholder"])
            cb_model.configure(values=pinfo["default_models"])
            cb_model.set(pinfo["default_models"][0])

        cb_provider.configure(command=on_provider_change)

        lbl_status = ctk.CTkLabel(dlg, text="", font=FONT_SMALL, text_color=curr["text_muted"], wraplength=490)
        lbl_status.pack(padx=25, pady=(0, 8))

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=25, pady=(0, 18))

        def do_connect():
            pkey = label_to_key[cb_provider.get()]
            raw_key = ent_key.get().strip()
            chosen_model = cb_model.get().strip() or PROVIDERS[pkey]["default_models"][0]
            lbl_status.configure(text=f"⏳ Verificando clave con {PROVIDERS[pkey]['short_name']}...", text_color=curr["text_accent"])
            dlg.update()

            def _verify():
                ok, msg, discovered = validate_ai_key(pkey, raw_key)

                def _done():
                    if ok:
                        final_model = chosen_model
                        if discovered and chosen_model not in discovered:
                            final_model = discovered[0]
                        self.db.set_setting("ai_provider", pkey)
                        self.db.set_setting("ai_api_key", raw_key)
                        self.db.set_setting("ai_model", final_model)
                        self._refresh_ai_status()
                        dlg.destroy()
                        self.add_chat_bubble(
                            f"🟢 ¡{PROVIDERS[pkey]['short_name']} conectado gratis ({final_model})! Ya podés hacer cualquier consulta sobre tus finanzas.",
                            is_user=False
                        )
                    else:
                        lbl_status.configure(text=f"❌ {msg}", text_color=curr["danger"])

                self.after(0, _done)

            threading.Thread(target=_verify, daemon=True).start()

        def do_disconnect():
            self.db.set_setting("ai_api_key", "")
            self._refresh_ai_status()
            dlg.destroy()
            self.add_chat_bubble("⚪ Sesión de IA desconectada. Volviste al Modo Local offline.", is_user=False)

        ctk.CTkButton(
            btn_row,
            text="✓ Verificar y Conectar Gratis",
            fg_color=curr["success"],
            hover_color="#059669",
            font=FONT_BODY_BOLD,
            height=38,
            command=do_connect
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        if saved_key:
            ctk.CTkButton(
                btn_row,
                text="🚪 Desconectar",
                fg_color=curr["danger"],
                hover_color="#b91c1c",
                font=FONT_BODY_BOLD,
                height=38,
                command=do_disconnect
            ).pack(side="right")

    def add_chat_bubble(self, text, is_user=False, return_label=False):
        curr = ThemeManager.get_current_theme()
        clean_text = _clean_display_text(text)

        bubble_row = ctk.CTkFrame(self.chat_scroll, fg_color="transparent")
        bubble_row.pack(fill="x", pady=6, padx=10)

        side = "right" if is_user else "left"
        bubble_color = curr["primary"] if is_user else curr["bg_card"]
        text_color = "#ffffff" if is_user else curr["text_main"]

        bubble = ctk.CTkFrame(bubble_row, fg_color=bubble_color, corner_radius=12)
        bubble.pack(side=side, anchor="e" if is_user else "w", padx=5)

        if is_user:
            prefix = "Tú: "
        elif self._is_ai_connected():
            pkey, _, _ = self._get_ai_config()
            prefix = f"✨ {PROVIDERS[pkey]['short_name']} + Controlito: "
        else:
            prefix = "🤖 Controlito: "

        lbl_head = ctk.CTkLabel(
            bubble,
            text=prefix,
            font=FONT_SMALL,
            text_color="#ffffff" if is_user else curr["text_accent"]
        )
        lbl_head.pack(anchor="w", padx=14, pady=(8, 2))

        lbl_text = ctk.CTkLabel(
            bubble,
            text=clean_text,
            font=FONT_BODY,
            text_color=text_color,
            wraplength=680,
            justify="left"
        )
        lbl_text.pack(anchor="w", padx=14, pady=(0, 10))

        if not return_label and not is_user and any(kw in clean_text.lower() for kw in ["cuadro comparativo", "modo data", "desglose"]):
            if self.on_switch_to_data:
                btn_action = ctk.CTkButton(
                    bubble,
                    text="📊 Ver panel completo en Modo Data",
                    font=FONT_SMALL,
                    height=28,
                    fg_color=curr["bg_main"],
                    hover_color=curr["border"],
                    command=self.on_switch_to_data
                )
                btn_action.pack(anchor="w", padx=14, pady=(0, 10))

        self.after(50, lambda: self.chat_scroll._parent_canvas.yview_moveto(1.0))
        if return_label:
            return bubble_row, lbl_text
        return bubble_row
