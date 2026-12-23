"""Simple Mode view: Natural language conversational chat powered 100% locally by Ollama."""
import re
import queue
import threading
import customtkinter as ctk
from tkinter import messagebox
from utils.chat_engine import FinancialChatEngine
from utils.ollama_client import (
    RECOMMENDED_MODELS, is_ollama_installed, is_ollama_running,
    start_ollama_server, list_installed_models, install_ollama_windows,
    pull_model, ask_ollama, build_financial_context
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
        self._is_busy = False
        self._ollama_ready = False
        self._active_model = None
        self._ui_queue = queue.Queue()

        self.build_ui()
        self.after(80, self._drain_ui_queue)
        self.after(150, self._check_ollama_background)
        self.after(200, self.post_welcome_message)

    def _drain_ui_queue(self):
        """Drains thread-safe UI callbacks onto the Tk main loop (required in Python 3.15 / Tcl 9)."""
        try:
            while True:
                fn = self._ui_queue.get_nowait()
                try:
                    fn()
                except Exception:
                    pass
        except queue.Empty:
            pass
        try:
            if self.winfo_exists():
                self.after(80, self._drain_ui_queue)
        except Exception:
            pass

    def build_ui(self):
        curr = ThemeManager.get_current_theme()

        # Header banner
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=25, pady=(15, 8))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        lbl_title = ctk.CTkLabel(
            title_box,
            text="💬 Modo Simple — Asistente Financiero Local",
            font=FONT_TITLE,
            text_color=curr["text_main"]
        )
        lbl_title.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(
            title_box,
            text="Consulta tus finanzas en lenguaje natural con Ollama (100% local en tu PC, sin nube ni claves pagas).",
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

        self.btn_ollama = ctk.CTkButton(
            right_actions,
            text="🦙 Configurar Ollama",
            fg_color=curr["primary"],
            hover_color=curr["primary_hover"],
            font=FONT_BODY_BOLD,
            command=self._open_ollama_dialog
        )
        self.btn_ollama.pack(side="right", padx=4)

        # Chat stream scrollable frame
        self.chat_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=curr.get("bg_card_alt", curr["bg_card"]),
            border_width=1,
            border_color=curr["border"],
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

    def _check_ollama_background(self):
        """Non-blocking background check of Ollama status & installed models."""
        saved_model = self.db.get_setting("ollama_model", "") if self.db else ""

        def _worker():
            installed_exe = is_ollama_installed()
            running = is_ollama_running(timeout=1.5)
            if installed_exe and not running:
                running = start_ollama_server()
            models = list_installed_models() if running else []

            if saved_model in models:
                chosen = saved_model
            elif "llama3.2:1b" in models:
                chosen = "llama3.2:1b"
            else:
                chosen = models[0] if models else None

            def _apply():
                self._update_ollama_badge(installed_exe, running, models, chosen)

            try:
                self._ui_queue.put(_apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _update_ollama_badge(self, installed_exe, running, models, chosen):
        curr = ThemeManager.get_current_theme()
        if running and chosen:
            self._ollama_ready = True
            self._active_model = chosen
            if self.db:
                self.db.set_setting("ollama_model", chosen)
            self.btn_ollama.configure(
                text=f"🟢 Ollama ({chosen})",
                fg_color=curr["success"],
                hover_color="#047857"
            )
        elif installed_exe:
            self._ollama_ready = False
            self._active_model = None
            self.btn_ollama.configure(
                text="🟡 Ollama: Descargar Modelo",
                fg_color=curr.get("warning", "#d97706"),
                hover_color="#b45309"
            )
        else:
            self._ollama_ready = False
            self._active_model = None
            self.btn_ollama.configure(
                text="🦙 Instalar Ollama",
                fg_color=curr["primary"],
                hover_color=curr["primary_hover"]
            )

    def post_welcome_message(self):
        welcome_text = (
            "👋 ¡Hola! Bienvenido al Modo Simple de Controlito.\n\n"
            "🦙 Asistente 100% Local con Ollama: tus movimientos y saldos nunca salen de tu computadora.\n"
            "• Si Ollama ya tiene un modelo listo, arriba verás '🟢 Ollama (...)' y responderá con Inteligencia Artificial local.\n"
            "• Si todavía no lo configuraste, hacé clic en el botón de arriba ('🦙 Instalar Ollama' o '🟡 Descargar Modelo') para hacerlo en 1 clic.\n"
            "• Mientras tanto, el motor rápido interno ya responde tus consultas sobre saldos, TC, servicios y movimientos.\n\n"
            "👉 Ejemplos:\n"
            "• '¿Cuánta plata tengo ahora?'\n"
            "• '¿Cuánto gasté en noviembre?'\n"
            "• '¿Por qué gasté más en TC que el mes pasado?'\n"
            "• '¿Qué día gasté en comprar sube?'"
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

        self.input_entry.delete(0, "end")
        self.add_chat_bubble(msg, is_user=True)
        self.chat_history.append({"role": "user", "content": msg})

        reply_exact, is_confident = self.engine.process_query_with_confidence(msg)

        if self._ollama_ready and self._active_model:
            if is_confident:
                # Instant 100% accurate SQLite calculation + optional button to ask Ollama for AI commentary
                self.chat_history.append({"role": "assistant", "content": reply_exact})
                self.add_chat_bubble(reply_exact, is_user=False, exact_context=(msg, reply_exact))
            else:
                # Open-ended / advisory query -> let local Ollama answer with verified SQLite facts
                self._process_ollama_reply(msg, verified_facts=reply_exact or None)
        else:
            self.after(80, lambda: self._process_local_reply(msg))

    def _process_local_reply(self, user_msg):
        reply = self.engine.process_query(user_msg)
        self.chat_history.append({"role": "assistant", "content": reply})
        self.add_chat_bubble(reply, is_user=False)

    def _process_ollama_reply(self, user_msg, verified_facts=None):
        model = self._active_model
        self._is_busy = True
        self.btn_send.configure(state="disabled", text="⏳...")

        _, loading_lbl = self.add_chat_bubble(
            f"🦙 Analizando localmente con Ollama ({model})...",
            is_user=False,
            return_label=True
        )
        history_snapshot = list(self.chat_history)
        context_snapshot = build_financial_context(self.db)

        def _worker():
            ok, reply = ask_ollama(
                model, history_snapshot, db=None,
                verified_facts=verified_facts, context_text=context_snapshot
            )

            def _finish():
                self._is_busy = False
                self.btn_send.configure(state="normal", text="Enviar ➤")
                if ok:
                    self.chat_history.append({"role": "assistant", "content": reply})
                    loading_lbl.configure(text=_clean_display_text(reply))
                else:
                    local_reply = verified_facts or self.engine.process_query(user_msg)
                    combined = (
                        f"⚠️ Aviso de Ollama ({reply})\n\n"
                        f"--- Respuesta rápida del Motor Interno ---\n{local_reply}"
                    )
                    loading_lbl.configure(text=_clean_display_text(combined))
                self.after(50, lambda: self.chat_scroll._parent_canvas.yview_moveto(1.0))

            self._ui_queue.put(_finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _open_ollama_dialog(self):
        """Modal dialog to install Ollama, start server, and download/choose local AI models."""
        curr = ThemeManager.get_current_theme()
        dlg = ctk.CTkToplevel(self)
        dlg.title("🦙 Configurar Ollama (IA 100% Local)")
        dlg.geometry("560x580")
        dlg.minsize(520, 520)
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(fg_color=curr["bg_main"])
        dlg.protocol("WM_DELETE_WINDOW", lambda v=dlg: [v.grab_release(), v.destroy()])

        dlg.update_idletasks()
        try:
            x = self.winfo_rootx() + (self.winfo_width() // 2) - 280
            y = self.winfo_rooty() + (self.winfo_height() // 2) - 290
            dlg.geometry(f"+{max(10, x)}+{max(10, y)}")
        except Exception:
            pass

        ctk.CTkLabel(
            dlg,
            text="🦙 Ollama — Inteligencia Artificial Local y Privada",
            font=FONT_HEADER,
            text_color=curr["text_main"]
        ).pack(anchor="w", padx=25, pady=(18, 4))

        ctk.CTkLabel(
            dlg,
            text="Ejecuta modelos de IA directamente en tu computadora. Sin suscripciones, sin API Keys y sin enviar tus datos a internet.",
            font=FONT_SMALL,
            text_color=curr["text_muted"],
            wraplength=510,
            justify="left"
        ).pack(anchor="w", padx=25, pady=(0, 12))

        # --- Card 1: Ollama Installation & Service ---
        card_srv = ctk.CTkFrame(dlg, fg_color=curr["bg_card"], corner_radius=10, border_width=1, border_color=curr["border"])
        card_srv.pack(fill="x", padx=25, pady=(0, 12))

        ctk.CTkLabel(card_srv, text="1. Estado del Motor Ollama en Windows:", font=FONT_BODY_BOLD, text_color=curr["text_main"]).pack(anchor="w", padx=16, pady=(12, 4))

        lbl_srv_status = ctk.CTkLabel(card_srv, text="Comprobando...", font=FONT_BODY, text_color=curr["text_muted"])
        lbl_srv_status.pack(anchor="w", padx=16, pady=(0, 8))

        srv_btn_row = ctk.CTkFrame(card_srv, fg_color="transparent")
        srv_btn_row.pack(fill="x", padx=16, pady=(0, 12))

        btn_install_ollama = ctk.CTkButton(
            srv_btn_row,
            text="⬇️ Instalar Ollama Automáticamente",
            font=FONT_BODY_BOLD,
            height=34,
            fg_color=curr["primary"],
            hover_color=curr["primary_hover"]
        )
        btn_install_ollama.pack(side="left", padx=(0, 8))

        btn_start_srv = ctk.CTkButton(
            srv_btn_row,
            text="▶️ Iniciar Servicio",
            font=FONT_BODY_BOLD,
            height=34,
            fg_color=curr.get("secondary", "#475569"),
            hover_color=curr["border"]
        )
        btn_start_srv.pack(side="left")

        # --- Card 2: Models Installed & Download ---
        card_mod = ctk.CTkFrame(dlg, fg_color=curr["bg_card"], corner_radius=10, border_width=1, border_color=curr["border"])
        card_mod.pack(fill="x", padx=25, pady=(0, 12))

        ctk.CTkLabel(card_mod, text="2. Modelo Local Activo (para chatear):", font=FONT_BODY_BOLD, text_color=curr["text_main"]).pack(anchor="w", padx=16, pady=(12, 4))

        installed_models = list_installed_models() if is_ollama_running() else []
        saved_model = self.db.get_setting("ollama_model", "") if self.db else ""

        cb_installed = ctk.CTkComboBox(
            card_mod,
            values=installed_models if installed_models else ["Ningún modelo instalado aún"],
            font=FONT_BODY
        )
        cb_installed.pack(fill="x", padx=16, pady=(0, 10))
        if installed_models:
            cb_installed.set(saved_model if saved_model in installed_models else installed_models[0])

        ctk.CTkLabel(card_mod, text="Descargar un modelo recomendado (solo se descarga una vez):", font=FONT_SMALL, text_color=curr["text_muted"]).pack(anchor="w", padx=16, pady=(4, 4))

        rec_labels = [desc for _, desc in RECOMMENDED_MODELS]
        rec_map = {desc: name for name, desc in RECOMMENDED_MODELS}
        cb_download = ctk.CTkComboBox(card_mod, values=rec_labels, font=FONT_SMALL)
        cb_download.pack(fill="x", padx=16, pady=(0, 8))
        cb_download.set(rec_labels[0])

        btn_pull = ctk.CTkButton(
            card_mod,
            text="📥 Descargar Modelo Seleccionado",
            font=FONT_BODY_BOLD,
            height=34,
            fg_color=curr["success"],
            hover_color="#059669"
        )
        btn_pull.pack(fill="x", padx=16, pady=(0, 12))

        # Progress bar & log
        lbl_progress = ctk.CTkLabel(dlg, text="", font=FONT_SMALL, text_color=curr["text_accent"], wraplength=500)
        lbl_progress.pack(padx=25, pady=(0, 4))

        progress_bar = ctk.CTkProgressBar(dlg, width=500)
        progress_bar.pack(padx=25, pady=(0, 12))
        progress_bar.set(0)

        def refresh_dialog_state():
            inst = is_ollama_installed()
            run = is_ollama_running(timeout=1.5)
            mods = list_installed_models() if run else []

            if inst and run:
                lbl_srv_status.configure(text="🟢 Ollama instalado y ejecutándose en 127.0.0.1:11434", text_color=curr["success"])
                btn_install_ollama.configure(state="disabled", text="✅ Ollama Instalado")
                btn_start_srv.configure(state="disabled")
            elif inst:
                lbl_srv_status.configure(text="🟡 Ollama instalado pero el servicio está detenido.", text_color=curr["warning"])
                btn_install_ollama.configure(state="disabled", text="✅ Ollama Instalado")
                btn_start_srv.configure(state="normal")
            else:
                lbl_srv_status.configure(text="🔴 Ollama no está instalado en esta PC.", text_color=curr["danger"])
                btn_install_ollama.configure(state="normal", text="⬇️ Instalar Ollama Automáticamente")
                btn_start_srv.configure(state="disabled")

            if mods:
                cb_installed.configure(values=mods)
                cur_sel = self.db.get_setting("ollama_model", "") if self.db else ""
                cb_installed.set(cur_sel if cur_sel in mods else mods[0])
            else:
                cb_installed.configure(values=["Ningún modelo instalado aún"])
                cb_installed.set("Ningún modelo instalado aún")

            chosen = cb_installed.get() if mods else None
            self._update_ollama_badge(inst, run, mods, chosen)

        def do_install_ollama():
            btn_install_ollama.configure(state="disabled")
            lbl_progress.configure(text="⏳ Instalando Ollama en Windows (esto puede tardar 1-2 minutos)...")
            progress_bar.configure(mode="indeterminate")
            progress_bar.start()

            def _worker():
                ok, msg = install_ollama_windows(
                    progress_callback=lambda t: self._ui_queue.put(lambda m=t: lbl_progress.configure(text=m))
                )

                def _done():
                    progress_bar.stop()
                    progress_bar.configure(mode="determinate")
                    progress_bar.set(1.0 if ok else 0.0)
                    lbl_progress.configure(text=("✅ " if ok else "❌ ") + msg)
                    refresh_dialog_state()

                self._ui_queue.put(_done)

            threading.Thread(target=_worker, daemon=True).start()

        def do_start_srv():
            lbl_progress.configure(text="⏳ Iniciando servidor local de Ollama...")
            def _worker():
                ok = start_ollama_server()
                def _done():
                    lbl_progress.configure(text="🟢 Servicio Ollama iniciado." if ok else "❌ No se pudo iniciar Ollama.")
                    refresh_dialog_state()
                self._ui_queue.put(_done)
            threading.Thread(target=_worker, daemon=True).start()

        def do_pull_model():
            sel_desc = cb_download.get()
            model_name = rec_map.get(sel_desc, "llama3.2:1b")
            btn_pull.configure(state="disabled")
            progress_bar.configure(mode="determinate")
            progress_bar.set(0)
            lbl_progress.configure(text=f"⏳ Descargando '{model_name}' (100% gratis)...")

            def _worker():
                def _cb(status_txt, pct):
                    self._ui_queue.put(lambda s=status_txt, p=pct: [
                        lbl_progress.configure(text=f"📥 {model_name} — {s}"),
                        progress_bar.set(max(0.0, min(1.0, p)))
                    ])

                ok, msg = pull_model(model_name, progress_callback=_cb)

                def _done():
                    btn_pull.configure(state="normal")
                    progress_bar.set(1.0 if ok else 0.0)
                    lbl_progress.configure(text=("✅ " if ok else "❌ ") + msg)
                    if ok and self.db:
                        self.db.set_setting("ollama_model", model_name)
                    refresh_dialog_state()

                self._ui_queue.put(_done)

            threading.Thread(target=_worker, daemon=True).start()

        def do_save_and_close():
            mods = list_installed_models() if is_ollama_running() else []
            sel = cb_installed.get()
            if mods and sel in mods:
                if self.db:
                    self.db.set_setting("ollama_model", sel)
                self._update_ollama_badge(True, True, mods, sel)
                self.add_chat_bubble(f"🟢 Ollama listo con el modelo local '{sel}'. ¡Ya podés consultarme lo que quieras!", is_user=False)
            dlg.destroy()

        btn_install_ollama.configure(command=do_install_ollama)
        btn_start_srv.configure(command=do_start_srv)
        btn_pull.configure(command=do_pull_model)

        ctk.CTkButton(
            dlg,
            text="✓ Guardar y Usar Modelo Activo",
            fg_color=curr["primary"],
            hover_color=curr["primary_hover"],
            font=FONT_BODY_BOLD,
            height=38,
            command=do_save_and_close
        ).pack(fill="x", padx=25, pady=(0, 16))

        refresh_dialog_state()

    def add_chat_bubble(self, text, is_user=False, return_label=False, exact_context=None):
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
        elif exact_context is not None:
            prefix = "⚡ Controlito (Datos Exactos): "
        elif self._ollama_ready and self._active_model:
            prefix = f"🦙 Ollama ({self._active_model}): "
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

        if not return_label and not is_user:
            btn_bar = ctk.CTkFrame(bubble, fg_color="transparent")
            has_btns = False

            if exact_context is not None and self._ollama_ready and self._active_model:
                has_btns = True
                orig_q, orig_facts = exact_context
                ctk.CTkButton(
                    btn_bar,
                    text="🦙 Analizar con Ollama",
                    font=FONT_SMALL,
                    height=26,
                    fg_color=curr["primary"],
                    hover_color=curr["primary_hover"],
                    command=lambda q=orig_q, f=orig_facts: self._process_ollama_reply(
                        f"Dame un análisis y recomendación breve sobre: {q}", verified_facts=f
                    )
                ).pack(side="left", padx=(0, 6))

            if any(kw in clean_text.lower() for kw in ["cuadro comparativo", "modo data", "desglose"]):
                if self.on_switch_to_data:
                    has_btns = True
                    ctk.CTkButton(
                        btn_bar,
                        text="📊 Ver panel completo en Modo Data",
                        font=FONT_SMALL,
                        height=26,
                        fg_color=curr["bg_main"],
                        hover_color=curr["border"],
                        command=self.on_switch_to_data
                    ).pack(side="left")

            if has_btns:
                btn_bar.pack(anchor="w", padx=14, pady=(0, 10))

        self.after(50, lambda: self.chat_scroll._parent_canvas.yview_moveto(1.0))
        if return_label:
            return bubble_row, lbl_text
        return bubble_row
