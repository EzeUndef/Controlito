"""Dashboard view for Controlito."""
import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime, date
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from utils.helpers import format_currency, mes_nombre, mes_numero, MESES
from ui.theme import (
    ThemeManager, COLOR_PRIMARY, COLOR_SUCCESS, COLOR_DANGER, COLOR_WARNING,
    BG_CARD, BG_MAIN, TEXT_MAIN, TEXT_MUTED, FONT_TITLE, FONT_STAT_NUM,
    FONT_HEADER, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL
)


class DashboardView(ctk.CTkFrame):
    def __init__(self, parent, db, on_navigate=None):
        super().__init__(parent, fg_color="transparent")
        self.db = db
        self.on_navigate = on_navigate

        # Default to current year and month or latest available
        available_years = self.db.get_available_years()
        now = datetime.now()
        self.selected_year = now.year if now.year in available_years else (available_years[-1] if available_years else now.year)
        self.selected_month = now.month
        self.selected_category = "Todas"
        self.left_panel_mode = "🍩 Gráfico"

        self.canvas_donut = None
        self.canvas_bars = None

        self.build_ui()
        self.load_data()

    def build_ui(self):
        curr = ThemeManager.get_current_theme()

        # Header with filters & quick action
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=20, pady=(15, 10))

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.pack(side="left")

        title_label = ctk.CTkLabel(
            title_box,
            text="📊 Panel de Control Financiero",
            font=FONT_TITLE,
            text_color=curr["text_main"]
        )
        title_label.pack(anchor="w")

        tx_count = self.db.get_transaction_count()
        cat_count = len(self.db.get_available_categories())
        self.lbl_subtitle = ctk.CTkLabel(
            title_box,
            text=f"✨ {tx_count:,} movimientos • {cat_count} categorías conectadas",
            font=FONT_SMALL,
            text_color=curr["primary"]
        )
        self.lbl_subtitle.pack(anchor="w")

        filter_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        filter_frame.pack(side="right")

        # Quick add transaction directly from Dashboard
        btn_quick_add = ctk.CTkButton(
            filter_frame,
            text="+ Cargar Movimiento",
            font=FONT_BODY_BOLD,
            height=30,
            fg_color=curr["success"],
            hover_color="#059669",
            command=lambda: self.open_quick_add_dialog()
        )
        btn_quick_add.pack(side="right", padx=(8, 0))

        # Year dropdown
        years = sorted(set([str(y) for y in self.db.get_available_years()] + [str(datetime.now().year)]))
        self.year_cb = ctk.CTkComboBox(
            filter_frame,
            values=years,
            width=85,
            command=self.on_filter_change
        )
        self.year_cb.set(str(self.selected_year))
        self.year_cb.pack(side="right", padx=4)

        # Month dropdown
        months = [mes_nombre(i) for i in range(1, 13)]
        self.month_cb = ctk.CTkComboBox(
            filter_frame,
            values=months,
            width=118,
            command=self.on_filter_change
        )
        self.month_cb.set(mes_nombre(self.selected_month))
        self.month_cb.pack(side="right", padx=4)

        # Category filter dropdown (connected to all registered + transaction categories)
        cats = ["Todas"] + self.db.get_available_categories()
        self.cat_cb = ctk.CTkComboBox(
            filter_frame,
            values=cats,
            width=165,
            command=self.on_filter_change
        )
        self.cat_cb.set("Todas")
        self.cat_cb.pack(side="right", padx=4)

        ctk.CTkLabel(filter_frame, text="Categoría:", font=FONT_SMALL, text_color=curr["text_muted"]).pack(side="right", padx=(4, 2))

        # KPI Cards Frame
        kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        kpi_frame.pack(fill="x", padx=20, pady=10)
        kpi_frame.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="kpi")

        self.card_ingreso = self._create_kpi_card(kpi_frame, 0, "💰 Ingresos del Mes", "$ 0", curr["success"])
        self.card_gasto = self._create_kpi_card(kpi_frame, 1, "💸 Gastos del Mes", "$ 0", curr["danger"])
        self.card_balance = self._create_kpi_card(kpi_frame, 2, "⚖️ Balance Neto", "$ 0", curr["primary"])
        self.card_ahorro = self._create_kpi_card(kpi_frame, 3, "💵 Ahorro Total USD", "USD 0", curr["warning"])

        # Split frame for Charts
        charts_frame = ctk.CTkFrame(self, fg_color="transparent")
        charts_frame.pack(fill="both", expand=True, padx=20, pady=10)
        charts_frame.grid_columnconfigure((0, 1), weight=1, uniform="chart")
        charts_frame.grid_rowconfigure(0, weight=1)

        # Left Chart / Categories Card
        self.chart_card_left = ctk.CTkFrame(charts_frame, fg_color=curr["bg_card"], corner_radius=12)
        self.chart_card_left.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=5)

        left_header = ctk.CTkFrame(self.chart_card_left, fg_color="transparent")
        left_header.pack(fill="x", padx=15, pady=(10, 5))

        self.lbl_left_title = ctk.CTkLabel(left_header, text="Distribución por Categoría", font=FONT_HEADER, text_color=curr["text_main"])
        self.lbl_left_title.pack(side="left")

        self.left_mode_seg = ctk.CTkSegmentedButton(
            left_header,
            values=["🍩 Gráfico", "🏷️ Categorías"],
            font=FONT_SMALL,
            height=26,
            command=self._on_left_mode_change
        )
        self.left_mode_seg.set("🍩 Gráfico")
        self.left_mode_seg.pack(side="right")

        self.donut_container = ctk.CTkFrame(self.chart_card_left, fg_color="transparent")
        self.donut_container.pack(fill="both", expand=True, padx=10, pady=5)

        # Bar Chart Card
        self.chart_card_right = ctk.CTkFrame(charts_frame, fg_color=curr["bg_card"], corner_radius=12)
        self.chart_card_right.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=5)

        self.lbl_bars_title = ctk.CTkLabel(self.chart_card_right, text="Evolución Mensual (Ingresos vs Gastos)", font=FONT_HEADER, text_color=curr["text_main"])
        self.lbl_bars_title.pack(anchor="w", padx=15, pady=(10, 5))

        self.bars_container = ctk.CTkFrame(self.chart_card_right, fg_color="transparent")
        self.bars_container.pack(fill="both", expand=True, padx=10, pady=5)

        # Quick Insights Bar at bottom
        self.insights_frame = ctk.CTkFrame(self, fg_color=curr["bg_card"], corner_radius=10, height=45)
        self.insights_frame.pack(fill="x", padx=20, pady=(5, 15))

        self.lbl_insight = ctk.CTkLabel(
            self.insights_frame,
            text="💡 Tip Financiero: Monitorea tus gastos fijos de servicios para no superar el 30% de tus ingresos.",
            font=FONT_BODY,
            text_color=curr["text_main"]
        )
        self.lbl_insight.pack(side="left", padx=15, pady=8)

    def _create_kpi_card(self, parent, col, title, initial_value, text_color):
        curr = ThemeManager.get_current_theme()
        card = ctk.CTkFrame(parent, fg_color=curr["bg_card"], corner_radius=12)
        card.grid(row=0, column=col, sticky="nsew", padx=6, pady=5)

        lbl_title = ctk.CTkLabel(card, text=title, font=FONT_BODY, text_color=curr["text_muted"])
        lbl_title.pack(anchor="w", padx=15, pady=(12, 4))

        lbl_val = ctk.CTkLabel(card, text=initial_value, font=FONT_STAT_NUM, text_color=text_color)
        lbl_val.pack(anchor="w", padx=15, pady=(0, 12))
        return lbl_val

    def _on_left_mode_change(self, val):
        self.left_panel_mode = val
        self._render_left_panel(self.selected_year, self.selected_month)

    def refresh_category_dropdown(self):
        cats = ["Todas"] + self.db.get_available_categories()
        self.cat_cb.configure(values=cats)
        if self.selected_category not in cats:
            self.selected_category = "Todas"
            self.cat_cb.set("Todas")

    def on_filter_change(self, _=None):
        try:
            self.selected_year = int(self.year_cb.get())
            self.selected_month = mes_numero(self.month_cb.get()) or 1
            self.selected_category = self.cat_cb.get() or "Todas"
            self.load_data()
        except ValueError:
            pass

    def load_data(self):
        curr = ThemeManager.get_current_theme()
        self.refresh_category_dropdown()

        tx_count = self.db.get_transaction_count()
        cat_count = len(self.db.get_available_categories())
        self.lbl_subtitle.configure(text=f"✨ {tx_count:,} movimientos • {cat_count} categorías conectadas")

        active_cat = None if self.selected_category == "Todas" else self.selected_category

        # 1. Update KPIs (respecting category filter if chosen)
        summary = self.db.get_monthly_summary(self.selected_year, self.selected_month, categoria=active_cat)
        ingreso = summary["ingreso"]
        gasto = summary["gasto"]
        balance = summary["balance"]

        self.card_ingreso.configure(text=format_currency(ingreso))
        self.card_gasto.configure(text=format_currency(gasto))

        bal_text = format_currency(balance)
        bal_color = curr["success"] if balance >= 0 else curr["danger"]
        self.card_balance.configure(text=bal_text, text_color=bal_color)

        # Savings USD total
        savings = self.db.get_savings()
        usd_total = 0.0
        for s in savings:
            if s["moneda"] == "USD" and "gasto" not in s["concepto"].lower():
                usd_total = s["monto"]
                break
        if usd_total == 0:
            usd_total = sum(s["monto"] for s in savings if s["moneda"] == "USD")
        self.card_ahorro.configure(text=f"USD {usd_total:,.2f}")

        # Update Insights & Bar title
        if active_cat:
            self.lbl_bars_title.configure(text=f"Evolución Mensual — {active_cat}")
            total_mes = self.db.get_monthly_summary(self.selected_year, self.selected_month)
            if gasto > 0 and total_mes["gasto"] > 0:
                share = (gasto / total_mes["gasto"]) * 100
                self.lbl_insight.configure(
                    text=f"🏷️ Categoría '{active_cat}' ({mes_nombre(self.selected_month)} {self.selected_year}): Gastaste {format_currency(gasto)} ({share:.1f}% del gasto mensual)."
                )
            elif ingreso > 0:
                self.lbl_insight.configure(
                    text=f"🏷️ Categoría '{active_cat}' ({mes_nombre(self.selected_month)} {self.selected_year}): Ingresos de {format_currency(ingreso)}."
                )
            else:
                self.lbl_insight.configure(
                    text=f"🏷️ '{active_cat}' aún no tiene movimientos en {mes_nombre(self.selected_month)} {self.selected_year}. Usa '+ Cargar Movimiento' para agregar uno."
                )
        else:
            self.lbl_bars_title.configure(text="Evolución Mensual (Ingresos vs Gastos)")
            if gasto > ingreso and ingreso > 0:
                self.lbl_insight.configure(
                    text=f"⚠️ Alerta: Los gastos de {mes_nombre(self.selected_month)} superan los ingresos en {format_currency(gasto - ingreso)}."
                )
            elif ingreso > 0:
                tasa_ahorro = ((ingreso - gasto) / ingreso) * 100
                self.lbl_insight.configure(
                    text=f"✅ Excelente: Este mes mantuviste una tasa de superávit del {tasa_ahorro:.1f}% ({format_currency(balance)} sobrantes)."
                )
            else:
                self.lbl_insight.configure(
                    text=f"ℹ️ Mes {mes_nombre(self.selected_month)} {self.selected_year}: Registra ingresos o gastos para ver métricas."
                )

        # 2. Render Left Panel (Donut or Full Category Breakdown)
        self._render_left_panel(self.selected_year, self.selected_month)

        # 3. Render Bar Chart
        self._render_bars(self.selected_year, categoria=active_cat)

    def _clear_donut_canvas(self):
        if hasattr(self, "canvas_donut") and self.canvas_donut is not None:
            try:
                self.canvas_donut.get_tk_widget().destroy()
                self.canvas_donut.figure.clf()
            except Exception:
                pass
            self.canvas_donut = None

        for widget in self.donut_container.winfo_children():
            widget.destroy()

    def _render_left_panel(self, year, month):
        if self.left_panel_mode == "🏷️ Categorías":
            self._render_all_categories_list(year, month)
        else:
            self._render_donut(year, month)

    def _render_all_categories_list(self, year, month):
        curr = ThemeManager.get_current_theme()
        self._clear_donut_canvas()
        self.lbl_left_title.configure(text=f"Categorías ({mes_nombre(month)} {year})")

        scroll = ctk.CTkScrollableFrame(self.donut_container, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        all_cats = self.db.get_all_categories_period_summary(year, month)
        if not all_cats:
            ctk.CTkLabel(
                scroll,
                text="No hay categorías registradas todavía.",
                font=FONT_BODY,
                text_color=curr["text_muted"]
            ).pack(pady=30)
            return

        for cat_info in all_cats:
            cat_name = cat_info["categoria"]
            cat_color = cat_info.get("color") or curr["primary"]
            gasto = cat_info.get("gasto", 0.0)
            ingreso = cat_info.get("ingreso", 0.0)
            is_selected = (self.selected_category == cat_name)

            row = ctk.CTkFrame(
                scroll,
                fg_color=curr["bg_input"] if not is_selected else curr["bg_card_alt"],
                corner_radius=8,
                border_width=1,
                border_color=curr["primary"] if is_selected else curr["border"]
            )
            row.pack(fill="x", pady=3, padx=2)

            # Color dot indicator
            dot = ctk.CTkFrame(row, width=10, height=10, corner_radius=5, fg_color=cat_color)
            dot.pack(side="left", padx=(10, 8), pady=8)

            # Category name & group
            lbl_name = ctk.CTkButton(
                row,
                text=f"{cat_name}",
                font=FONT_BODY_BOLD,
                anchor="w",
                fg_color="transparent",
                hover_color=curr["bg_card"],
                text_color=curr["text_main"],
                height=26,
                command=lambda n=cat_name: self._select_category_from_list(n)
            )
            lbl_name.pack(side="left", fill="x", expand=True)

            # Amount badge
            if gasto > 0:
                amt_text = f"- {format_currency(gasto)}"
                amt_color = curr["danger"]
            elif ingreso > 0:
                amt_text = f"+ {format_currency(ingreso)}"
                amt_color = curr["success"]
            else:
                amt_text = "$ 0"
                amt_color = curr["text_muted"]

            lbl_amt = ctk.CTkLabel(row, text=amt_text, font=FONT_SMALL, text_color=amt_color)
            lbl_amt.pack(side="left", padx=(4, 8))

            # Quick "+ Cargar" button for any category (including newly created ones like Educacion!)
            btn_add = ctk.CTkButton(
                row,
                text="+ Cargar",
                font=FONT_SMALL,
                width=64,
                height=24,
                fg_color=curr["primary"],
                hover_color=curr["primary_hover"],
                command=lambda n=cat_name: self.open_quick_add_dialog(default_category=n)
            )
            btn_add.pack(side="right", padx=(0, 8), pady=5)

    def _select_category_from_list(self, category_name):
        if self.selected_category == category_name:
            self.selected_category = "Todas"
        else:
            self.selected_category = category_name
        self.cat_cb.set(self.selected_category)
        self.load_data()

    def _render_donut(self, year, month):
        t = ThemeManager.get_current_theme()
        self._clear_donut_canvas()
        self.lbl_left_title.configure(text="Distribución de Gastos por Categoría")

        cat_summary = self.db.get_category_summary(year, month)
        gastos = [c for c in cat_summary if c["gasto"] > 0]

        fig = Figure(figsize=(4.2, 3.2), dpi=90, facecolor=t["chart_bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor(t["chart_bg"])

        if not gastos:
            ax.text(0.5, 0.5, "Sin gastos registrados\nen este mes", color=t["text_muted"],
                    ha="center", va="center", fontsize=11)
            ax.axis("off")
        elif self.selected_category != "Todas":
            cat_match = next((c for c in gastos if c["categoria"] == self.selected_category), None)
            total_gasto = sum(c["gasto"] for c in gastos)
            if not cat_match or total_gasto <= 0:
                ax.text(
                    0.5, 0.5,
                    f"Sin gastos en '{self.selected_category}'\npara {mes_nombre(month)} {year}",
                    color=t["text_muted"], ha="center", va="center", fontsize=10
                )
                ax.axis("off")
            else:
                val_cat = cat_match["gasto"]
                val_rest = max(0.0, total_gasto - val_cat)
                labels = [self.selected_category, "Resto de Gastos"]
                values = [val_cat, val_rest] if val_rest > 0 else [val_cat]
                if val_rest == 0:
                    labels = [self.selected_category]
                colors = [t["primary"], t["border"]]
                wedges, texts, autotexts = ax.pie(
                    values,
                    labels=labels,
                    autopct="%1.0f%%",
                    startangle=140,
                    colors=colors[:len(values)],
                    textprops={"color": t["text_main"], "fontsize": 8},
                    wedgeprops={"width": 0.5, "edgecolor": t["bg_sidebar"]}
                )
                for autotext in autotexts:
                    autotext.set_color("#ffffff")
                    autotext.set_fontsize(8)
        else:
            top_cats = gastos[:5]
            otros_monto = sum(c["gasto"] for c in gastos[5:])
            labels = [c["categoria"] for c in top_cats]
            values = [c["gasto"] for c in top_cats]
            if otros_monto > 0:
                labels.append("Otros")
                values.append(otros_monto)

            colors = t["chart_palette"]
            wedges, texts, autotexts = ax.pie(
                values,
                labels=labels,
                autopct="%1.0f%%",
                startangle=140,
                colors=colors[:len(values)],
                textprops={"color": t["text_main"], "fontsize": 8},
                wedgeprops={"width": 0.5, "edgecolor": t["bg_sidebar"]}
            )
            for autotext in autotexts:
                autotext.set_color("#ffffff")
                autotext.set_fontsize(8)

        fig.tight_layout()
        self.canvas_donut = FigureCanvasTkAgg(fig, master=self.donut_container)
        self.canvas_donut.draw()
        self.canvas_donut.get_tk_widget().pack(fill="both", expand=True)

    def _render_bars(self, year, categoria=None):
        t = ThemeManager.get_current_theme()

        # Close previous figure to prevent memory leak
        if hasattr(self, "canvas_bars") and self.canvas_bars is not None:
            try:
                self.canvas_bars.get_tk_widget().destroy()
                self.canvas_bars.figure.clf()
            except Exception:
                pass
            self.canvas_bars = None

        for widget in self.bars_container.winfo_children():
            widget.destroy()

        yearly = self.db.get_yearly_summary(year, categoria=categoria)

        fig = Figure(figsize=(4.8, 3.2), dpi=90, facecolor=t["chart_bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor(t["chart_bg"])

        if not yearly:
            msg = f"Sin datos de '{categoria}' en {year}" if categoria else f"Sin datos para el año {year}"
            ax.text(0.5, 0.5, msg, color=t["text_muted"], ha="center", va="center", fontsize=11)
            ax.axis("off")
        else:
            meses_indices = [y["mes"] for y in yearly]
            meses_nombres = [mes_nombre(m)[:3] for m in meses_indices]
            ingresos = [y["ingreso"] for y in yearly]
            gastos = [y["gasto"] for y in yearly]

            import numpy as np
            x = np.arange(len(meses_indices))
            width = 0.35

            ax.bar(x - width/2, [i / 1000 for i in ingresos], width, label="Ingreso (k$)", color=t["success"])
            ax.bar(x + width/2, [g / 1000 for g in gastos], width, label="Gasto (k$)", color=t["danger"])

            ax.set_xticks(x)
            ax.set_xticklabels(meses_nombres, color=t["text_muted"], fontsize=8)
            ax.tick_params(colors=t["text_muted"], labelsize=8)
            ax.legend(facecolor=t["chart_bg"], edgecolor=t["border"], labelcolor=t["text_main"], fontsize=8)
            ax.spines['bottom'].set_color(t["border"])
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)
            ax.spines['left'].set_color(t["border"])
            ax.grid(axis='y', linestyle='--', alpha=0.3, color=t["text_muted"])

        fig.tight_layout()
        self.canvas_bars = FigureCanvasTkAgg(fig, master=self.bars_container)
        self.canvas_bars.draw()
        self.canvas_bars.get_tk_widget().pack(fill="both", expand=True)

    def open_quick_add_dialog(self, default_category=None):
        """Allows loading a movement (including newly created categories) directly from the Dashboard."""
        curr = ThemeManager.get_current_theme()
        dialog = ctk.CTkToplevel(self)
        dialog.title("Cargar Movimiento desde Dashboard")
        dialog.geometry("440x470")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color=curr["bg_main"])
        dialog.protocol("WM_DELETE_WINDOW", lambda v=dialog: [v.grab_release(), v.destroy()])

        dialog.update_idletasks()
        try:
            x = self.winfo_rootx() + (self.winfo_width() // 2) - 220
            y = self.winfo_rooty() + (self.winfo_height() // 2) - 235
            dialog.geometry(f"+{max(10, x)}+{max(10, y)}")
        except Exception:
            pass

        ctk.CTkLabel(dialog, text="+ Cargar Movimiento", font=FONT_HEADER, text_color=curr["text_main"]).pack(pady=(15, 10))

        form = ctk.CTkFrame(dialog, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=25, pady=5)

        # Default date matches viewed month/year (or today if current month)
        today = date.today()
        if self.selected_year == today.year and self.selected_month == today.month:
            init_date = today.isoformat()
        else:
            init_date = f"{self.selected_year:04d}-{self.selected_month:02d}-01"

        ctk.CTkLabel(form, text="Fecha (AAAA-MM-DD):", font=FONT_SMALL, text_color=curr["text_muted"]).pack(anchor="w")
        ent_fecha = ctk.CTkEntry(form, font=FONT_BODY)
        ent_fecha.pack(fill="x", pady=(2, 10))
        ent_fecha.insert(0, init_date)

        ctk.CTkLabel(form, text="Categoría:", font=FONT_SMALL, text_color=curr["text_muted"]).pack(anchor="w")
        cats = self.db.get_available_categories() or ["Gastos Varios"]
        cb_cat = ctk.CTkComboBox(form, values=cats, font=FONT_BODY)
        cb_cat.pack(fill="x", pady=(2, 10))
        chosen = default_category or (self.selected_category if self.selected_category != "Todas" else None)
        if chosen and chosen in cats:
            cb_cat.set(chosen)
        else:
            cb_cat.set(cats[0])

        ctk.CTkLabel(form, text="Descripción:", font=FONT_SMALL, text_color=curr["text_muted"]).pack(anchor="w")
        ent_desc = ctk.CTkEntry(form, font=FONT_BODY, placeholder_text="Ej: Curso, libro, compra, sueldo...")
        ent_desc.pack(fill="x", pady=(2, 10))

        amounts_frame = ctk.CTkFrame(form, fg_color="transparent")
        amounts_frame.pack(fill="x", pady=(5, 15))
        amounts_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(amounts_frame, text="Ingreso ($):", font=FONT_SMALL, text_color=curr["success"]).grid(row=0, column=0, padx=(0, 6), sticky="w")
        ent_ingreso = ctk.CTkEntry(amounts_frame, font=FONT_BODY)
        ent_ingreso.grid(row=1, column=0, padx=(0, 6), pady=(2, 0), sticky="ew")
        ent_ingreso.insert(0, "0")

        ctk.CTkLabel(amounts_frame, text="Gasto ($):", font=FONT_SMALL, text_color=curr["danger"]).grid(row=0, column=1, padx=(6, 0), sticky="w")
        ent_gasto = ctk.CTkEntry(amounts_frame, font=FONT_BODY)
        ent_gasto.grid(row=1, column=1, padx=(6, 0), pady=(2, 0), sticky="ew")
        ent_gasto.insert(0, "0")

        def save():
            fecha_str = ent_fecha.get().strip()
            cat_str = cb_cat.get().strip() or "Sin categoría"
            desc_str = ent_desc.get().strip()

            try:
                dt = datetime.strptime(fecha_str, "%Y-%m-%d").date()
            except ValueError:
                messagebox.showerror("Error", "Formato de fecha inválido. Utiliza AAAA-MM-DD.")
                return

            try:
                ingreso = float(ent_ingreso.get().strip().replace("$", "").replace(",", "") or 0)
                gasto = float(ent_gasto.get().strip().replace("$", "").replace(",", "") or 0)
                if ingreso < 0 or gasto < 0:
                    raise ValueError
                if ingreso == 0 and gasto == 0:
                    messagebox.showwarning("Atención", "Ingresa un monto válido en Ingreso o Gasto.")
                    return
            except ValueError:
                messagebox.showerror("Error", "Los montos deben ser números válidos mayores o iguales a cero.")
                return

            self.db.add_transaction(dt, cat_str, desc_str, ingreso, gasto)
            dialog.destroy()

            # Ensure new year/category appears and switch view to the transaction's month/year
            years = sorted(set([str(y) for y in self.db.get_available_years()] + [str(dt.year)]))
            self.year_cb.configure(values=years)
            self.selected_year = dt.year
            self.selected_month = dt.month
            self.year_cb.set(str(dt.year))
            self.month_cb.set(mes_nombre(dt.month))
            self.load_data()

        ctk.CTkButton(
            dialog,
            text="Guardar y Actualizar Dashboard",
            fg_color=curr["success"],
            hover_color="#059669",
            font=FONT_BODY_BOLD,
            height=36,
            command=save
        ).pack(pady=10)
