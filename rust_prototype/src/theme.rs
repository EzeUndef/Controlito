use eframe::egui::Color32;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AppThemeId {
    AlabasterFintech,
    MintBanking,
    EditorialIvory,
    CarbonMinimal,
    CorporateSlate,
    NordicForest,
}

#[derive(Clone, Debug)]
pub struct ThemePalette {
    pub id: AppThemeId,
    pub name: &'static str,
    pub is_dark: bool,
    pub bg_main: Color32,
    pub bg_sidebar: Color32,
    pub bg_card: Color32,
    pub bg_card_alt: Color32,
    pub border: Color32,
    pub text_main: Color32,
    pub text_muted: Color32,
    pub sidebar_text: Color32,
    pub sidebar_muted: Color32,
    pub primary: Color32,
    pub success: Color32,
    pub danger: Color32,
    pub warning: Color32,
}

pub const THEMES: &[ThemePalette] = &[
    ThemePalette {
        id: AppThemeId::AlabasterFintech,
        name: "Alabaster Fintech (Claro)",
        is_dark: false,
        bg_main: Color32::from_rgb(0xF8, 0xFA, 0xFC),
        bg_sidebar: Color32::from_rgb(0x0F, 0x17, 0x2A),
        bg_card: Color32::from_rgb(0xFF, 0xFF, 0xFF),
        bg_card_alt: Color32::from_rgb(0xF1, 0xF5, 0xF9),
        border: Color32::from_rgb(0xE2, 0xE8, 0xF0),
        text_main: Color32::from_rgb(0x0F, 0x17, 0x2A),
        text_muted: Color32::from_rgb(0x64, 0x74, 0x8B),
        sidebar_text: Color32::from_rgb(0xF8, 0xFA, 0xFC),
        sidebar_muted: Color32::from_rgb(0x94, 0xA3, 0xB8),
        primary: Color32::from_rgb(0x1D, 0x4E, 0xD8),
        success: Color32::from_rgb(0x05, 0x96, 0x69),
        danger: Color32::from_rgb(0xDC, 0x26, 0x26),
        warning: Color32::from_rgb(0xD9, 0x77, 0x06),
    },
    ThemePalette {
        id: AppThemeId::MintBanking,
        name: "Mint Banking (Claro)",
        is_dark: false,
        bg_main: Color32::from_rgb(0xF4, 0xF7, 0xF5),
        bg_sidebar: Color32::from_rgb(0x06, 0x4E, 0x3B),
        bg_card: Color32::from_rgb(0xFF, 0xFF, 0xFF),
        bg_card_alt: Color32::from_rgb(0xEC, 0xFD, 0xF5),
        border: Color32::from_rgb(0xD1, 0xFA, 0xE5),
        text_main: Color32::from_rgb(0x06, 0x2E, 0x24),
        text_muted: Color32::from_rgb(0x52, 0x79, 0x6F),
        sidebar_text: Color32::from_rgb(0xEC, 0xFD, 0xF5),
        sidebar_muted: Color32::from_rgb(0xA7, 0xF3, 0xD0),
        primary: Color32::from_rgb(0x05, 0x96, 0x69),
        success: Color32::from_rgb(0x10, 0xB9, 0x81),
        danger: Color32::from_rgb(0xE1, 0x1D, 0x48),
        warning: Color32::from_rgb(0xD9, 0x77, 0x06),
    },
    ThemePalette {
        id: AppThemeId::EditorialIvory,
        name: "Editorial Ivory (Claro)",
        is_dark: false,
        bg_main: Color32::from_rgb(0xFA, 0xF7, 0xF2),
        bg_sidebar: Color32::from_rgb(0x1C, 0x19, 0x17),
        bg_card: Color32::from_rgb(0xFF, 0xFE, 0xFB),
        bg_card_alt: Color32::from_rgb(0xF5, 0xF0, 0xE6),
        border: Color32::from_rgb(0xE7, 0xE0, 0xD3),
        text_main: Color32::from_rgb(0x1C, 0x19, 0x17),
        text_muted: Color32::from_rgb(0x78, 0x71, 0x6C),
        sidebar_text: Color32::from_rgb(0xFA, 0xFA, 0xF9),
        sidebar_muted: Color32::from_rgb(0xA8, 0xA2, 0x9E),
        primary: Color32::from_rgb(0xB4, 0x53, 0x09),
        success: Color32::from_rgb(0x15, 0x80, 0x3D),
        danger: Color32::from_rgb(0xB9, 0x1C, 0x1C),
        warning: Color32::from_rgb(0xCA, 0x8A, 0x04),
    },
    ThemePalette {
        id: AppThemeId::CarbonMinimal,
        name: "Carbon Minimal (Oscuro)",
        is_dark: true,
        bg_main: Color32::from_rgb(0x0B, 0x0B, 0x0F),
        bg_sidebar: Color32::from_rgb(0x12, 0x12, 0x17),
        bg_card: Color32::from_rgb(0x18, 0x18, 0x1F),
        bg_card_alt: Color32::from_rgb(0x20, 0x20, 0x29),
        border: Color32::from_rgb(0x2B, 0x2B, 0x36),
        text_main: Color32::from_rgb(0xF4, 0xF4, 0xF5),
        text_muted: Color32::from_rgb(0xA1, 0xA1, 0xAA),
        sidebar_text: Color32::from_rgb(0xF4, 0xF4, 0xF5),
        sidebar_muted: Color32::from_rgb(0xA1, 0xA1, 0xAA),
        primary: Color32::from_rgb(0x3B, 0x82, 0xF6),
        success: Color32::from_rgb(0x22, 0xC5, 0x5E),
        danger: Color32::from_rgb(0xEF, 0x44, 0x44),
        warning: Color32::from_rgb(0xF5, 0x9E, 0x0B),
    },
    ThemePalette {
        id: AppThemeId::CorporateSlate,
        name: "Corporate Slate (Oscuro)",
        is_dark: true,
        bg_main: Color32::from_rgb(0x0F, 0x17, 0x2A),
        bg_sidebar: Color32::from_rgb(0x09, 0x0E, 0x1A),
        bg_card: Color32::from_rgb(0x1E, 0x29, 0x3B),
        bg_card_alt: Color32::from_rgb(0x26, 0x33, 0x49),
        border: Color32::from_rgb(0x33, 0x41, 0x55),
        text_main: Color32::from_rgb(0xF1, 0xF5, 0xF9),
        text_muted: Color32::from_rgb(0x94, 0xA3, 0xB8),
        sidebar_text: Color32::from_rgb(0xF1, 0xF5, 0xF9),
        sidebar_muted: Color32::from_rgb(0x94, 0xA3, 0xB8),
        primary: Color32::from_rgb(0x0E, 0xA5, 0xE9),
        success: Color32::from_rgb(0x10, 0xB9, 0x81),
        danger: Color32::from_rgb(0xF4, 0x3F, 0x5E),
        warning: Color32::from_rgb(0xF5, 0x9E, 0x0B),
    },
    ThemePalette {
        id: AppThemeId::NordicForest,
        name: "Nordic Forest (Oscuro)",
        is_dark: true,
        bg_main: Color32::from_rgb(0x0B, 0x14, 0x11),
        bg_sidebar: Color32::from_rgb(0x07, 0x0E, 0x0C),
        bg_card: Color32::from_rgb(0x13, 0x22, 0x1D),
        bg_card_alt: Color32::from_rgb(0x1A, 0x2E, 0x27),
        border: Color32::from_rgb(0x23, 0x40, 0x36),
        text_main: Color32::from_rgb(0xEC, 0xFD, 0xF5),
        text_muted: Color32::from_rgb(0x8E, 0xB8, 0xA8),
        sidebar_text: Color32::from_rgb(0xEC, 0xFD, 0xF5),
        sidebar_muted: Color32::from_rgb(0x8E, 0xB8, 0xA8),
        primary: Color32::from_rgb(0x10, 0xB9, 0x81),
        success: Color32::from_rgb(0x34, 0xD3, 0x99),
        danger: Color32::from_rgb(0xFB, 0x71, 0x85),
        warning: Color32::from_rgb(0xFB, 0xBF, 0x24),
    },
];

pub fn get_theme(id: AppThemeId) -> &'static ThemePalette {
    THEMES.iter().find(|t| t.id == id).unwrap_or(&THEMES[0])
}

pub fn theme_to_setting_name(id: AppThemeId) -> &'static str {
    match id {
        AppThemeId::AlabasterFintech => "☀️ Alabaster Fintech",
        AppThemeId::MintBanking => "🌿 Mint Banking",
        AppThemeId::EditorialIvory => "📄 Editorial Ivory",
        AppThemeId::CarbonMinimal => "⚫ Carbon Minimal",
        AppThemeId::CorporateSlate => "💼 Corporate Slate",
        AppThemeId::NordicForest => "🌲 Nordic Forest",
    }
}

pub fn theme_from_setting_name(name: &str) -> AppThemeId {
    let lower = name.to_lowercase();
    if lower.contains("mint") {
        AppThemeId::MintBanking
    } else if lower.contains("ivory") || lower.contains("warm") {
        AppThemeId::EditorialIvory
    } else if lower.contains("carbon") || lower.contains("charcoal") || lower.contains("obsidian") {
        AppThemeId::CarbonMinimal
    } else if lower.contains("slate") || lower.contains("navy") || lower.contains("steel") || lower.contains("blue") {
        AppThemeId::CorporateSlate
    } else if lower.contains("forest") || lower.contains("nordic") {
        AppThemeId::NordicForest
    } else {
        AppThemeId::AlabasterFintech
    }
}
