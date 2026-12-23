"""Conversational AI / NLP Engine for Controlito internal database."""
import re
import unicodedata
from datetime import datetime
from utils.helpers import format_currency, format_date, mes_nombre, mes_numero, MESES


def _strip_accents(text):
    """Normalizes text to lowercase ASCII without diacritics for resilient matching."""
    if not text:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFD", str(text))
        if unicodedata.category(c) != "Mn"
    ).lower().strip()


STOPWORDS = {
    "gaste", "gasto", "gastos", "pague", "pago", "pagos", "compre", "compra", "compras",
    "plata", "dinero", "cuanto", "cuanta", "cuantos", "cuantas", "cuando", "donde",
    "como", "cual", "cuales", "porque", "para", "sobre", "entre", "desde", "hasta",
    "mostrar", "mostrame", "dame", "decime", "tengo", "ahora", "este", "esta", "estos",
    "estas", "mes", "meses", "ano", "anos", "pasado", "anterior", "ultimo", "ultima",
    "nuevo", "nueva", "todo", "todos", "todas", "algo", "hice", "hacer", "dia", "fecha",
    "fueron", "fue", "mas", "menos", "que", "con", "sin", "por", "del", "las", "los",
    "una", "uno", "unos", "unas", "hoy", "ayer", "mejor", "peor", "sobre", "tengo"
}


class FinancialChatEngine:
    """Interprets natural language queries and responds with concrete data from SQLite."""

    def __init__(self, db):
        self.db = db

    def process_query_with_confidence(self, query):
        """Returns (reply_text, is_confident_exact_lookup)."""
        q = _strip_accents(str(query).strip())
        if not q:
            return self._help_message(), False

        # Open-ended advisory/analysis queries should route to Ollama when available
        ai_triggers = [
            "analiza", "analizame", "analisis", "consejo", "consejos",
            "recomienda", "recomendame", "recomendacion", "estrategia",
            "plan", "conviene", "opinas", "ayudame", "explica", "explicame",
            "ollama", "oportunidad", "mejora", "recortar", "ahorrar mas"
        ]
        wants_ai = any(kw in q for kw in ai_triggers)

        reply = self.process_query(query)
        is_help = reply.startswith("🤖 No entendí")
        if is_help or wants_ai:
            return ("" if is_help else reply), False
        return reply, True

    def process_query(self, query):
        q_raw = str(query).strip()
        q = _strip_accents(q_raw)
        if not q:
            return self._help_message()

        # 1. Available money / Current balance
        if any(kw in q for kw in [
            "plata tengo ahora", "saldo actual", "cuanta plata",
            "cuanto tengo", "dinero tengo", "disponible tengo",
            "mi saldo", "cuanto me queda", "patrimonio"
        ]):
            return self._handle_current_balance()

        # 2. Opportunities of improvement / Where to save
        if any(kw in q for kw in [
            "oportunidad", "mejora", "recortar", "ahorrar mas",
            "donde gasto mas", "gasto al pedo", "fuga", "gastos hormiga"
        ]):
            return self._handle_improvement_opportunities()

        # 3. Why did I spend more on TC / Credit Card comparison
        if any(kw in q for kw in [
            "gaste mas en tc", "tarjeta que el mes", "gaste en tc",
            "aumento tc", "subio la tarjeta", "mas en tarjeta"
        ]):
            return self._handle_tc_comparison()

        # 3b. Why did I spend more in <category> than last month?
        m_cat_comp = re.search(r'(?:por que|porque)\s+gaste\s+mas\s+en\s+([a-z0-9\s]+?)(?:\s+que|\?|$)', q)
        if m_cat_comp:
            target = m_cat_comp.group(1).strip()
            if target in ("tc", "tarjeta", "tarjetas", "tarjeta de credito", "tarjetas de credito"):
                return self._handle_tc_comparison()
            return self._handle_category_comparison(target)

        # 4. Comparative table
        if any(kw in q for kw in ["cuadro comparativo", "comparativo de gastos", "comparar meses", "comparar gastos"]):
            return self._handle_comparative_table()

        # 5. Specific month / "este mes" / "mes pasado" (check before generic search so months aren't hijacked)
        month_query = self._extract_month_query(q)
        if month_query and not re.search(r'\b(luz|gas|agua|cable|internet|servicios|tc|tarjeta)\b', q):
            return self._handle_month_summary(month_query)

        # 6. Services inquiry (Luz, gas, agua, cable) - whole words so 'gaste' never matches 'gas'
        if any(re.search(rf'\b{kw}\b', q) for kw in ["luz", "gas", "agua", "cable", "internet", "fibertel", "servicios"]):
            return self._handle_services_query(q)

        # 7. Savings in USD (now matches 'dólar', 'dólares', 'dolar', 'dolares', 'usd')
        if any(re.search(rf'\b{kw}\b', q) for kw in ["dolar", "dolares", "usd", "ahorros", "ahorro"]):
            return self._handle_savings_query()

        # 8. Search specific purchase / category ("que dia gaste en...", "cuando compre...", "cuanto gaste en...")
        search_kw = self._extract_search_keyword(q)
        if search_kw:
            return self._handle_search_item(search_kw)

        # 9. Fallback general search in meaningful tokens
        words = [
            w for w in re.findall(r'\b[a-z0-9]+\b', q)
            if len(w) >= 3 and w not in STOPWORDS
        ]
        for w in words:
            rows = self._find_transactions(w)
            if rows:
                return self._format_search_results(w, rows)

        return self._help_message()

    def _help_message(self):
        return (
            "🤖 No entendí del todo tu consulta, pero puedes preguntarme cosas como:\n\n"
            "• '¿Cuánta plata tengo ahora?'\n"
            "• '¿Cuánto gasté este mes?' o '¿Cuánto gasté en noviembre?'\n"
            "• '¿Qué día gasté en comprar zapatillas / uber / super?'\n"
            "• '¿Por qué gasté más en TC que el mes pasado?'\n"
            "• 'Dame oportunidades de mejora y ahorro'\n"
            "• 'Mostrame un cuadro comparativo de gastos'\n"
            "• '¿Cuánto pagué de luz o servicios?'\n"
            "• '¿Cuántos dólares tengo?'"
        )

    def _get_usd_summary(self):
        savings = self.db.get_savings()
        usd_total = 0.0
        dolar_rate = 1525.0

        for s in savings:
            if s["moneda"] == "USD" and "gasto" not in s["concepto"].lower():
                usd_total += s["monto"]
            elif "cotizacion" in _strip_accents(s["concepto"]) or "bna" in _strip_accents(s["concepto"]):
                if s["monto"] > 0:
                    dolar_rate = s["monto"]

        if usd_total == 0:
            usd_total = sum(s["monto"] for s in savings if s["moneda"] == "USD")

        # Try cached/live rate according to user preference
        try:
            from utils.dolar_api import get_cached_rates
            pref = self.db.get_setting("dolar_rate_type", "blue")
            cached = get_cached_rates()
            if cached and pref in cached and cached[pref].get("venta", 0) > 0:
                dolar_rate = float(cached[pref]["venta"])
        except Exception:
            pass

        return usd_total, dolar_rate

    def _handle_current_balance(self):
        cur = self.db.get_current_available_money()
        now = datetime.now()
        cal_summary = self.db.get_monthly_summary(now.year, now.month)

        usd_total, dolar_rate = self._get_usd_summary()
        pesos = cur["saldo"]
        total_usd_en_pesos = usd_total * dolar_rate
        total_patrimonio = pesos + total_usd_en_pesos

        lines = [
            "💵 Tu estado financiero actual:\n",
            f"• Saldo último mes cargado ({mes_nombre(cur['mes'])} {cur['anio']}): {format_currency(pesos)}",
        ]
        if (cur["anio"], cur["mes"]) != (now.year, now.month) and (cal_summary["ingreso"] > 0 or cal_summary["gasto"] > 0):
            lines.append(
                f"• Saldo mes en curso ({mes_nombre(now.month)} {now.year}): {format_currency(cal_summary['balance'])}"
            )
        lines.extend([
            f"• Ahorros en USD: USD {usd_total:,.2f} (aprox. {format_currency(total_usd_en_pesos)} a cotización ${dolar_rate:,.0f})",
            f"• Patrimonio Líquido Total: {format_currency(total_patrimonio)}\n",
            "💡 Tip: Para ver el desglose cuenta por cuenta, pasa a Modo Data > Bancos & Ahorros."
        ])
        return "\n".join(lines)

    def _handle_improvement_opportunities(self):
        repetitivos = self.db.get_gastos_repetitivos(limit=12)
        top_cats = self.db.get_top_gastos(limit=4)

        resp = "🎯 Auditoría de Oportunidades de Mejora y Ahorro:\n\n"

        # Filter genuine small/medium recurring expenses (exclude credit card settlements / large bills)
        hormiga = []
        for r in repetitivos:
            desc_clean = _strip_accents(r["descripcion"] or "")
            cat_clean = _strip_accents(r["categoria"] or "")
            if not desc_clean or desc_clean in ("gastos del mes", "tc", "pague tc"):
                continue
            if "tarjeta" in cat_clean and r["promedio"] > 100000:
                continue
            hormiga.append(r)

        if hormiga:
            resp += "1. Gastos Hormiga & Fugas Frecuentes detectadas:\n"
            total_fugas = 0.0
            for r in hormiga[:4]:
                desc = r["descripcion"].strip()
                anual = r["promedio"] * r["veces"] * 1.2
                total_fugas += anual
                resp += f"   • {desc} ({r['categoria']}): promedio {format_currency(r['promedio'])} x {r['veces']} veces\n"
            resp += f"   👉 Si reduces a la mitad estos consumos, ahorrarías aprox. {format_currency(total_fugas / 2)} al año.\n\n"

        if top_cats:
            resp += "2. Principales Categorías donde se concentra tu gasto:\n"
            for c in top_cats[:3]:
                resp += f"   • {c['categoria']}: {format_currency(c['total'])} acumulados\n"
            resp += "\n"

        resp += (
            "3. Recomendaciones Prácticas de Acción Inmediata:\n"
            "   • Regla de las 72 Horas: Antes de compras no esenciales, espera 3 días.\n"
            "   • Tarjetas de Crédito: Prioriza el pago total para evitar intereses.\n"
            "   • Servicios: Revisa meses con picos de consumo eléctrico o gas."
        )
        return resp

    def _handle_tc_comparison(self):
        # Find the last 2 months with actual TC expenses (> 0)
        rows = self.db.conn.execute("""
            SELECT anio, mes, SUM(gasto) as total_tc
            FROM transactions
            WHERE gasto > 0
              AND (lower(categoria) LIKE '%tc%' OR lower(categoria) LIKE '%tarjeta%'
                   OR lower(descripcion) LIKE '%tc%' OR lower(descripcion) LIKE '%tarjeta%')
            GROUP BY anio, mes
            HAVING SUM(gasto) > 0
            ORDER BY anio DESC, mes DESC
            LIMIT 2
        """).fetchall()

        if len(rows) < 2:
            return "No tengo suficiente historial consecutivo de pagos de Tarjeta de Crédito para comparar."

        m_actual, m_ant = rows[0], rows[1]
        diff = m_actual["total_tc"] - m_ant["total_tc"]
        pct = (diff / m_ant["total_tc"]) * 100 if m_ant["total_tc"] > 0 else 0

        txs_actual = self.db.conn.execute("""
            SELECT fecha, descripcion, gasto FROM transactions
            WHERE anio=? AND mes=? AND gasto > 0
              AND (lower(categoria) LIKE '%tc%' OR lower(categoria) LIKE '%tarjeta%'
                   OR lower(descripcion) LIKE '%tc%' OR lower(descripcion) LIKE '%tarjeta%')
            ORDER BY gasto DESC LIMIT 4
        """, (m_actual["anio"], m_actual["mes"])).fetchall()

        txs_ant = self.db.conn.execute("""
            SELECT fecha, descripcion, gasto FROM transactions
            WHERE anio=? AND mes=? AND gasto > 0
              AND (lower(categoria) LIKE '%tc%' OR lower(categoria) LIKE '%tarjeta%'
                   OR lower(descripcion) LIKE '%tc%' OR lower(descripcion) LIKE '%tarjeta%')
            ORDER BY gasto DESC LIMIT 3
        """, (m_ant["anio"], m_ant["mes"])).fetchall()

        resp = (
            f"💳 Comparativa de Tarjeta de Crédito (TC):\n\n"
            f"• {mes_nombre(m_actual['mes'])} {m_actual['anio']}: {format_currency(m_actual['total_tc'])}\n"
            f"• {mes_nombre(m_ant['mes'])} {m_ant['anio']}: {format_currency(m_ant['total_tc'])}\n\n"
        )

        if diff > 0:
            resp += f"📈 En {mes_nombre(m_actual['mes'])} gastaste {format_currency(diff)} más (+{pct:.1f}%) que en {mes_nombre(m_ant['mes'])}.\n\n"
        elif diff < 0:
            resp += f"📉 En {mes_nombre(m_actual['mes'])} gastaste {format_currency(abs(diff))} menos ({pct:.1f}%) que en {mes_nombre(m_ant['mes'])}.\n\n"
        else:
            resp += "⚖️ Gastaste exactamente lo mismo en ambos meses.\n\n"

        if txs_actual:
            resp += f"Cargos de {mes_nombre(m_actual['mes'])} {m_actual['anio']}:\n"
            for t in txs_actual:
                desc = t["descripcion"] or "Pago TC"
                resp += f"   • {format_date(t['fecha'])} — {desc}: {format_currency(t['gasto'])}\n"

        if txs_ant:
            resp += f"\nCargos previos de {mes_nombre(m_ant['mes'])} {m_ant['anio']}:\n"
            for t in txs_ant:
                desc = t["descripcion"] or "Pago TC"
                resp += f"   • {format_date(t['fecha'])} — {desc}: {format_currency(t['gasto'])}\n"

        return resp

    def _handle_category_comparison(self, cat_keyword):
        all_tx = self.db.conn.execute(
            "SELECT anio, mes, categoria, descripcion, gasto FROM transactions WHERE gasto > 0 ORDER BY anio DESC, mes DESC"
        ).fetchall()
        matched_rows = [
            r for r in all_tx
            if cat_keyword in _strip_accents(r["categoria"]) or cat_keyword in _strip_accents(r["descripcion"])
        ]
        if not matched_rows:
            return f"🔍 No encontré gastos registrados relacionados con '{cat_keyword}' para comparar entre meses."

        by_month = {}
        for r in matched_rows:
            key = (r["anio"], r["mes"])
            by_month.setdefault(key, []).append(r)

        sorted_months = sorted(by_month.keys(), reverse=True)
        if len(sorted_months) < 2:
            ym = sorted_months[0]
            tot = sum(x["gasto"] for x in by_month[ym])
            return f"Solo tengo gastos de '{cat_keyword}' en {mes_nombre(ym[1])} {ym[0]} ({format_currency(tot)})."

        m_act, m_prev = sorted_months[0], sorted_months[1]
        tot_act = sum(x["gasto"] for x in by_month[m_act])
        tot_prev = sum(x["gasto"] for x in by_month[m_prev])
        diff = tot_act - tot_prev
        pct = (diff / tot_prev) * 100 if tot_prev > 0 else 0

        resp = (
            f"📊 Comparativa en '{cat_keyword}':\n\n"
            f"• {mes_nombre(m_act[1])} {m_act[0]}: {format_currency(tot_act)}\n"
            f"• {mes_nombre(m_prev[1])} {m_prev[0]}: {format_currency(tot_prev)}\n\n"
        )
        if diff > 0:
            resp += f"📈 Gastaste {format_currency(diff)} más (+{pct:.1f}%).\n"
        else:
            resp += f"📉 Gastaste {format_currency(abs(diff))} menos ({pct:.1f}%).\n"

        resp += f"\nPrincipales gastos en {mes_nombre(m_act[1])}:\n"
        for item in sorted(by_month[m_act], key=lambda x: -x["gasto"])[:4]:
            resp += f"   • {item['descripcion'] or item['categoria']}: {format_currency(item['gasto'])}\n"
        return resp

    def _handle_comparative_table(self):
        months = self.db.conn.execute("""
            SELECT DISTINCT anio, mes FROM transactions
            GROUP BY anio, mes HAVING SUM(gasto) > 0
            ORDER BY anio DESC, mes DESC LIMIT 2
        """).fetchall()

        if len(months) < 2:
            return "Necesito al menos 2 meses con gastos registrados para armar un cuadro comparativo."

        m1, m2 = months[0], months[1]
        s1 = self.db.get_monthly_summary(m1["anio"], m1["mes"])
        s2 = self.db.get_monthly_summary(m2["anio"], m2["mes"])

        diff_gasto = s1["gasto"] - s2["gasto"]
        diff_ingreso = s1["ingreso"] - s2["ingreso"]
        diff_bal = s1["balance"] - s2["balance"]

        m2_label = f"{mes_nombre(m2['mes'])} {m2['anio']}"
        m1_label = f"{mes_nombre(m1['mes'])} {m1['anio']}"

        lines = [
            f"📊 Cuadro Comparativo ({m2_label} vs {m1_label}):\n",
            f"• Ingresos:",
            f"   {m2_label}: {format_currency(s2['ingreso'])}  ➔  {m1_label}: {format_currency(s1['ingreso'])} (Dif: {format_currency(diff_ingreso)})",
            f"• Gastos:",
            f"   {m2_label}: {format_currency(s2['gasto'])}  ➔  {m1_label}: {format_currency(s1['gasto'])} (Dif: {format_currency(diff_gasto)})",
            f"• Total Quedó (Sobrante):",
            f"   {m2_label}: {format_currency(s2['balance'])}  ➔  {m1_label}: {format_currency(s1['balance'])} (Dif: {format_currency(diff_bal)})\n",
        ]

        if diff_gasto > 0:
            lines.append(f"⚠️ En {mes_nombre(m1['mes'])} tus gastos aumentaron {format_currency(diff_gasto)} respecto al mes anterior.")
        else:
            lines.append(f"✅ En {mes_nombre(m1['mes'])} lograste reducir tus gastos en {format_currency(abs(diff_gasto))}.")

        return "\n".join(lines)

    def _extract_search_keyword(self, q_norm):
        patterns = [
            r'(?:que dia|cuando|que fecha)\s+(?:gaste|compre|pague)?\s*(?:plata\s+)?(?:en|por)?\s*(?:comprar|pagar|hacer)?\s*([a-z0-9\s]+)',
            r'(?:cuanto gaste|gaste|compre|pague)\s+(?:plata\s+)?(?:en|por)\s+(?:comprar|pagar|hacer)?\s*([a-z0-9\s]+)',
            r'buscar\s+([a-z0-9\s]+)',
            r'precio de\s+([a-z0-9\s]+)'
        ]
        for p in patterns:
            m = re.search(p, q_norm)
            if m:
                kw = m.group(1).strip()
                kw = re.sub(r'^(comprar|pagar|el|la|los|las|un|una|unos|unas|mi|mis|de)\s+', '', kw)
                kw = re.sub(r'^(el|la|los|las|un|una|unos|unas)\s+', '', kw)
                # Don't intercept month queries
                if kw in ("este mes", "mes pasado", "mes anterior") or any(kw == m_name.lower() for m_name in MESES.values()):
                    return None
                if len(kw) >= 2 and kw not in STOPWORDS:
                    return kw
        return None

    def _find_transactions(self, keyword):
        """Accent-insensitive search across transaction descriptions and categories."""
        kw_norm = _strip_accents(keyword)
        if not kw_norm:
            return []

        all_rows = self.db.conn.execute("""
            SELECT fecha, categoria, descripcion, gasto, ingreso
            FROM transactions
            WHERE gasto > 0 OR ingreso > 0
            ORDER BY fecha DESC, id DESC
        """).fetchall()

        matches = []
        tokens = [t for t in kw_norm.split() if len(t) >= 2 and t not in STOPWORDS]
        for r in all_rows:
            haystack = _strip_accents(f"{r['descripcion'] or ''} {r['categoria'] or ''}")
            if kw_norm in haystack or (tokens and all(t in haystack for t in tokens)):
                matches.append(r)
                if len(matches) >= 8:
                    break
        return matches

    def _handle_search_item(self, keyword):
        rows = self._find_transactions(keyword)
        if not rows:
            return f"🔍 No encontré ningún movimiento registrado con '{keyword}' en tu historial. ¿Podría figurar con otro nombre (ej: Supermercado, Educación, Bazar, etc.)?"
        return self._format_search_results(keyword, rows)

    def _format_search_results(self, keyword, rows):
        resp = f"🔎 Encontré {len(rows)} registro(s) para '{keyword}':\n\n"
        total_gasto = 0.0
        total_ing = 0.0
        for r in rows[:6]:
            f_str = format_date(r["fecha"])
            is_gasto = r["gasto"] > 0
            monto_str = format_currency(r["gasto"] if is_gasto else r["ingreso"])
            tipo = "Gasto" if is_gasto else "Ingreso"
            desc = r["descripcion"] or r["categoria"]
            resp += f"• {f_str} — {desc} ({r['categoria']}): {monto_str} [{tipo}]\n"
            total_gasto += r["gasto"] if is_gasto else 0.0
            total_ing += r["ingreso"] if not is_gasto else 0.0

        if len(rows) > 1:
            if total_gasto > 0:
                resp += f"\n💰 Gasto acumulado mostrado: {format_currency(total_gasto)}"
            elif total_ing > 0:
                resp += f"\n💰 Ingreso acumulado mostrado: {format_currency(total_ing)}"
        return resp

    def _extract_month_query(self, q_norm):
        now = datetime.now()
        y_match = re.search(r'\b(202[0-9])\b', q_norm)

        for num, name in MESES.items():
            if re.search(rf'\b{name.lower()}\b', q_norm):
                year = int(y_match.group(1)) if y_match else now.year
                return {"mes": num, "anio": year, "nombre": name}

        if "este mes" in q_norm or "mes actual" in q_norm:
            return {"mes": now.month, "anio": now.year, "nombre": mes_nombre(now.month)}

        if "mes pasado" in q_norm or "mes anterior" in q_norm:
            prev_m = 12 if now.month == 1 else now.month - 1
            prev_y = now.year - 1 if now.month == 1 else now.year
            return {"mes": prev_m, "anio": prev_y, "nombre": mes_nombre(prev_m)}

        return None

    def _handle_month_summary(self, m_info):
        s = self.db.get_monthly_summary(m_info["anio"], m_info["mes"])
        if s["ingreso"] == 0 and s["gasto"] == 0:
            return f"Para {m_info['nombre']} {m_info['anio']} no se registran movimientos cargados aún."

        return (
            f"📅 Resumen de {m_info['nombre']} {m_info['anio']}:\n\n"
            f"• Ingresos Totales: {format_currency(s['ingreso'])}\n"
            f"• Gastos Totales: {format_currency(s['gasto'])}\n"
            f"• Total que quedó (Sobrante): {format_currency(s['balance'])} ({'Superávit ✅' if s['balance'] >= 0 else 'Déficit ⚠️'})"
        )

    def _handle_services_query(self, q_norm):
        now_year = datetime.now().year
        rows = self.db.get_services(now_year)
        if not rows:
            rows = self.db.get_services()
        if not rows:
            return "No hay registros de servicios cargados todavía."

        # Pick most recent active month with any > 0 service, or the last row
        active_rows = [r for r in rows if (r["total_con_luz"] or 0) > 0]
        ultimo = active_rows[-1] if active_rows else rows[-1]
        personas = ultimo["personas"] if "personas" in ultimo.keys() and ultimo["personas"] else 4
        cuota = (ultimo["total_con_luz"] or 0) / max(1, personas)

        return (
            f"⚡ Estado de Servicios ({ultimo['mes']} {ultimo['anio']}):\n\n"
            f"• Gas: {format_currency(ultimo['gas'])}\n"
            f"• Agua: {format_currency(ultimo['agua'])}\n"
            f"• Luz: {format_currency(ultimo['luz'])}\n"
            f"• Cable / Internet: {format_currency(ultimo['cable'])}\n"
            f"• Total con Luz: {format_currency(ultimo['total_con_luz'])}\n"
            f"• División ({personas} personas): {format_currency(cuota)} c/u"
        )

    def _handle_savings_query(self):
        savings = self.db.get_savings()
        if not savings:
            return "No tienes registros de ahorros cargados."

        usd_total, dolar_rate = self._get_usd_summary()
        resp = "💵 Tus Ahorros y Cotización Registrados:\n\n"
        for s in savings:
            sym = "USD" if s["moneda"] == "USD" else "$"
            resp += f"• {s['concepto']}: {sym} {s['monto']:,.2f}\n"

        if usd_total > 0:
            resp += f"\n💰 Equivalente disponible en USD ({usd_total:,.2f} USD): aprox. {format_currency(usd_total * dolar_rate)} (cotización ${dolar_rate:,.0f})"
        return resp
