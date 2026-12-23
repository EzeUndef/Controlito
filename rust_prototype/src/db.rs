use rusqlite::{params, Connection, Result};
use std::path::PathBuf;

#[derive(Clone, Debug)]
pub struct TransactionRow {
    pub id: i64,
    pub fecha: String,
    pub categoria: String,
    pub descripcion: String,
    pub ingreso: f64,
    pub gasto: f64,
    pub mes: i32,
    pub anio: i32,
}

#[derive(Clone, Debug)]
pub struct CategoryRow {
    pub nombre: String,
    pub tipo: String,
    pub grupo: String,
    pub color: String,
}

#[derive(Clone, Debug)]
pub struct ServiceRow {
    pub anio: i32,
    pub mes: String,
    pub mes_num: i32,
    pub personas: i32,
    pub gas: f64,
    pub agua: f64,
    pub luz: f64,
    pub cable: f64,
    pub total_sin_luz: f64,
    pub total_con_luz: f64,
}

#[derive(Clone, Debug)]
pub struct SavingRow {
    pub concepto: String,
    pub monto: f64,
    pub moneda: String,
}

#[derive(Clone, Debug, Default)]
pub struct SummarySnapshot {
    pub total_ingresos: f64,
    pub total_gastos: f64,
    pub balance: f64,
    pub total_ars_ahorro: f64,
    pub total_usd_ahorro: f64,
    pub tx_count: usize,
    pub category_totals: Vec<(String, f64)>,
}

pub fn resolve_db_path() -> PathBuf {
    let home = std::env::var("USERPROFILE")
        .or_else(|_| std::env::var("HOME"))
        .unwrap_or_else(|_| ".".to_string());
    let cfg_dir = PathBuf::from(&home).join(".controlito");
    let cfg_file = cfg_dir.join("config.json");
    if let Ok(raw) = std::fs::read_to_string(&cfg_file) {
        if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
            if let Some(custom) = val.get("custom_db_path").and_then(|v| v.as_str()) {
                let p = PathBuf::from(custom);
                if p.exists() {
                    return p;
                }
            }
        }
    }
    cfg_dir.join("controlito.db")
}

pub fn open_db() -> Result<(Connection, PathBuf)> {
    let path = resolve_db_path();
    let conn = Connection::open(&path)?;
    Ok((conn, path))
}

pub fn fetch_years(conn: &Connection) -> Result<Vec<i32>> {
    let mut stmt = conn.prepare("SELECT DISTINCT anio FROM transactions ORDER BY anio DESC")?;
    let rows = stmt.query_map([], |r| r.get(0))?;
    let mut years = Vec::new();
    for y in rows {
        years.push(y?);
    }
    Ok(years)
}

pub fn fetch_summary(conn: &Connection, anio: Option<i32>, mes: Option<i32>) -> Result<SummarySnapshot> {
    let mut snap = SummarySnapshot::default();
    let mut where_parts = Vec::new();
    let mut param_vals: Vec<i32> = Vec::new();
    if let Some(y) = anio {
        where_parts.push("anio = ?");
        param_vals.push(y);
    }
    if let Some(m) = mes {
        where_parts.push("mes = ?");
        param_vals.push(m);
    }
    let where_sql = if where_parts.is_empty() {
        String::new()
    } else {
        format!("WHERE {}", where_parts.join(" AND "))
    };

    let sql = format!(
        "SELECT COALESCE(SUM(ingreso),0), COALESCE(SUM(gasto),0), COUNT(*) FROM transactions {}",
        where_sql
    );
    let mut stmt = conn.prepare(&sql)?;
    let (ing, gas, cnt): (f64, f64, i64) = match param_vals.len() {
        0 => stmt.query_row([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?,
        1 => stmt.query_row([param_vals[0]], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?,
        _ => stmt.query_row([param_vals[0], param_vals[1]], |r| {
            Ok((r.get(0)?, r.get(1)?, r.get(2)?))
        })?,
    };
    snap.total_ingresos = ing;
    snap.total_gastos = gas;
    snap.balance = ing - gas;
    snap.tx_count = cnt as usize;

    let cat_sql = format!(
        "SELECT categoria, COALESCE(SUM(gasto),0) AS tot FROM transactions {} GROUP BY categoria HAVING tot > 0 ORDER BY tot DESC LIMIT 10",
        where_sql
    );
    let mut cstmt = conn.prepare(&cat_sql)?;
    let cat_iter = cstmt.query_map(rusqlite::params_from_iter(param_vals.iter()), |r| {
        Ok((r.get::<_, String>(0)?, r.get::<_, f64>(1)?))
    })?;
    for item in cat_iter {
        snap.category_totals.push(item?);
    }

    if let Ok(mut sstmt) = conn.prepare("SELECT moneda, COALESCE(SUM(monto),0) FROM savings GROUP BY moneda") {
        if let Ok(rows) = sstmt.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, f64>(1)?))) {
            for r in rows.flatten() {
                if r.0.eq_ignore_ascii_case("USD") {
                    snap.total_usd_ahorro += r.1;
                } else {
                    snap.total_ars_ahorro += r.1;
                }
            }
        }
    }

    Ok(snap)
}

pub fn fetch_transactions(
    conn: &Connection,
    anio: Option<i32>,
    mes: Option<i32>,
    search: &str,
    limit: usize,
) -> Result<Vec<TransactionRow>> {
    let mut conds = Vec::new();
    if let Some(y) = anio {
        conds.push(format!("anio = {}", y));
    }
    if let Some(m) = mes {
        conds.push(format!("mes = {}", m));
    }
    let clean_search = search.trim().replace('\'', "''");
    if !clean_search.is_empty() {
        conds.push(format!(
            "(LOWER(categoria) LIKE LOWER('%{}%') OR LOWER(COALESCE(descripcion,'')) LIKE LOWER('%{}%'))",
            clean_search, clean_search
        ));
    }
    let where_clause = if conds.is_empty() {
        String::new()
    } else {
        format!("WHERE {}", conds.join(" AND "))
    };
    let sql = format!(
        "SELECT id, fecha, categoria, COALESCE(descripcion,''), COALESCE(ingreso,0), COALESCE(gasto,0), mes, anio \
         FROM transactions {} ORDER BY fecha DESC, id DESC LIMIT {}",
        where_clause, limit
    );
    let mut stmt = conn.prepare(&sql)?;
    let iter = stmt.query_map([], |r| {
        Ok(TransactionRow {
            id: r.get(0)?,
            fecha: r.get(1)?,
            categoria: r.get(2)?,
            descripcion: r.get(3)?,
            ingreso: r.get(4)?,
            gasto: r.get(5)?,
            mes: r.get(6)?,
            anio: r.get(7)?,
        })
    })?;
    let mut out = Vec::new();
    for row in iter {
        out.push(row?);
    }
    Ok(out)
}

pub fn insert_transaction(
    conn: &Connection,
    fecha: &str,
    categoria: &str,
    descripcion: &str,
    ingreso: f64,
    gasto: f64,
    mes: i32,
    anio: i32,
) -> Result<()> {
    conn.execute(
        "INSERT INTO transactions (fecha, categoria, descripcion, ingreso, gasto, mes, anio) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
        params![fecha, categoria, descripcion, ingreso, gasto, mes, anio],
    )?;
    Ok(())
}

pub fn fetch_categories(conn: &Connection) -> Result<Vec<CategoryRow>> {
    let mut stmt = conn.prepare("SELECT nombre, tipo, grupo, color FROM categories ORDER BY nombre ASC")?;
    let iter = stmt.query_map([], |r| {
        Ok(CategoryRow {
            nombre: r.get(0)?,
            tipo: r.get(1)?,
            grupo: r.get(2)?,
            color: r.get(3)?,
        })
    })?;
    let mut out = Vec::new();
    for r in iter {
        out.push(r?);
    }
    Ok(out)
}

pub fn fetch_services(conn: &Connection, anio: Option<i32>) -> Result<Vec<ServiceRow>> {
    let where_sql = anio.map(|y| format!("WHERE anio = {}", y)).unwrap_or_default();
    let sql = format!(
        "SELECT anio, mes, mes_num, COALESCE(personas,4), COALESCE(gas,0), COALESCE(agua,0), COALESCE(luz,0), COALESCE(cable,0), COALESCE(total_sin_luz,0), COALESCE(total_con_luz,0) \
         FROM services {} ORDER BY anio DESC, mes_num ASC",
        where_sql
    );
    let mut stmt = conn.prepare(&sql)?;
    let iter = stmt.query_map([], |r| {
        Ok(ServiceRow {
            anio: r.get(0)?,
            mes: r.get(1)?,
            mes_num: r.get(2)?,
            personas: r.get(3)?,
            gas: r.get(4)?,
            agua: r.get(5)?,
            luz: r.get(6)?,
            cable: r.get(7)?,
            total_sin_luz: r.get(8)?,
            total_con_luz: r.get(9)?,
        })
    })?;
    let mut out = Vec::new();
    for r in iter {
        out.push(r?);
    }
    Ok(out)
}

pub fn fetch_savings(conn: &Connection) -> Result<Vec<SavingRow>> {
    let mut stmt = conn.prepare("SELECT concepto, COALESCE(monto,0), COALESCE(moneda,'ARS') FROM savings ORDER BY moneda DESC, monto DESC")?;
    let iter = stmt.query_map([], |r| {
        Ok(SavingRow {
            concepto: r.get(0)?,
            monto: r.get(1)?,
            moneda: r.get(2)?,
        })
    })?;
    let mut out = Vec::new();
    for r in iter {
        out.push(r?);
    }
    Ok(out)
}

pub fn get_setting(conn: &Connection, key: &str) -> Option<String> {
    conn.query_row(
        "SELECT value FROM app_settings WHERE key = ?1",
        params![key],
        |r| r.get::<_, String>(0),
    )
    .ok()
}

pub fn set_setting(conn: &Connection, key: &str, value: &str) {
    let _ = conn.execute(
        "INSERT INTO app_settings (key, value) VALUES (?1, ?2) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        params![key, value],
    );
}

pub fn fmt_ars(val: f64) -> String {
    let neg = val < 0.0;
    let abs = val.abs();
    let int_part = abs.trunc() as u64;
    let dec_part = ((abs.fract()) * 100.0).round() as u64 % 100;
    let s = int_part.to_string();
    let mut grouped = String::new();
    for (idx, ch) in s.chars().rev().enumerate() {
        if idx > 0 && idx % 3 == 0 {
            grouped.push('.');
        }
        grouped.push(ch);
    }
    let rev: String = grouped.chars().rev().collect();
    if neg {
        format!("-${},{:02}", rev, dec_part)
    } else {
        format!("${},{:02}", rev, dec_part)
    }
}
