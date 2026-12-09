"""OpenAI / ChatGPT integration client for Controlito using Python stdlib."""
import json
import urllib.request
import urllib.error
from datetime import datetime
from utils.helpers import format_currency, mes_nombre

OPENAI_MODELS = ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"]
OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"
OPENAI_API_KEYS_URL = "https://platform.openai.com/api-keys"
CHATGPT_WEB_URL = "https://chatgpt.com/"


def build_financial_context(db):
    """Builds an accurate, compact financial snapshot from SQLite for ChatGPT."""
    now = datetime.now()
    lines = [f"FECHA ACTUAL: {now.strftime('%Y-%m-%d')} ({mes_nombre(now.month)} {now.year})"]

    # 1. Monthly summaries (last 12 active months)
    months = db.conn.execute("""
        SELECT anio, mes, COALESCE(SUM(ingreso),0) as ing, COALESCE(SUM(gasto),0) as gas
        FROM transactions
        GROUP BY anio, mes
        HAVING ing > 0 OR gas > 0
        ORDER BY anio DESC, mes DESC
        LIMIT 12
    """).fetchall()

    if months:
        lines.append("\nRESUMEN MENSUAL (últimos meses activos):")
        for m in months:
            bal = m["ing"] - m["gas"]
            lines.append(
                f"- {mes_nombre(m['mes'])} {m['anio']}: Ingresos {format_currency(m['ing'])}, "
                f"Gastos {format_currency(m['gas'])}, Sobrante {format_currency(bal)}"
            )

    # 2. Category breakdown for current calendar month & top active months
    curr_cats = db.get_category_summary(now.year, now.month)
    if curr_cats:
        lines.append(f"\nCATEGORÍAS DE {mes_nombre(now.month).upper()} {now.year}:")
        for c in curr_cats:
            if c["gasto"] > 0 or c["ingreso"] > 0:
                lines.append(f"- {c['categoria']}: Gasto {format_currency(c['gasto'])} | Ingreso {format_currency(c['ingreso'])}")

    prev_info = db.get_previous_month_balance(now.year, now.month)
    prev_cats = db.get_category_summary(prev_info["anio"], prev_info["mes"])
    if prev_cats:
        lines.append(f"\nCATEGORÍAS DE {mes_nombre(prev_info['mes']).upper()} {prev_info['anio']}:")
        for c in prev_cats[:10]:
            if c["gasto"] > 0 or c["ingreso"] > 0:
                lines.append(f"- {c['categoria']}: Gasto {format_currency(c['gasto'])} | Ingreso {format_currency(c['ingreso'])}")

    # 3. Registered categories list
    all_cats = db.get_available_categories()
    if all_cats:
        lines.append(f"\nCATEGORÍAS REGISTRADAS: {', '.join(all_cats)}")

    # 4. Recent 45 transactions
    recent_tx = db.get_transactions(limit=45, order_by="fecha", order_dir="DESC")
    if recent_tx:
        lines.append("\nÚLTIMOS 45 MOVIMIENTOS:")
        for r in recent_tx:
            desc = r["descripcion"] or "-"
            lines.append(
                f"- {r['fecha']} | {r['categoria']} | {desc} | Ing: {format_currency(r['ingreso'])} | Gas: {format_currency(r['gasto'])}"
            )

    # 5. Services recent
    services = db.get_services()
    if services:
        lines.append("\nSERVICIOS DEL HOGAR (últimos 6 períodos):")
        for s in services[-6:]:
            personas = s["personas"] if "personas" in s.keys() and s["personas"] else 4
            tot = s["total_con_luz"] or 0.0
            lines.append(
                f"- {s['mes']} {s['anio']}: Total {format_currency(tot)} "
                f"(Gas {format_currency(s['gas'])}, Agua {format_currency(s['agua'])}, "
                f"Luz {format_currency(s['luz'])}, Cable {format_currency(s['cable'])}) | "
                f"Dividido entre {personas}: {format_currency(tot / max(1, personas))} c/u"
            )

    # 6. Savings & Banks
    savings = db.get_savings()
    if savings:
        lines.append("\nAHORROS Y COTIZACIONES:")
        for sv in savings:
            sym = "USD" if sv["moneda"] == "USD" else "$"
            lines.append(f"- {sv['concepto']}: {sym} {sv['monto']:,.2f}")

    banks = db.get_bank_accounts()
    if banks:
        lines.append("\nCUENTAS BANCARIAS:")
        for b in banks:
            lines.append(f"- {b['banco']} ({b['motivo'] or '-'}) | Alias: {b['alias'] or '-'}")

    return "\n".join(lines)


def validate_openai_key(api_key, timeout=8):
    """Verifies an OpenAI API key against /v1/models. Returns (ok: bool, message: str)."""
    key = (api_key or "").strip()
    if not key or not key.startswith("sk-"):
        return False, "La clave debe comenzar con 'sk-' (ej: sk-proj-...)."

    req = urllib.request.Request(
        OPENAI_MODELS_URL,
        headers={
            "Authorization": f"Bearer {key}",
            "User-Agent": "Controlito-App"
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return True, "Sesión conectada con OpenAI correctamente."
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False, "API Key inválida o revocada (HTTP 401). Verifica tu clave en OpenAI."
        if e.code == 429:
            return False, "Límite de cuota excedido en tu cuenta de OpenAI (HTTP 429)."
        return False, f"Error HTTP {e.code} al validar con OpenAI."
    except Exception as e:
        return False, f"No se pudo conectar con OpenAI (revisa tu internet): {e}"

    return False, "Respuesta inesperada del servidor de OpenAI."


def ask_chatgpt(api_key, model, messages_history, db, timeout=30):
    """Sends conversation + live financial DB context to OpenAI Chat Completions API."""
    key = (api_key or "").strip()
    if not key:
        return False, "No hay sesión de ChatGPT conectada."

    context_text = build_financial_context(db)
    system_prompt = (
        "Eres Controlito AI, un asesor financiero personal experto integrado en la app Controlito.\n"
        "Responde siempre en español rioplatense/argentino claro, directo y profesional (tratando de vos al usuario).\n"
        "Usa EXCLUSIVAMENTE los datos reales del usuario provistos abajo para responder cifras, fechas, categorías y saldos. "
        "Si un dato no figura en los movimientos cargados, dilo con honestidad sin inventar cifras.\n"
        "IMPORTANTE DE FORMATO: La ventana donde se muestra tu respuesta es texto plano sin renderizador Markdown, "
        "así que NO uses asteriscos dobles (**), ni almohadillas (###), ni tablas con barras (| --- |). "
        "Usa viñetas con '•', emojis sobrios y saltos de línea claros.\n\n"
        "=== DATOS FINANCIEROS DEL USUARIO ===\n"
        f"{context_text}"
    )

    api_messages = [{"role": "system", "content": system_prompt}]
    for msg in messages_history[-10:]:
        role = msg.get("role", "user")
        if role in ("user", "assistant") and msg.get("content"):
            api_messages.append({"role": role, "content": msg["content"]})

    payload = {
        "model": model or "gpt-4o-mini",
        "messages": api_messages,
        "temperature": 0.3,
        "max_tokens": 900
    }

    req = urllib.request.Request(
        OPENAI_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "Controlito-App"
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices", [])
            if choices:
                reply = choices[0]["message"]["content"].strip()
                return True, reply
            return False, "OpenAI devolvió una respuesta vacía."
    except urllib.error.HTTPError as e:
        err_detail = ""
        try:
            err_json = json.loads(e.read().decode("utf-8"))
            err_detail = err_json.get("error", {}).get("message", "")
        except Exception:
            pass
        if e.code == 401:
            return False, "Tu sesión/API Key de OpenAI es inválida o expiró (HTTP 401). Vuelve a iniciar sesión."
        if e.code == 429:
            return False, f"Sin cuota o límite alcanzado en OpenAI (HTTP 429). {err_detail}"
        return False, f"Error de OpenAI (HTTP {e.code}): {err_detail}"
    except Exception as e:
        return False, f"Error de red al consultar ChatGPT: {e}"


def build_web_prompt(question, db):
    """Builds a ready-to-paste prompt for ChatGPT Web (chatgpt.com)."""
    ctx = build_financial_context(db)
    q_text = (question or "").strip() or "Analiza mi situación financiera actual, principales gastos y dame recomendaciones concretas para ahorrar más."
    return (
        "Actúa como mi asesor financiero personal. Basándote en mis datos reales de Controlito:\n\n"
        f"{ctx}\n\n"
        f"Mi consulta es: {q_text}"
    )
