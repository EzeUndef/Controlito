"""Simple Mode view: Natural language conversational chat with optional ChatGPT (OpenAI) integration."""
import re
import threading
import webbrowser
import customtkinter as ctk
from tkinter import messagebox
from utils.chat_engine import FinancialChatEngine
from utils.openai_client import (
    OPENAI_MODELS, OPENAI_API_KEYS_URL, CHATGPT_WEB_URL,
    validate_openai_key, ask_chatgpt, build_web_prompt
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
            text="Consulta tus finanzas en lenguaje natural. Conecta ChatGPT para análisis libres con IA o usa el modo local.",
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
                width=115,
                fg_color=curr["bg_card"],
                hover_color=curr["border"],
                font=FONT_BODY_BOLD,
                command=self.on_switch_to_data
            )
            btn_data.pack(side="right", padx=(6, 0))

        btn_web_gpt = ctk.CTkButton(
            right_actions,
            text="🌐 ChatGPT Web",
            width=125,
            fg_color=curr["bg_card"],
            hover_color=curr["border"],
            text_color=curr["text_main"],
            font=FONT_BODY_BOLD,
            command=self.open_chatgpt_web_with_context
        )
        btn_web_gpt.pack(side="right", padx=4)

        self.btn_chatgpt_auth = ctk.CTkButton(
            right_actions,
            text="🔑 Conectar ChatGPT",
            fg_color=curr["primary"],
            hover_color=curr["primary_hover"],
            font=FONT_BODY_BOLD,
            command=self._open_chatgpt_login_dialog
        )
        self.btn_chatgpt_auth.pack(side="right", padx=4)

        # Chat stream scrollable frame
        self.chat_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=curr.get("bg_sidebar", "#070a12"),
            corner_radius=12
        )
        self.chat_scroll.pack(fill="both", expand=True, padx=25, pady=(4, 8))

        # Suggestion chips container (2 rows x 3 columns so nothing gets clipped off screen)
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

    def _is_chatgpt_connected(self):
        key = self.db.get_setting("openai_api_key", "") if self.db else ""
        return bool(key and key.strip().startswith("sk-"))

    def _refresh_ai_status(self):
        curr = ThemeManager.get_current_theme()
        if self._is_chatgpt_connected():
            model = self.db.get_setting("openai_model", "gpt-4o-mini")
            self.btn_chatgpt_auth.configure(
                text=f"🟢 ChatGPT ({model})",
                fg_color=curr["success"],
                hover_color="#047857"
            )
        else:
            self.btn_chatgpt_auth.configure(
                text="🔑 Conectar ChatGPT",
                fg_color=curr["primary"],
                hover_color=curr["primary_hover"]
            )

    def post_welcome_message(self):
        if self._is_chatgpt_connected():
            model = self.db.get_setting("openai_model", "gpt-4o-mini")
            mode_line = f"🟢 Sesión activa con ChatGPT ({model}) conectada a tu base financiera local."
        else:
            mode_line = (
                "⚪ Actualmente estás usando el motor local offline.\n"
                "💡 Para consultas libres con Inteligencia Artificial, hacé clic en '🔑 Conectar ChatGPT' arriba a la derecha (o usa '🌐 ChatGPT Web' para abrirlo en tu navegador con tus datos ya copiados)."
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

        if self._is_chatgpt_connected():
            self._process_chatgpt_reply(msg)
        else:
            self.after(80, lambda: self._process_local_reply(msg))

    def _process_local_reply(self, user_msg):
        reply = self.engine.process_query(user_msg)
        self.chat_history.append({"role": "assistant", "content": reply})
        self.add_chat_bubble(reply, is_user=False)

    def _process_chatgpt_reply(self, user_msg):
        self._is_busy = True
        self.btn_send.configure(state="disabled", text="⏳...")

        loading_row, loading_lbl = self.add_chat_bubble(
            "⏳ Consultando a ChatGPT con tus datos reales de Controlito...",
            is_user=False,
            return_label=True
        )

        api_key = self.db.get_setting("openai_api_key", "")
        model = self.db.get_setting("openai_model", "gpt-4o-mini")
        history_snapshot = list(self.chat_history)

        def _worker():
            ok, reply = ask_chatgpt(api_key, model, history_snapshot, self.db)

            def _finish():
                self._is_busy = False
                self.btn_send.configure(state="normal", text="Enviar ➤")
                if ok:
                    self.chat_history.append({"role": "assistant", "content": reply})
                    loading_lbl.configure(text=_clean_display_text(reply))
                else:
                    # Show error and fallback local analysis cleanly
                    local_reply = self.engine.process_query(user_msg)
                    combined = (
                        f"⚠️ No se pudo responder con ChatGPT: {reply}\n\n"
                        f"--- Respuesta del Motor Local ---\n{local_reply}"
                    )
                    loading_lbl.configure(text=_clean_display_text(combined))
                self.after(50, lambda: self.chat_scroll._parent_canvas.yview_moveto(1.0))

            self.after(0, _finish)

        threading.Thread(target=_worker, daemon=True).start()

    def open_chatgpt_web_with_context(self):
        """Copies current financial summary + prompt to clipboard and opens chatgpt.com in the browser."""
        q_current = self.input_entry.get().strip() or self.last_user_query
        prompt = build_web_prompt(q_current, self.db)
        try:
            self.clipboard_clear()
            self.clipboard_append(prompt)
            self.update()
        except Exception:
            pass

        webbrowser.open(CHATGPT_WEB_URL)
        messagebox.showinfo(
            "ChatGPT Web Listo",
            "Se copió automáticamente tu resumen financiero actualizado (movimientos, categorías, servicios y saldos) al portapapeles.\n\n"
            "En la pestaña de ChatGPT que se abrió en tu navegador, simplemente pegá con Ctrl + V y enviá."
        )

    def _open_chatgpt_login_dialog(self):
        """Modal dialog to sign in / connect OpenAI ChatGPT API Key cleanly."""
        curr = ThemeManager.get_current_theme()
        dlg = ctk.CTkToplevel(self)
        dlg.title("Conectar Cuenta ChatGPT / OpenAI")
        dlg.geometry("520x500")
        dlg.minsize(480, 460)
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(fg_color=curr["bg_main"])
        dlg.protocol("WM_DELETE_WINDOW", lambda v=dlg: [v.grab_release(), v.destroy()])

        dlg.update_idletasks()
        try:
            x = self.winfo_rootx() + (self.winfo_width() // 2) - 260
            y = self.winfo_rooty() + (self.winfo_height() // 2) - 250
            dlg.geometry(f"+{max(10, x)}+{max(10, y)}")
        except Exception:
            pass

        ctk.CTkLabel(
            dlg,
            text="🤖 Integración con ChatGPT (OpenAI)",
            font=FONT_HEADER,
            text_color=curr["text_main"]
        ).pack(anchor="w", padx=25, pady=(18, 4))

        ctk.CTkLabel(
            dlg,
            text="Inicia sesión conectando tu clave API de OpenAI para que el asistente responda dentro de Controlito usando IA real sobre tus datos locales.",
            font=FONT_SMALL,
            text_color=curr["text_muted"],
            wraplength=470,
            justify="left"
        ).pack(anchor="w", padx=25, pady=(0, 12))

        card = ctk.CTkFrame(dlg, fg_color=curr["bg_card"], corner_radius=10, border_width=1, border_color=curr["border"])
        card.pack(fill="x", padx=25, pady=(0, 12))

        ctk.CTkLabel(card, text="OpenAI API Key (se guarda 100% local en tu PC):", font=FONT_BODY_BOLD, text_color=curr["text_main"]).pack(anchor="w", padx=16, pady=(14, 4))

        existing_key = self.db.get_setting("openai_api_key", "") if self.db else ""
        ent_key = ctk.CTkEntry(card, font=FONT_BODY, show="•", placeholder_text="sk-proj-...")
        ent_key.pack(fill="x", padx=16, pady=(0, 10))
        if existing_key:
            ent_key.insert(0, existing_key)

        ctk.CTkLabel(card, text="Modelo de ChatGPT:", font=FONT_SMALL, text_color=curr["text_muted"]).pack(anchor="w", padx=16, pady=(0, 4))
        cb_model = ctk.CTkComboBox(card, values=OPENAI_MODELS, font=FONT_BODY)
        cb_model.pack(fill="x", padx=16, pady=(0, 12))
        cb_model.set(self.db.get_setting("openai_model", "gpt-4o-mini") if self.db else "gpt-4o-mini")

        btn_get_key = ctk.CTkButton(
            card,
            text="🔗 Obtener / Crear mi API Key en platform.openai.com",
            font=FONT_SMALL,
            height=30,
            fg_color="transparent",
            border_width=1,
            border_color=curr["border"],
            text_color=curr["text_accent"],
            hover_color=curr["bg_main"],
            command=lambda: webbrowser.open(OPENAI_API_KEYS_URL)
        )
        btn_get_key.pack(fill="x", padx=16, pady=(0, 14))

        # Info box explaining Web vs API login honestly
        note_box = ctk.CTkFrame(dlg, fg_color=curr["bg_card"], corner_radius=8)
        note_box.pack(fill="x", padx=25, pady=(0, 14))
        ctk.CTkLabel(
            note_box,
            text=(
                "ℹ️ Nota sobre cuentas ChatGPT Free/Plus:\n"
                "OpenAI no permite iniciar sesión con usuario/contraseña web dentro de apps externas; "
                "para uso integrado requiere API Key. Si preferís usar tu sesión web gratuita/Plus sin clave API, "
                "usá el botón '🌐 ChatGPT Web' que copia tu contexto y abre chatgpt.com."
            ),
            font=FONT_SMALL,
            text_color=curr["text_muted"],
            wraplength=455,
            justify="left"
        ).pack(padx=12, pady=10, anchor="w")

        lbl_status = ctk.CTkLabel(dlg, text="", font=FONT_SMALL, text_color=curr["text_muted"])
        lbl_status.pack(padx=25, pady=(0, 6))

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=25, pady=(0, 18))

        def do_connect():
            raw_key = ent_key.get().strip()
            chosen_model = cb_model.get().strip() or "gpt-4o-mini"
            lbl_status.configure(text="⏳ Verificando credenciales con OpenAI...", text_color=curr["text_accent"])
            dlg.update()

            def _verify():
                ok, msg = validate_openai_key(raw_key)

                def _done():
                    if ok:
                        self.db.set_setting("openai_api_key", raw_key)
                        self.db.set_setting("openai_model", chosen_model)
                        self._refresh_ai_status()
                        dlg.destroy()
                        self.add_chat_bubble(
                            f"🟢 ¡ChatGPT conectado ({chosen_model})! Ya podés hacer cualquier consulta sobre tus finanzas.",
                            is_user=False
                        )
                    else:
                        lbl_status.configure(text=f"❌ {msg}", text_color=curr["danger"])

                self.after(0, _done)

            threading.Thread(target=_verify, daemon=True).start()

        def do_disconnect():
            self.db.set_setting("openai_api_key", "")
            self._refresh_ai_status()
            dlg.destroy()
            self.add_chat_bubble("⚪ Sesión de ChatGPT desconectada. Volviste al Modo Local offline.", is_user=False)

        ctk.CTkButton(
            btn_row,
            text="✓ Verificar y Conectar",
            fg_color=curr["success"],
            hover_color="#059669",
            font=FONT_BODY_BOLD,
            height=38,
            command=do_connect
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        if existing_key:
            ctk.CTkButton(
                btn_row,
                text="🚪 Cerrar Sesión",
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

        prefix = "Tú: " if is_user else ("🤖 ChatGPT + Controlito: " if self._is_chatgpt_connected() else "🤖 Controlito: ")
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
