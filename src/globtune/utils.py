"""Funciones auxiliares que no dependen de la interfaz."""

import json
import math
import os
import re
import subprocess
import uuid
from datetime import datetime

# ── Archivos ──


def leer_json(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, type(defecto)) else defecto
    except (OSError, ValueError):
        return defecto


def guardar_json(ruta, datos):
    """Escritura atómica: si se corta la luz a mitad, el archivo anterior queda intacto."""
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(temporal, ruta)


def ruta_disponible(ruta):
    """Devuelve `ruta` o, si ya existe, «nombre (2).ext», «nombre (3).ext»…"""
    if not os.path.exists(ruta):
        return ruta
    base, ext = os.path.splitext(ruta)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


def nombre_seguro(nombre, defecto="sin nombre"):
    """Nombre de archivo sin caracteres que Windows no acepta."""
    nombre = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", os.path.basename(nombre or "")).strip(" .")
    return nombre[:120] or defecto


def nombre_desde_archivo(ruta):
    """«02_aplausos-fuertes.mp3» → «Aplausos fuertes»."""
    base = os.path.splitext(os.path.basename(ruta))[0]
    base = re.sub(r"^\d+[\s._-]+", "", base)
    base = re.sub(r"[_]+|(?<=\w)-(?=\w)", " ", base).strip()
    return (base[:1].upper() + base[1:]) if base else "Sonido"


def tamano_carpeta(carpeta):
    total = 0
    for raiz, _, archivos in os.walk(carpeta):
        for nombre in archivos:
            try:
                total += os.path.getsize(os.path.join(raiz, nombre))
            except OSError:
                pass
    return total


def mostrar_en_carpeta(ruta):
    """Abre el Explorador de Windows con el archivo seleccionado (o la carpeta)."""
    try:
        if os.name == "nt":
            if os.path.isdir(ruta):
                os.startfile(ruta)  # noqa: S606 (abre la carpeta con el Explorador)
            else:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(ruta)])
        else:
            subprocess.Popen(["xdg-open", ruta if os.path.isdir(ruta) else os.path.dirname(ruta)])
        return True
    except OSError:
        return False


def nuevo_id(prefijo=""):
    return prefijo + uuid.uuid4().hex[:10]


# ── Texto ──

def recortar(texto, maximo):
    texto = texto or ""
    return texto if len(texto) <= maximo else texto[:maximo - 1].rstrip() + "…"


def plural(n, singular, plural_=None):
    return f"{n} {singular if n == 1 else (plural_ or singular + 's')}"


def formatear_bytes(cantidad):
    if cantidad is None:
        return ""
    for unidad in ("B", "KB", "MB", "GB"):
        if cantidad < 1024 or unidad == "GB":
            return f"{cantidad:.0f} {unidad}" if unidad in ("B", "KB") else f"{cantidad:.1f} {unidad}"
        cantidad /= 1024


def tiempo(segundos, decimas=False):
    """83.4 → «1:23» (o «1:23.4»); 3725 → «1:02:05»."""
    if segundos is None or segundos != segundos:  # None o NaN
        return "--:--"
    segundos = max(0.0, float(segundos))
    if decimas and segundos < 3600:
        m, s = divmod(segundos, 60)
        return f"{int(m)}:{s:04.1f}"
    total = int(segundos + 0.5) if not decimas else int(segundos)
    h, resto = divmod(total, 3600)
    m, s = divmod(resto, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def texto_falta(segundos):
    """«en 45 s», «en 12 min», «en 1 h 05 min»."""
    segundos = max(0, int(segundos))
    if segundos < 60:
        return f"en {segundos} s"
    if segundos < 3600:
        return f"en {segundos // 60} min"
    return f"en {segundos // 3600} h {segundos % 3600 // 60:02d} min"


def texto_db(db):
    if db is None or db <= -90:
        return "-∞ dB"
    return f"{db:+.1f} dB" if abs(db) >= 0.05 else "0.0 dB"


# ── Audio ──

def db_a_lineal(db):
    return 0.0 if db is None or db <= -90 else 10 ** (db / 20)


def lineal_a_db(valor):
    return -120.0 if valor <= 1e-6 else 20 * math.log10(valor)


def fader_a_ganancia(posicion):
    """Fader de 0 a 1 con curva de audio: 0.75 ≈ 0 dB, 1 = +6 dB, 0 = silencio."""
    if posicion <= 0.001:
        return 0.0
    db = 60 * (posicion - 0.75) / 0.75 if posicion <= 0.75 else 6 * (posicion - 0.75) / 0.25
    return db_a_lineal(db)


def fader_a_db(posicion):
    return lineal_a_db(fader_a_ganancia(posicion)) if posicion > 0.001 else None


# ── Fechas ──

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def ahora_iso():
    return datetime.now().isoformat(timespec="seconds")


def fecha_legible(fecha, hora=True):
    if not fecha:
        return ""
    if isinstance(fecha, str):
        try:
            fecha = datetime.fromisoformat(fecha)
        except ValueError:
            return fecha
    texto = f"{fecha.day} {MESES[fecha.month - 1]} {fecha.year}"
    return f"{texto}, {fecha:%H:%M}" if hora else texto


def hace_cuanto(iso):
    """«ahora», «hace 5 min», «hace 3 h», «ayer», «hace 4 días» o la fecha."""
    if not iso:
        return ""
    try:
        fecha = datetime.fromisoformat(iso)
    except ValueError:
        return ""
    segundos = (datetime.now() - fecha).total_seconds()
    if segundos < 60:
        return "ahora"
    if segundos < 3600:
        return f"hace {int(segundos // 60)} min"
    if segundos < 86400:
        return f"hace {int(segundos // 3600)} h"
    dias = int(segundos // 86400)
    if dias == 1:
        return "ayer"
    if dias < 7:
        return f"hace {dias} días"
    return fecha_legible(fecha, hora=False)


def huella_pin(pin):
    """Huella del PIN de bloqueo (no se guarda el PIN en texto)."""
    import hashlib
    pin = (pin or "").strip()
    return hashlib.sha256(f"GlobTune|bloqueo|{pin}".encode("utf-8")).hexdigest() if pin else ""
