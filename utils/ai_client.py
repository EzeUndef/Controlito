"""Free AI Providers client (Google Gemini & Groq) for Controlito using Python stdlib."""
import json
import urllib.request
import urllib.error
from datetime import datetime
from utils.helpers import format_currency, mes_nombre

PROVIDERS = {
    "gemini": {
        "label": "🌟 Google Gemini (Gratis - Recomendado)",
        "short_name": "Gemini",
        "key_url": "https://aistudio.google.com/apikey",
        "key_placeholder": "AIzaSy...",
        "default_models": ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"],
        "web_url": "https://gemini.google.com/app",
        "steps": "1. Entra a Google AI Studio con tu Gmail.\n2. Clic en 'Create API Key' (100% gratis, sin tarjeta).\n3. Pega la clave que empieza con 'AIza...' abajo."
    },
    "groq": {
        "label": "⚡ Groq Cloud (Gratis - Ultra Rápido)",
        "short_name": "Groq",
        "key_url": "https://console.groq.com/keys",
        "key_placeholder": "gsk_...",
        "default_models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b"],
        "web_url": "https://gemini.google.com/app",
        "steps": "1. Regístrate gratis en console.groq.com.\n2. Ve a API Keys > 'Create API Key' (sin tarjeta).\n3. Pega la clave que empieza con 'gsk_...' abajo."
    }
}


def build_financial_context(db):
    """Builds an accurate, compact financial snapshot from SQLite for the AI assistant."""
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

    # 2. Category breakdown for current calendar month & previous month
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


def _system_instruction(db):
    context_text = build_financial_context(db)
    return (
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


def validate_ai_key(provider, api_key, timeout=8):
    """
    Validates API key against Google Gemini or Groq and discovers active models.
    Returns (ok: bool, message: str, discovered_models: list[str]).
    """
    key = (api_key or "").strip()
    if not key:
        return False, "Debes ingresar una API Key válida.", []

    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={key}"
        req = urllib.request.Request(url, headers={"User-Agent": "Controlito-App"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    models = []
                    for m in data.get("models", []):
                        methods = m.get("supportedGenerationMethods", [])
                        if "generateContent" in methods:
                            name = m.get("name", "").replace("models/", "")
                            if "gemini" in name and "embedding" not in name and "tts" not in name and "image" not in name:
                                models.append(name)
                    # Prioritize flash models first (best free quota & speed)
                    models.sort(key=lambda x: (0 if "flash" in x else 1, x))
                    if not models:
                        models = PROVIDERS["gemini"]["default_models"]
                    return True, "Sesión conectada con Google Gemini (Gratis).", models[:8]
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                return False, "API Key de Google Gemini inválida o sin permisos. Verifica tu clave en AI Studio.", []
            return False, f"Error HTTP {e.code} al validar con Google Gemini.", []
        except Exception as e:
            return False, f"No se pudo conectar con Google Gemini: {e}", []

    elif provider == "groq":
        url = "https://api.groq.com/openai/v1/models"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {key}", "User-Agent": "Controlito-App"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    models = [
                        m.get("id") for m in data.get("data", [])
                        if m.get("id") and "whisper" not in m.get("id") and "guard" not in m.get("id")
                    ]
                    if not models:
                        models = PROVIDERS["groq"]["default_models"]
                    return True, "Sesión conectada con Groq Cloud (Gratis).", models[:10]
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return False, "API Key de Groq inválida (HTTP 401). Verifica tu clave en console.groq.com.", []
            return False, f"Error HTTP {e.code} al validar con Groq.", []
        except Exception as e:
            return False, f"No se pudo conectar con Groq: {e}", []

    return False, "Proveedor de IA no reconocido.", []


def ask_free_ai(provider, api_key, model, messages_history, db, timeout=30):
    """Queries Google Gemini or Groq using live SQLite financial context."""
    key = (api_key or "").strip()
    if not key:
        return False, "No hay ninguna API Key configurada."

    sys_prompt = _system_instruction(db)

    if provider == "gemini":
        chosen_model = (model or "gemini-2.5-flash").strip()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent?key={key}"

        contents = []
        for msg in messages_history[-10:]:
            role = "model" if msg.get("role") == "assistant" else "user"
            text = (msg.get("content") or "").strip()
            if text:
                contents.append({"role": role, "parts": [{"text": text}]})

        payload = {
            "system_instruction": {"parts": [{"text": sys_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 900
            }
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "Controlito-App"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    reply = "".join(p.get("text", "") for p in parts).strip()
                    if reply:
                        return True, reply
                return False, "Gemini devolvió una respuesta vacía."
        except urllib.error.HTTPError as e:
            err_msg = ""
            try:
                err_msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
            except Exception:
                pass
            if e.code in (400, 401, 403):
                return False, f"API Key inválida o sin acceso al modelo ({chosen_model}). {err_msg}"
            if e.code == 429:
                return False, "Límite gratuito por minuto alcanzado en Gemini. Esperá unos segundos y reintentá."
            if e.code == 404:
                return False, f"El modelo '{chosen_model}' no está disponible. Cambia el modelo en 'Conectar IA Gratis'."
            return False, f"Error de Gemini (HTTP {e.code}): {err_msg}"
        except Exception as e:
            return False, f"Error de conexión con Google Gemini: {e}"

    elif provider == "groq":
        chosen_model = (model or "openai/gpt-oss-120b").strip()
        url = "https://api.groq.com/openai/v1/chat/completions"
        api_messages = [{"role": "system", "content": sys_prompt}]
        for msg in messages_history[-10:]:
            role = msg.get("role", "user")
            if role in ("user", "assistant") and msg.get("content"):
                api_messages.append({"role": role, "content": msg["content"]})

        payload = {
            "model": chosen_model,
            "messages": api_messages,
            "temperature": 0.3,
            "max_tokens": 900
        }
        req = urllib.request.Request(
            url,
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
                    return True, choices[0]["message"]["content"].strip()
                return False, "Groq devolvió una respuesta vacía."
        except urllib.error.HTTPError as e:
            err_msg = ""
            try:
                err_msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
            except Exception:
                pass
            if e.code == 401:
                return False, "API Key de Groq inválida o revocada (HTTP 401)."
            if e.code == 429:
                return False, "Límite temporal gratuito alcanzado en Groq. Esperá unos segundos."
            return False, f"Error de Groq (HTTP {e.code}): {err_msg}"
        except Exception as e:
            return False, f"Error de conexión con Groq: {e}"

    return False, "Proveedor de IA no soportado."


def build_web_prompt(question, db):
    """Builds a ready-to-paste prompt for Gemini Web or ChatGPT Web."""
    ctx = build_financial_context(db)
    q_text = (question or "").strip() or "Analiza mi situación financiera actual, principales gastos y dame recomendaciones concretas para ahorrar más."
    return (
        "Actúa como mi asesor financiero personal. Basándote en mis datos reales de Controlito:\n\n"
        f"{ctx}\n\n"
        f"Mi consulta es: {q_text}"
    )
