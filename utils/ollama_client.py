"""Local Ollama AI client, auto-installer, and model manager for Controlito."""
import json
import os
import shutil
import subprocess
import urllib.request
import urllib.error
from datetime import datetime
from utils.helpers import format_currency, mes_nombre

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
OLLAMA_DOWNLOAD_URL = "https://ollama.com/download/OllamaSetup.exe"

RECOMMENDED_MODELS = [
    ("llama3.2:3b", "Llama 3.2 (3B • ~2.0 GB) — Equilibrado en español (Recomendado)"),
    ("qwen2.5:3b", "Qwen 2.5 (3B • ~1.9 GB) — Muy bueno con números y tablas"),
    ("llama3.2:1b", "Llama 3.2 (1B • ~1.3 GB) — Ultra rápido para PCs con poca RAM"),
    ("gemma3:4b", "Gemma 3 (4B • ~3.3 GB) — Alta calidad (requiere 8+ GB RAM)"),
]


def find_ollama_executable():
    """Finds the ollama.exe binary on Windows."""
    path_cmd = shutil.which("ollama")
    if path_cmd and os.path.isfile(path_cmd):
        return path_cmd

    candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
        os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Ollama", "ollama.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def is_ollama_installed():
    return find_ollama_executable() is not None


def is_ollama_running(timeout=2):
    """Checks if Ollama local server is responding at 127.0.0.1:11434."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def start_ollama_server():
    """Attempts to start Ollama background daemon cleanly on Windows without console flash."""
    if is_ollama_running():
        return True
    exe = find_ollama_executable()
    if not exe:
        return False
    try:
        creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        subprocess.Popen(
            [exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags
        )
        # Wait briefly for server startup
        import time
        for _ in range(10):
            if is_ollama_running(timeout=1):
                return True
            time.sleep(0.5)
    except Exception:
        pass
    return is_ollama_running()


def list_installed_models(timeout=3):
    """Returns list of installed Ollama model names (e.g. ['llama3.2:3b'])."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return [m.get("name") for m in data.get("models", []) if m.get("name")]
    except Exception:
        pass
    return []


def install_ollama_windows(progress_callback=None):
    """
    Installs Ollama on Windows using winget (or direct installer fallback).
    progress_callback(status_text: str) is optional.
    Returns (ok: bool, message: str).
    """
    def _log(msg):
        if progress_callback:
            progress_callback(msg)

    creationflags = 0x08000000 if os.name == "nt" else 0

    # 1. Try winget first (official Microsoft package manager)
    if shutil.which("winget"):
        _log("Instalando Ollama mediante winget (puede tardar 1-2 minutos)...")
        try:
            proc = subprocess.run(
                [
                    "winget", "install", "--id", "Ollama.Ollama",
                    "--silent", "--accept-source-agreements", "--accept-package-agreements"
                ],
                capture_output=True,
                text=True,
                creationflags=creationflags,
                timeout=300
            )
            if proc.returncode == 0 or is_ollama_installed():
                _log("Ollama instalado. Iniciando servicio local...")
                start_ollama_server()
                return True, "Ollama instalado y ejecutándose correctamente."
        except Exception:
            pass

    # 2. Fallback: download OllamaSetup.exe directly from ollama.com
    try:
        import tempfile
        _log("Descargando instalador oficial desde ollama.com...")
        setup_path = os.path.join(tempfile.gettempdir(), "OllamaSetup.exe")
        urllib.request.urlretrieve(OLLAMA_DOWNLOAD_URL, setup_path)
        _log("Ejecutando instalador silencioso de Ollama...")
        subprocess.run(
            [setup_path, "/VERYSILENT", "/NORESTART"],
            check=True,
            creationflags=creationflags,
            timeout=300
        )
        start_ollama_server()
        if is_ollama_installed():
            return True, "Ollama instalado y ejecutándose correctamente."
    except Exception as e:
        return False, f"No se pudo instalar Ollama automáticamente: {e}"

    return False, "No se detectó Ollama tras la instalación. Reinicia la app o instálalo desde ollama.com."


def pull_model(model_name, progress_callback=None):
    """
    Pulls/downloads an Ollama model via streaming /api/pull.
    progress_callback(status_text: str, pct: float) receives updates (pct in 0..1).
    Returns (ok: bool, message: str).
    """
    if not start_ollama_server():
        return False, "El servidor local de Ollama no está en ejecución."

    payload = json.dumps({"name": model_name, "stream": True}).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/pull",
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            for raw_line in resp:
                if not raw_line:
                    continue
                try:
                    event = json.loads(raw_line.decode("utf-8"))
                except Exception:
                    continue
                if "error" in event:
                    return False, event["error"]
                status = event.get("status", "Descargando...")
                total = event.get("total", 0) or 0
                completed = event.get("completed", 0) or 0
                pct = (completed / total) if total > 0 else 0.0
                if progress_callback:
                    if total > 0:
                        mb_done = completed / (1024 * 1024)
                        mb_tot = total / (1024 * 1024)
                        progress_callback(f"{status}: {mb_done:.0f} / {mb_tot:.0f} MB ({pct*100:.0f}%)", pct)
                    else:
                        progress_callback(status, pct)
        return True, f"Modelo '{model_name}' descargado y listo para usar."
    except Exception as e:
        return False, f"Error descargando el modelo '{model_name}': {e}"


def build_financial_context(db):
    """Builds an accurate, compact financial snapshot from SQLite for Ollama."""
    now = datetime.now()
    lines = [f"FECHA ACTUAL: {now.strftime('%Y-%m-%d')} ({mes_nombre(now.month)} {now.year})"]

    months = db.conn.execute("""
        SELECT anio, mes, COALESCE(SUM(ingreso),0) as ing, COALESCE(SUM(gasto),0) as gas
        FROM transactions
        GROUP BY anio, mes
        HAVING ing > 0 OR gas > 0
        ORDER BY anio DESC, mes DESC
        LIMIT 8
    """).fetchall()

    if months:
        lines.append("\nRESUMEN MENSUAL (últimos meses):")
        for m in months:
            bal = m["ing"] - m["gas"]
            lines.append(
                f"- {mes_nombre(m['mes'])} {m['anio']}: Ingresos {format_currency(m['ing'])}, "
                f"Gastos {format_currency(m['gas'])}, Sobrante {format_currency(bal)}"
            )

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

    all_cats = db.get_available_categories()
    if all_cats:
        lines.append(f"\nCATEGORÍAS REGISTRADAS: {', '.join(all_cats)}")

    recent_tx = db.get_transactions(limit=35, order_by="fecha", order_dir="DESC")
    if recent_tx:
        lines.append("\nÚLTIMOS 35 MOVIMIENTOS:")
        for r in recent_tx:
            desc = r["descripcion"] or "-"
            lines.append(
                f"- {r['fecha']} | {r['categoria']} | {desc} | Ing: {format_currency(r['ingreso'])} | Gas: {format_currency(r['gasto'])}"
            )

    services = db.get_services()
    if services:
        lines.append("\nSERVICIOS DEL HOGAR (últimos 4 meses):")
        for s in services[-4:]:
            personas = s["personas"] if "personas" in s.keys() and s["personas"] else 4
            tot = s["total_con_luz"] or 0.0
            lines.append(
                f"- {s['mes']} {s['anio']}: Total {format_currency(tot)} "
                f"(Gas {format_currency(s['gas'])}, Agua {format_currency(s['agua'])}, "
                f"Luz {format_currency(s['luz'])}, Cable {format_currency(s['cable'])}) | "
                f"Dividido entre {personas}: {format_currency(tot / max(1, personas))} c/u"
            )

    savings = db.get_savings()
    if savings:
        lines.append("\nAHORROS Y COTIZACIONES:")
        for sv in savings:
            sym = "USD" if sv["moneda"] == "USD" else "$"
            lines.append(f"- {sv['concepto']}: {sym} {sv['monto']:,.2f}")

    return "\n".join(lines)


def ask_ollama(model, messages_history, db, timeout=90):
    """Queries local Ollama /api/chat endpoint with SQLite financial context."""
    if not start_ollama_server():
        return False, "Ollama no está corriendo en este equipo."

    installed = list_installed_models()
    chosen = (model or "").strip()
    if not chosen or (installed and chosen not in installed):
        chosen = installed[0] if installed else "llama3.2:3b"

    context_text = build_financial_context(db)
    system_prompt = (
        "Eres Controlito AI, un asesor financiero personal experto ejecutándose 100% local en la PC del usuario.\n"
        "Responde siempre en español argentino claro, conciso y profesional (tratando de vos al usuario).\n"
        "Usa EXCLUSIVAMENTE los datos reales provistos abajo para responder cifras, fechas, categorías y saldos. "
        "No inventes datos que no estén en la lista.\n"
        "IMPORTANTE DE FORMATO: La ventana donde se muestra tu respuesta es texto plano sin renderizador Markdown, "
        "así que NO uses asteriscos dobles (**), ni almohadillas (###), ni tablas con barras (| --- |). "
        "Usa viñetas con '•' y saltos de línea claros.\n\n"
        "=== DATOS FINANCIEROS DEL USUARIO ===\n"
        f"{context_text}"
    )

    chat_messages = [{"role": "system", "content": system_prompt}]
    for msg in messages_history[-8:]:
        role = msg.get("role", "user")
        if role in ("user", "assistant") and msg.get("content"):
            chat_messages.append({"role": role, "content": msg["content"]})

    payload = {
        "model": chosen,
        "messages": chat_messages,
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }

    req = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            reply = data.get("message", {}).get("content", "").strip()
            if reply:
                return True, reply
            return False, "Ollama devolvió una respuesta vacía."
    except urllib.error.HTTPError as e:
        err_detail = ""
        try:
            err_detail = json.loads(e.read().decode("utf-8")).get("error", "")
        except Exception:
            pass
        return False, f"Error de Ollama (HTTP {e.code}): {err_detail}"
    except Exception as e:
        return False, f"Error consultando a Ollama local: {e}"
