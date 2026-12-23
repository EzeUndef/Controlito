#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod db;
mod theme;

use db::{
    fetch_categories, fetch_savings, fetch_services, fetch_summary, fetch_transactions,
    fetch_years, fmt_ars, get_setting, insert_transaction, open_db, set_setting, CategoryRow,
    SavingRow, ServiceRow, SummarySnapshot, TransactionRow,
};
use eframe::egui::{self, Align, Color32, Layout, RichText, Rounding, Stroke, Vec2};
use rusqlite::Connection;
use std::path::PathBuf;
use std::sync::mpsc::{self, Receiver};
use std::time::{Duration, Instant};
use theme::{
    get_theme, theme_from_setting_name, theme_to_setting_name, AppThemeId, ThemePalette, THEMES,
};

#[derive(Clone, Copy, PartialEq, Eq)]
enum NavTab {
    Dashboard,
    Movimientos,
    Servicios,
    Categorias,
    AsistenteOllama,
    Apariencia,
}

enum OllamaEvent {
    StatusChecked(bool, Vec<String>),
    ChatReply(Result<String, String>),
}

struct ControlitoRustApp {
    conn: Connection,
    db_path: PathBuf,
    startup_ms: f64,
    active_tab: NavTab,
    theme_id: AppThemeId,

    years: Vec<i32>,
    selected_year: Option<i32>,
    selected_month: Option<i32>,
    search_query: String,

    summary: SummarySnapshot,
    transactions: Vec<TransactionRow>,
    categories: Vec<CategoryRow>,
    services: Vec<ServiceRow>,
    savings: Vec<SavingRow>,

    // Quick add transaction fields
    new_fecha: String,
    new_cat: String,
    new_desc: String,
    new_ingreso: String,
    new_gasto: String,
    status_toast: String,

    // Ollama local state
    ollama_online: Option<bool>,
    ollama_models: Vec<String>,
    ollama_selected_model: String,
    ollama_prompt: String,
    ollama_messages: Vec<(bool, String)>,
    ollama_busy: bool,
    ollama_rx: Receiver<OllamaEvent>,
    ollama_tx: mpsc::Sender<OllamaEvent>,
}

impl ControlitoRustApp {
    fn new(cc: &eframe::CreationContext<'_>, start: Instant) -> Self {
        let (conn, db_path) = open_db().expect("No se pudo abrir la base de datos de Controlito");
        let years = fetch_years(&conn).unwrap_or_default();
        let selected_year = years.first().copied();
        let summary = fetch_summary(&conn, selected_year, None).unwrap_or_default();
        let transactions = fetch_transactions(&conn, selected_year, None, "", 250).unwrap_or_default();
        let categories = fetch_categories(&conn).unwrap_or_default();
        let services = fetch_services(&conn, selected_year).unwrap_or_default();
        let savings = fetch_savings(&conn).unwrap_or_default();
        let first_cat = categories
            .first()
            .map(|c| c.nombre.clone())
            .unwrap_or_else(|| "Varios".to_string());

        let saved_theme = get_setting(&conn, "theme")
            .map(|t| theme_from_setting_name(&t))
            .unwrap_or(AppThemeId::AlabasterFintech);
        let saved_model = get_setting(&conn, "ollama_model")
            .filter(|s| !s.trim().is_empty())
            .unwrap_or_else(|| "llama3.2:1b".to_string());

        let (tx, rx) = mpsc::channel();
        let tx_clone = tx.clone();
        let ctx_init = cc.egui_ctx.clone();
        std::thread::spawn(move || {
            let (online, models) = check_or_start_ollama_sync();
            let _ = tx_clone.send(OllamaEvent::StatusChecked(online, models));
            ctx_init.request_repaint();
        });

        let app = Self {
            conn,
            db_path,
            startup_ms: start.elapsed().as_secs_f64() * 1000.0,
            active_tab: NavTab::Dashboard,
            theme_id: saved_theme,
            years,
            selected_year,
            selected_month: None,
            search_query: String::new(),
            summary,
            transactions,
            categories,
            services,
            savings,
            new_fecha: "2026-12-01".to_string(),
            new_cat: first_cat,
            new_desc: String::new(),
            new_ingreso: "0".to_string(),
            new_gasto: "0".to_string(),
            status_toast: String::new(),
            ollama_online: None,
            ollama_models: Vec::new(),
            ollama_selected_model: saved_model,
            ollama_prompt: String::new(),
            ollama_messages: vec![(
                false,
                "¡Hola! Soy el prototipo nativo en Rust leyendo tu misma SQLite y conectado localmente a Ollama.".to_string(),
            )],
            ollama_busy: false,
            ollama_rx: rx,
            ollama_tx: tx,
        };
        app.apply_egui_visuals(&cc.egui_ctx);
        app
    }

    fn reload_data(&mut self) {
        self.years = fetch_years(&self.conn).unwrap_or_default();
        self.summary = fetch_summary(&self.conn, self.selected_year, self.selected_month).unwrap_or_default();
        self.transactions = fetch_transactions(
            &self.conn,
            self.selected_year,
            self.selected_month,
            &self.search_query,
            250,
        )
        .unwrap_or_default();
        self.categories = fetch_categories(&self.conn).unwrap_or_default();
        self.services = fetch_services(&self.conn, self.selected_year).unwrap_or_default();
        self.savings = fetch_savings(&self.conn).unwrap_or_default();
    }

    fn apply_egui_visuals(&self, ctx: &egui::Context) {
        let pal = get_theme(self.theme_id);
        let mut visuals = if pal.is_dark {
            egui::Visuals::dark()
        } else {
            egui::Visuals::light()
        };
        visuals.panel_fill = pal.bg_main;
        visuals.window_fill = pal.bg_card;
        visuals.extreme_bg_color = pal.bg_card_alt;
        visuals.widgets.noninteractive.bg_fill = pal.bg_card;
        visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, pal.text_main);
        visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, pal.border);
        visuals.widgets.inactive.bg_fill = pal.bg_card_alt;
        visuals.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, pal.text_main);
        visuals.widgets.hovered.bg_fill = pal.border;
        visuals.selection.bg_fill = pal.primary;
        ctx.set_visuals(visuals);
    }

    fn poll_ollama(&mut self) {
        while let Ok(ev) = self.ollama_rx.try_recv() {
            match ev {
                OllamaEvent::StatusChecked(online, models) => {
                    self.ollama_online = Some(online);
                    if !models.is_empty() {
                        if !models.contains(&self.ollama_selected_model) {
                            if models.iter().any(|m| m == "llama3.2:1b") {
                                self.ollama_selected_model = "llama3.2:1b".to_string();
                            } else {
                                self.ollama_selected_model = models[0].clone();
                            }
                        }
                        self.ollama_models = models;
                    }
                }
                OllamaEvent::ChatReply(res) => {
                    self.ollama_busy = false;
                    match res {
                        Ok(txt) => self.ollama_messages.push((false, txt)),
                        Err(err) => self.ollama_messages.push((false, format!("Error Ollama: {}", err))),
                    }
                }
            }
        }
    }

    fn send_ollama_question(&mut self, ctx: &egui::Context) {
        let q = self.ollama_prompt.trim().to_string();
        if q.is_empty() || self.ollama_busy {
            return;
        }
        self.ollama_messages.push((true, q.clone()));
        self.ollama_prompt.clear();
        self.ollama_busy = true;

        let model = self.ollama_selected_model.clone();
        let ctx_summary = format!(
            "Datos reales del usuario (SQLite): Ingresos={}, Gastos={}, Balance={}, Ahorros USD={:.2}, Ahorros ARS={}.",
            fmt_ars(self.summary.total_ingresos),
            fmt_ars(self.summary.total_gastos),
            fmt_ars(self.summary.balance),
            self.summary.total_usd_ahorro,
            fmt_ars(self.summary.total_ars_ahorro),
        );
        let tx = self.ollama_tx.clone();
        let ctx_ui = ctx.clone();
        std::thread::spawn(move || {
            let res = ask_ollama_sync(&model, &ctx_summary, &q);
            let _ = tx.send(OllamaEvent::ChatReply(res));
            ctx_ui.request_repaint();
        });
    }
}

impl eframe::App for ControlitoRustApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll_ollama();
        if self.ollama_busy || self.ollama_online.is_none() {
            ctx.request_repaint_after(Duration::from_millis(120));
        }
        let pal = get_theme(self.theme_id).clone();

        // Sidebar panel
        egui::SidePanel::left("rust_sidebar")
            .exact_width(225.0)
            .frame(
                egui::Frame::none()
                    .fill(pal.bg_sidebar)
                    .inner_margin(egui::Margin::same(16.0)),
            )
            .show(ctx, |ui| {
                ui.label(
                    RichText::new("Controlito Rust")
                        .size(20.0)
                        .strong()
                        .color(pal.sidebar_text),
                );
                ui.label(
                    RichText::new(format!("Arranque: {:.1} ms • Nativo", self.startup_ms))
                        .size(11.5)
                        .color(pal.sidebar_muted),
                );
                ui.add_space(18.0);

                let nav_items = [
                    (NavTab::Dashboard, "Dashboard"),
                    (NavTab::Movimientos, "Movimientos"),
                    (NavTab::Servicios, "Servicios"),
                    (NavTab::Categorias, "Categorías y Ahorros"),
                    (NavTab::AsistenteOllama, "Asistente Ollama"),
                    (NavTab::Apariencia, "Temas / Apariencia"),
                ];

                for (tab, label) in nav_items {
                    let selected = self.active_tab == tab;
                    let fill = if selected { pal.primary } else { Color32::TRANSPARENT };
                    let text_col = if selected { Color32::WHITE } else { pal.sidebar_text };
                    let btn = egui::Button::new(RichText::new(label).size(14.0).color(text_col))
                        .fill(fill)
                        .min_size(Vec2::new(193.0, 36.0))
                        .rounding(Rounding::same(8.0));
                    if ui.add(btn).clicked() {
                        self.active_tab = tab;
                    }
                    ui.add_space(4.0);
                }

                ui.with_layout(Layout::bottom_up(Align::LEFT), |ui| {
                    ui.label(
                        RichText::new(format!("Tema: {}", pal.name))
                            .size(11.0)
                            .color(pal.sidebar_muted),
                    );
                    let ollama_txt = match self.ollama_online {
                        Some(true) => format!("Ollama ON ({})", self.ollama_selected_model),
                        Some(false) => "Ollama desconectado".to_string(),
                        None => "Ollama comprobando...".to_string(),
                    };
                    ui.label(RichText::new(ollama_txt).size(11.0).color(pal.sidebar_muted));
                });
            });

        // Main canvas
        egui::CentralPanel::default()
            .frame(
                egui::Frame::none()
                    .fill(pal.bg_main)
                    .inner_margin(egui::Margin::same(22.0)),
            )
            .show(ctx, |ui| {
                match self.active_tab {
                    NavTab::Dashboard => self.render_dashboard(ui, &pal),
                    NavTab::Movimientos => self.render_movimientos(ui, &pal),
                    NavTab::Servicios => self.render_services(ui, &pal),
                    NavTab::Categorias => self.render_categories_savings(ui, &pal),
                    NavTab::AsistenteOllama => self.render_ollama(ui, ctx, &pal),
                    NavTab::Apariencia => self.render_themes(ui, ctx, &pal),
                }
            });
    }
}

impl ControlitoRustApp {
    fn render_period_bar(&mut self, ui: &mut egui::Ui, pal: &ThemePalette) {
        let mut changed = false;
        ui.horizontal(|ui| {
            ui.label(RichText::new("Año:").color(pal.text_muted));
            let y_label = self
                .selected_year
                .map(|y| y.to_string())
                .unwrap_or_else(|| "Todos".to_string());
            egui::ComboBox::from_id_salt("year_combo")
                .selected_text(y_label)
                .show_ui(ui, |ui| {
                    if ui.selectable_value(&mut self.selected_year, None, "Todos").clicked() {
                        changed = true;
                    }
                    for &y in &self.years {
                        if ui
                            .selectable_value(&mut self.selected_year, Some(y), y.to_string())
                            .clicked()
                        {
                            changed = true;
                        }
                    }
                });

            ui.add_space(10.0);
            ui.label(RichText::new("Mes:").color(pal.text_muted));
            let m_label = self
                .selected_month
                .map(|m| month_name(m).to_string())
                .unwrap_or_else(|| "Todos".to_string());
            egui::ComboBox::from_id_salt("month_combo")
                .selected_text(m_label)
                .show_ui(ui, |ui| {
                    if ui.selectable_value(&mut self.selected_month, None, "Todos").clicked() {
                        changed = true;
                    }
                    for m in 1..=12 {
                        if ui
                            .selectable_value(&mut self.selected_month, Some(m), month_name(m))
                            .clicked()
                        {
                            changed = true;
                        }
                    }
                });

            if ui.button("Actualizar").clicked() {
                changed = true;
            }
        });
        if changed {
            self.reload_data();
        }
    }

    fn render_dashboard(&mut self, ui: &mut egui::Ui, pal: &ThemePalette) {
        ui.heading(RichText::new("Dashboard Financiero").size(24.0).strong().color(pal.text_main));
        ui.label(
            RichText::new(format!("Base SQLite: {}", self.db_path.display()))
                .size(12.0)
                .color(pal.text_muted),
        );
        ui.add_space(10.0);
        self.render_period_bar(ui, pal);
        ui.add_space(14.0);

        ui.columns(4, |cols| {
            kpi_card(&mut cols[0], pal, "INGRESOS", &fmt_ars(self.summary.total_ingresos), pal.success);
            kpi_card(&mut cols[1], pal, "GASTOS", &fmt_ars(self.summary.total_gastos), pal.danger);
            let bal_col = if self.summary.balance >= 0.0 { pal.primary } else { pal.danger };
            kpi_card(&mut cols[2], pal, "BALANCE NETO", &fmt_ars(self.summary.balance), bal_col);
            kpi_card(
                &mut cols[3],
                pal,
                "AHORROS USD",
                &format!("US$ {:.2}", self.summary.total_usd_ahorro),
                pal.warning,
            );
        });

        ui.add_space(18.0);
        card_frame(pal).show(ui, |ui| {
            ui.label(
                RichText::new(format!(
                    "Top Categorías de Gasto ({} movimientos filtrados)",
                    self.summary.tx_count
                ))
                .size(15.0)
                .strong()
                .color(pal.text_main),
            );
            ui.add_space(10.0);
            let max_val = self
                .summary
                .category_totals
                .iter()
                .map(|(_, v)| *v)
                .fold(1.0_f64, f64::max);

            egui::ScrollArea::vertical().max_height(320.0).show(ui, |ui| {
                for (cat, val) in &self.summary.category_totals {
                    let frac = (*val / max_val) as f32;
                    ui.horizontal(|ui| {
                        ui.add_sized([180.0, 22.0], egui::Label::new(RichText::new(cat).color(pal.text_main)));
                        let bar_w = (ui.available_width() - 130.0).max(80.0);
                        let (rect, _) = ui.allocate_exact_size(Vec2::new(bar_w, 16.0), egui::Sense::hover());
                        ui.painter().rect_filled(rect, Rounding::same(4.0), pal.bg_card_alt);
                        let mut fill_rect = rect;
                        fill_rect.set_width((bar_w * frac).max(4.0));
                        ui.painter().rect_filled(fill_rect, Rounding::same(4.0), pal.primary);
                        ui.label(RichText::new(fmt_ars(*val)).strong().color(pal.text_main));
                    });
                    ui.add_space(4.0);
                }
            });
        });
    }

    fn render_movimientos(&mut self, ui: &mut egui::Ui, pal: &ThemePalette) {
        ui.heading(RichText::new("Movimientos").size(24.0).strong().color(pal.text_main));
        ui.add_space(8.0);
        self.render_period_bar(ui, pal);
        ui.add_space(6.0);

        ui.horizontal(|ui| {
            ui.label(RichText::new("Buscar:").color(pal.text_muted));
            let resp = ui.add(egui::TextEdit::singleline(&mut self.search_query).desired_width(260.0));
            if resp.changed() {
                self.transactions = fetch_transactions(
                    &self.conn,
                    self.selected_year,
                    self.selected_month,
                    &self.search_query,
                    250,
                )
                .unwrap_or_default();
            }
            if !self.status_toast.is_empty() {
                ui.label(RichText::new(&self.status_toast).color(pal.success));
            }
        });

        ui.add_space(10.0);
        card_frame(pal).show(ui, |ui| {
            ui.label(RichText::new("Carga rápida (SQLite directo)").strong().color(pal.text_main));
            ui.horizontal(|ui| {
                ui.label("Fecha:");
                ui.add(egui::TextEdit::singleline(&mut self.new_fecha).desired_width(95.0));
                ui.label("Categoría:");
                ui.add(egui::TextEdit::singleline(&mut self.new_cat).desired_width(120.0));
                ui.label("Descripción:");
                ui.add(egui::TextEdit::singleline(&mut self.new_desc).desired_width(150.0));
                ui.label("Ingreso:");
                ui.add(egui::TextEdit::singleline(&mut self.new_ingreso).desired_width(80.0));
                ui.label("Gasto:");
                ui.add(egui::TextEdit::singleline(&mut self.new_gasto).desired_width(80.0));
                if ui.button("+ Guardar").clicked() {
                    let ing: f64 = self.new_ingreso.trim().parse().unwrap_or(0.0);
                    let gas: f64 = self.new_gasto.trim().parse().unwrap_or(0.0);
                    let parts: Vec<&str> = self.new_fecha.split('-').collect();
                    let anio = parts.first().and_then(|s| s.parse().ok()).unwrap_or(2026);
                    let mes = parts.get(1).and_then(|s| s.parse().ok()).unwrap_or(12);
                    match insert_transaction(
                        &self.conn,
                        self.new_fecha.trim(),
                        self.new_cat.trim(),
                        self.new_desc.trim(),
                        ing,
                        gas,
                        mes,
                        anio,
                    ) {
                        Ok(()) => {
                            self.status_toast = "Movimiento guardado en SQLite".to_string();
                            self.new_desc.clear();
                            self.new_ingreso = "0".to_string();
                            self.new_gasto = "0".to_string();
                            self.reload_data();
                        }
                        Err(e) => self.status_toast = format!("Error: {}", e),
                    }
                }
            });
        });

        ui.add_space(10.0);
        card_frame(pal).show(ui, |ui| {
            egui::ScrollArea::vertical().show(ui, |ui| {
                egui::Grid::new("tx_table_grid")
                    .striped(true)
                    .spacing([14.0, 6.0])
                    .show(ui, |ui| {
                        ui.label(RichText::new("Fecha").strong().color(pal.text_muted));
                        ui.label(RichText::new("Categoría").strong().color(pal.text_muted));
                        ui.label(RichText::new("Descripción").strong().color(pal.text_muted));
                        ui.label(RichText::new("Ingreso").strong().color(pal.text_muted));
                        ui.label(RichText::new("Gasto").strong().color(pal.text_muted));
                        ui.end_row();

                        for tx in &self.transactions {
                            ui.label(RichText::new(&tx.fecha).color(pal.text_main));
                            ui.label(RichText::new(&tx.categoria).color(pal.text_main));
                            ui.label(RichText::new(&tx.descripcion).color(pal.text_muted));
                            let ing_txt = if tx.ingreso > 0.0 { fmt_ars(tx.ingreso) } else { "-".to_string() };
                            let gas_txt = if tx.gasto > 0.0 { fmt_ars(tx.gasto) } else { "-".to_string() };
                            ui.label(RichText::new(ing_txt).color(pal.success));
                            ui.label(RichText::new(gas_txt).color(pal.danger));
                            ui.end_row();
                        }
                    });
            });
        });
    }

    fn render_services(&mut self, ui: &mut egui::Ui, pal: &ThemePalette) {
        ui.heading(RichText::new("Servicios del Hogar").size(24.0).strong().color(pal.text_main));
        ui.label(
            RichText::new("Sin Luz = Gas + Agua + Cable (ej. Débito)  •  Con Luz = Gas + Agua + Luz + Cable (ej. Crédito + Débito)")
                .size(12.5)
                .color(pal.text_muted),
        );
        ui.add_space(10.0);
        card_frame(pal).show(ui, |ui| {
            egui::ScrollArea::both().show(ui, |ui| {
                egui::Grid::new("srv_grid")
                    .striped(true)
                    .spacing([12.0, 6.0])
                    .show(ui, |ui| {
                        for h in [
                            "Año",
                            "Mes",
                            "Pers.",
                            "Gas",
                            "Agua",
                            "Luz",
                            "Cable",
                            "Total s/ Luz (G+A+C)",
                            "Total c/ Luz (Todos)",
                            "Cuota/Pers s/ Luz",
                            "Cuota/Pers c/ Luz",
                        ] {
                            ui.label(RichText::new(h).strong().color(pal.text_muted));
                        }
                        ui.end_row();

                        for s in &self.services {
                            let p = s.personas.max(1) as f64;
                            let sin_luz = if s.total_sin_luz > 0.0 {
                                s.total_sin_luz
                            } else {
                                s.gas + s.agua + s.cable
                            };
                            let con_luz = if s.total_con_luz > 0.0 {
                                s.total_con_luz
                            } else {
                                s.gas + s.agua + s.luz + s.cable
                            };
                            let cuota_sin = sin_luz / p;
                            let cuota_con = con_luz / p;
                            ui.label(RichText::new(s.anio.to_string()).color(pal.text_main));
                            ui.label(RichText::new(&s.mes).color(pal.text_main));
                            ui.label(RichText::new(s.personas.to_string()).color(pal.text_main));
                            ui.label(RichText::new(fmt_ars(s.gas)).color(pal.text_main));
                            ui.label(RichText::new(fmt_ars(s.agua)).color(pal.text_main));
                            ui.label(RichText::new(fmt_ars(s.luz)).color(pal.text_main));
                            ui.label(RichText::new(fmt_ars(s.cable)).color(pal.text_main));
                            ui.label(RichText::new(fmt_ars(sin_luz)).strong().color(pal.text_main));
                            ui.label(RichText::new(fmt_ars(con_luz)).strong().color(pal.primary));
                            ui.label(RichText::new(fmt_ars(cuota_sin)).strong().color(pal.warning));
                            ui.label(RichText::new(fmt_ars(cuota_con)).strong().color(pal.success));
                            ui.end_row();
                        }
                    });
            });
        });
    }

    fn render_categories_savings(&mut self, ui: &mut egui::Ui, pal: &ThemePalette) {
        ui.heading(RichText::new("Categorías y Ahorros").size(24.0).strong().color(pal.text_main));
        ui.add_space(12.0);
        ui.columns(2, |cols| {
            card_frame(pal).show(&mut cols[0], |ui| {
                ui.label(RichText::new("Categorías registradas").strong().color(pal.text_main));
                ui.add_space(8.0);
                egui::ScrollArea::vertical().max_height(420.0).show(ui, |ui| {
                    for c in &self.categories {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&c.nombre).strong().color(pal.text_main));
                            ui.label(RichText::new(format!("({}) • {}", c.tipo, c.grupo)).color(pal.text_muted));
                        });
                    }
                });
            });

            card_frame(pal).show(&mut cols[1], |ui| {
                ui.label(RichText::new("Ahorros").strong().color(pal.text_main));
                ui.add_space(8.0);
                egui::ScrollArea::vertical().max_height(420.0).show(ui, |ui| {
                    for sv in &self.savings {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&sv.concepto).color(pal.text_main));
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                let txt = if sv.moneda.eq_ignore_ascii_case("USD") {
                                    format!("US$ {:.2}", sv.monto)
                                } else {
                                    fmt_ars(sv.monto)
                                };
                                ui.label(RichText::new(txt).strong().color(pal.success));
                            });
                        });
                    }
                });
            });
        });
    }

    fn render_ollama(&mut self, ui: &mut egui::Ui, ctx: &egui::Context, pal: &ThemePalette) {
        ui.heading(RichText::new("Asistente Local Ollama (Rust)").size(24.0).strong().color(pal.text_main));
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            ui.label(RichText::new("Modelo:").color(pal.text_muted));
            if !self.ollama_models.is_empty() {
                let prev = self.ollama_selected_model.clone();
                egui::ComboBox::from_id_salt("ollama_model_cb")
                    .selected_text(&self.ollama_selected_model)
                    .show_ui(ui, |ui| {
                        for m in &self.ollama_models {
                            ui.selectable_value(&mut self.ollama_selected_model, m.clone(), m);
                        }
                    });
                if self.ollama_selected_model != prev {
                    set_setting(&self.conn, "ollama_model", &self.ollama_selected_model);
                }
            } else {
                ui.label(RichText::new(&self.ollama_selected_model).color(pal.text_main));
            }
            if ui.button("Reintentar / Iniciar Ollama").clicked() {
                self.ollama_online = None;
                let tx = self.ollama_tx.clone();
                let ctx_ui = ctx.clone();
                std::thread::spawn(move || {
                    let (online, models) = check_or_start_ollama_sync();
                    let _ = tx.send(OllamaEvent::StatusChecked(online, models));
                    ctx_ui.request_repaint();
                });
            }
        });

        ui.add_space(10.0);
        card_frame(pal).show(ui, |ui| {
            egui::ScrollArea::vertical().max_height(340.0).stick_to_bottom(true).show(ui, |ui| {
                for (is_user, msg) in &self.ollama_messages {
                    let prefix = if *is_user { "Vos: " } else { "Ollama: " };
                    let col = if *is_user { pal.primary } else { pal.text_main };
                    ui.label(RichText::new(format!("{}{}", prefix, msg)).color(col));
                    ui.add_space(6.0);
                }
                if self.ollama_busy {
                    ui.label(RichText::new("Pensando localmente con Ollama...").italics().color(pal.text_muted));
                }
            });
        });

        ui.add_space(8.0);
        ui.horizontal(|ui| {
            let enter_hit = ui
                .add(
                    egui::TextEdit::singleline(&mut self.ollama_prompt)
                        .desired_width(ui.available_width() - 100.0)
                        .hint_text("Preguntale algo a Ollama con tus datos reales..."),
                )
                .lost_focus()
                && ui.input(|i| i.key_pressed(egui::Key::Enter));
            if (ui.button("Enviar").clicked() || enter_hit) && !self.ollama_busy {
                self.send_ollama_question(ctx);
            }
        });
    }

    fn render_themes(&mut self, ui: &mut egui::Ui, ctx: &egui::Context, pal: &ThemePalette) {
        ui.heading(RichText::new("Temas Rediseñados (Rust)").size(24.0).strong().color(pal.text_main));
        ui.label(
            RichText::new("Probá las 6 paletas renovadas (3 claras Fintech + 3 oscuras minimalistas) aplicadas al instante.")
                .color(pal.text_muted),
        );
        ui.add_space(16.0);

        egui::Grid::new("rust_themes_grid").spacing([14.0, 14.0]).show(ui, |ui| {
            for (idx, theme_opt) in THEMES.iter().enumerate() {
                let selected = theme_opt.id == self.theme_id;
                let border_col = if selected { theme_opt.primary } else { pal.border };
                egui::Frame::none()
                    .fill(pal.bg_card)
                    .stroke(Stroke::new(if selected { 2.0_f32 } else { 1.0_f32 }, border_col))
                    .rounding(Rounding::same(10.0))
                    .inner_margin(egui::Margin::same(14.0))
                    .show(ui, |ui| {
                        ui.set_min_size(Vec2::new(240.0, 90.0));
                        ui.horizontal(|ui| {
                            for sw in [theme_opt.bg_sidebar, theme_opt.bg_main, theme_opt.bg_card, theme_opt.primary] {
                                let (rect, _) = ui.allocate_exact_size(Vec2::new(22.0, 16.0), egui::Sense::hover());
                                ui.painter().rect_filled(rect, Rounding::same(3.0), sw);
                            }
                        });
                        ui.add_space(6.0);
                        ui.label(RichText::new(theme_opt.name).strong().color(pal.text_main));
                        ui.add_space(6.0);
                        let lbl = if selected { "Activo ✓" } else { "Aplicar" };
                        if ui.button(lbl).clicked() {
                            self.theme_id = theme_opt.id;
                            set_setting(&self.conn, "theme", theme_to_setting_name(theme_opt.id));
                            self.apply_egui_visuals(ctx);
                        }
                    });

                if (idx + 1) % 3 == 0 {
                    ui.end_row();
                }
            }
        });
    }
}

fn kpi_card(ui: &mut egui::Ui, pal: &ThemePalette, title: &str, value: &str, accent: Color32) {
    card_frame(pal).show(ui, |ui| {
        ui.set_min_height(78.0);
        ui.label(RichText::new(title).size(11.5).strong().color(pal.text_muted));
        ui.add_space(6.0);
        ui.label(RichText::new(value).size(20.0).strong().color(accent));
    });
}

fn card_frame(pal: &ThemePalette) -> egui::Frame {
    egui::Frame::none()
        .fill(pal.bg_card)
        .stroke(Stroke::new(1.0_f32, pal.border))
        .rounding(Rounding::same(10.0))
        .inner_margin(egui::Margin::same(14.0))
}

fn month_name(m: i32) -> &'static str {
    match m {
        1 => "Enero",
        2 => "Febrero",
        3 => "Marzo",
        4 => "Abril",
        5 => "Mayo",
        6 => "Junio",
        7 => "Julio",
        8 => "Agosto",
        9 => "Septiembre",
        10 => "Octubre",
        11 => "Noviembre",
        12 => "Diciembre",
        _ => "Otro",
    }
}

fn find_ollama_exe() -> Option<PathBuf> {
    if let Ok(local) = std::env::var("LOCALAPPDATA") {
        let p = PathBuf::from(local).join("Programs").join("Ollama").join("ollama.exe");
        if p.is_file() {
            return Some(p);
        }
    }
    let pf = PathBuf::from(r"C:\Program Files\Ollama\ollama.exe");
    if pf.is_file() {
        return Some(pf);
    }
    None
}

fn check_ollama_tags_once() -> (bool, Vec<String>) {
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(2))
        .build();
    match agent.get("http://127.0.0.1:11434/api/tags").call() {
        Ok(resp) => {
            if let Ok(json) = resp.into_json::<serde_json::Value>() {
                let mut models = Vec::new();
                if let Some(arr) = json.get("models").and_then(|m| m.as_array()) {
                    for item in arr {
                        if let Some(name) = item.get("name").and_then(|n| n.as_str()) {
                            models.push(name.to_string());
                        }
                    }
                }
                return (true, models);
            }
            (true, Vec::new())
        }
        Err(_) => (false, Vec::new()),
    }
}

fn check_or_start_ollama_sync() -> (bool, Vec<String>) {
    let (ok, models) = check_ollama_tags_once();
    if ok {
        return (true, models);
    }
    if let Some(exe) = find_ollama_exe() {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            let _ = std::process::Command::new(exe)
                .arg("serve")
                .creation_flags(0x08000000)
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .spawn();
        }
        for _ in 0..8 {
            std::thread::sleep(Duration::from_millis(500));
            let (ok2, models2) = check_ollama_tags_once();
            if ok2 {
                return (true, models2);
            }
        }
    }
    (false, Vec::new())
}

fn ask_ollama_sync(model: &str, ctx_summary: &str, question: &str) -> Result<String, String> {
    let (online, installed) = check_or_start_ollama_sync();
    if !online {
        return Err("Ollama no está respondiendo en 127.0.0.1:11434. Verificá que Ollama esté instalado.".to_string());
    }
    let chosen = if installed.is_empty() || installed.iter().any(|m| m == model) {
        model.to_string()
    } else if installed.iter().any(|m| m == "llama3.2:1b") {
        "llama3.2:1b".to_string()
    } else {
        installed[0].clone()
    };

    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(150))
        .build();
    let sys = format!(
        "Sos Controlito, asistente financiero en español argentino (vos). Sé claro, breve y basate solo en estos datos reales:\n{}",
        ctx_summary
    );
    let body = serde_json::json!({
        "model": chosen,
        "stream": false,
        "keep_alive": "10m",
        "options": { "num_ctx": 1536, "num_predict": 260, "temperature": 0.25 },
        "messages": [
            { "role": "system", "content": sys },
            { "role": "user", "content": question }
        ]
    });
    let resp = agent
        .post("http://127.0.0.1:11434/api/chat")
        .send_json(body)
        .map_err(|e| e.to_string())?;
    let val: serde_json::Value = resp.into_json().map_err(|e| e.to_string())?;
    let txt = val
        .get("message")
        .and_then(|m| m.get("content"))
        .and_then(|c| c.as_str())
        .unwrap_or("Sin respuesta del modelo.")
        .trim()
        .to_string();
    Ok(txt)
}

fn run_smoke_test(start: Instant, test_ollama: bool) {
    let (conn, db_path) = open_db().expect("No se pudo abrir DB en smoke test");
    let years = fetch_years(&conn).unwrap_or_default();
    let y = years.first().copied();
    let snap = fetch_summary(&conn, y, None).expect("Error leyendo resumen");
    let txs = fetch_transactions(&conn, y, None, "", 50).expect("Error leyendo movimientos");
    let cats = fetch_categories(&conn).expect("Error leyendo categorias");
    let srvs = fetch_services(&conn, y).expect("Error leyendo servicios");
    let saved_theme = get_setting(&conn, "theme").unwrap_or_default();
    let resolved_theme = theme_from_setting_name(&saved_theme);
    let elapsed_ms = start.elapsed().as_secs_f64() * 1000.0;
    println!("RUST_SMOKE_OK db={}", db_path.display());
    println!(
        "STARTUP_DB_QUERY_MS={:.2} year={:?} tx_total={} fetched={} cats={} services={} balance={} theme={}",
        elapsed_ms,
        y,
        snap.tx_count,
        txs.len(),
        cats.len(),
        srvs.len(),
        fmt_ars(snap.balance),
        theme_to_setting_name(resolved_theme)
    );
    if test_ollama {
        let (ok, mods) = check_or_start_ollama_sync();
        println!("RUST_OLLAMA_ONLINE={} MODELS={:?}", ok, mods);
        assert!(ok, "Ollama no respondio desde Rust");
        let reply = ask_ollama_sync("llama3.2:1b", &format!("Balance={}", fmt_ars(snap.balance)), "Dame 1 consejo breve para ahorrar")
            .expect("Error consultando Ollama desde Rust");
        println!("RUST_OLLAMA_REPLY_LEN={} SNIPPET={}", reply.len(), reply.chars().take(100).collect::<String>().replace('\n', " "));
    }
}

fn main() -> eframe::Result<()> {
    let start = Instant::now();
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--smoke-test" || a == "--test-ollama") {
        let test_oll = args.iter().any(|a| a == "--test-ollama");
        run_smoke_test(start, test_oll);
        return Ok(());
    }

    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1180.0, 760.0])
            .with_min_inner_size([900.0, 620.0]),
        ..Default::default()
    };
    eframe::run_native(
        "Controlito (Prototipo Rust)",
        options,
        Box::new(move |cc| Ok(Box::new(ControlitoRustApp::new(cc, start)))),
    )
}
