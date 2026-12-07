"""Constantes, rutas y ajustes persistentes de GlobTune."""

import os
import sys

from .utils import guardar_json, leer_json

APP_NOMBRE = "GlobTune"
APP_VERSION = "1.0.0"
AUTOR = "Dev_Dayuuu"
CORREO_CONTACTO = "mmichaeldeyvis@gmail.com"   # errores y sugerencias (Ayuda)
LEMA = "Efectos de sonido para eventos en vivo"

EXTENSION = ".globtune"        # espectáculo (JSON con las rutas de los audios)
EXTENSION_PAQUETE = ".gtpack"  # espectáculo + audios en un solo archivo (ZIP) para llevar a otra PC
FORMATOS_AUDIO = ["wav", "mp3", "ogg", "oga", "opus", "flac", "aif", "aiff", "aifc", "caf", "w64", "rf64"]

# ── Rutas ──

_APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
DATOS_DIR = os.path.join(_APPDATA, APP_NOMBRE)
CONFIG_PATH = os.path.join(DATOS_DIR, "config.json")
ANALISIS_DIR = os.path.join(DATOS_DIR, "analisis")   # formas de onda ya calculadas
DEMO_DIR = os.path.join(DATOS_DIR, "demo")           # sonidos sintetizados de la demostración
# GLOBTUNE_DOCUMENTOS: carpeta aparte para las pruebas (así no escriben en los Documentos de verdad).
DOCUMENTOS_DIR = os.environ.get("GLOBTUNE_DOCUMENTOS") or os.path.join(os.path.expanduser("~"), "Documents",
                                                                     APP_NOMBRE)
ESPECTACULOS_DIR = os.path.join(DOCUMENTOS_DIR, "Espectáculos")
REGISTROS_DIR = os.path.join(DOCUMENTOS_DIR, "Registros")   # qué sonó en cada evento (CSV por día)
DEMO_ESPECTACULO = os.path.join(DEMO_DIR, "Demostración" + EXTENSION)

# Si la app se abrió con un espectáculo («Abrir con» o doble clic en un .globtune).
ARCHIVO_INICIAL = next((a for a in sys.argv[1:] if a.lower().endswith((EXTENSION, EXTENSION_PAQUETE))
                        and os.path.isfile(a)), None)
# Pruebas y capturas: sin tarjeta de sonido (el mezclador corre igual, en silencio).
SIN_AUDIO = os.environ.get("GLOBTUNE_SIN_AUDIO") == "1"

# ── Opciones ──

BUFERES = {  # nombre → (cuadros por bloque, latencia sugerida en segundos)
    "baja": (256, 0.012),
    "normal": (512, 0.03),
    "segura": (1024, 0.08),
}
NOMBRES_BUFER = {"baja": "Baja", "normal": "Normal", "segura": "Segura"}
FRECUENCIAS = {0: "Automática", 44100: "44,1 kHz", 48000: "48 kHz"}
PARES_SALIDA = {1: "Estéreo", 2: "4 canales", 3: "6 canales", 4: "8 canales"}


def nombre_par(par, nombres=None):
    """«1-2 · Sala», «3-4 · Monitores»…"""
    nombres = nombres or DEFECTOS["nombres_salidas"]
    nombre = nombres[par] if 0 <= par < len(nombres) and nombres[par] else ""
    return f"{2 * par + 1}-{2 * par + 2}" + (f" · {nombre}" if nombre else "")
TAMANOS_TEXTO = {"chico": "Chico", "normal": "Normal", "grande": "Grande"}

DEFECTOS = {
    "tema": "Dark",
    "bienvenida_vista": False,  # la introducción de la primera vez ya se mostró
    "ultimo_espectaculo": "",
    "recientes": [],
    # Audio
    "dispositivo": "",        # «API|nombre» de la salida principal; vacío = la predeterminada de Windows
    "preescucha": "",         # salida para escuchar antes (auriculares); vacío = sin pre-escucha separada
    "respaldo": "",           # si la principal se desconecta en pleno show: esta (vacío = la predeterminada)
    "cambio_automatico": True,  # pasar sola a la salida de respaldo
    "frecuencia": 0,          # 0 = la del dispositivo
    "bufer": "normal",
    "exclusivo": False,       # WASAPI exclusivo: menos latencia, pero Windows no puede usar esa salida a la vez
    "limitador": True,
    "fader_master": 0.75,     # 0 dB
    "fade_detener_todo": 1.5,
    "atenuacion_db": 12.0,    # cuánto baja la música de fondo mientras suena un anuncio
    "memoria_max_s": 45,      # sonidos de hasta esta duración se cargan completos en memoria
    "pares_salida": 1,        # pares de canales de la salida principal (1 = estéreo, 4 = ocho canales)
    "nombres_salidas": ["Sala", "Monitores", "Lobby", "Extra"],  # nombre de cada par (1-2, 3-4…)
    "objetivo_lufs": -16.0,   # sonoridad de referencia al igualar volúmenes
    # Botonera
    "mostrar_atajos": True,
    "panel_bancos": False,    # faders de banco desplegados en el panel en vivo
    "mostrar_tiempo": True,
    "tiempo_restante": True,  # en los pads: tiempo que falta (True) o transcurrido (False)
    "tamano_texto": "normal",
    "modo_edicion": False,
    # Sonidos nuevos
    "fade_entrada_defecto": 0.0,
    "fade_salida_defecto": 0.0,
    "modo_defecto": "reiniciar",
    # General
    "atajos_globales": False,  # atajos aunque la ventana no esté activa (por ejemplo, durante una presentación)
    "confirmar_salida": True,
    "ventana": {},
    # Control externo
    "midi_entrada": "",       # controlador MIDI: "" ninguno, "*" todos los conectados o su nombre
    "midi_luces": True,       # encender las luces del controlador mientras suena el pad
    "midi_acciones": {},      # acción (go, detener_todo…) → clave MIDI («N1:60», «CC1:7»)
    "remoto": False,          # control remoto desde el celular por la red local
    "remoto_pin": "",
    # Show
    "registro": True,         # anotar en Documentos/GlobTune/Registros lo que suena
    "bloqueado": False,       # el show quedó bloqueado (si la PC se reinicia, vuelve a abrir bloqueado)
    "pin_bloqueo": "",        # huella del PIN para desbloquear (vacío = sin PIN)
}


class Ajustes:
    """Preferencias del usuario guardadas en config.json."""

    def __init__(self, ruta=None):
        self.ruta = ruta or CONFIG_PATH
        self._datos = {**DEFECTOS, **leer_json(self.ruta, {})}

    def __getitem__(self, clave):
        valor = self._datos.get(clave)
        return DEFECTOS.get(clave) if valor is None else valor

    def actualizar(self, **cambios):
        self._datos.update(cambios)
        try:
            guardar_json(self.ruta, self._datos)
        except OSError:
            pass

    def agregar_reciente(self, ruta):
        recientes = [r for r in self["recientes"] if os.path.normcase(r) != os.path.normcase(ruta)]
        self.actualizar(recientes=[ruta, *recientes][:12], ultimo_espectaculo=ruta)

    def quitar_reciente(self, ruta):
        self.actualizar(recientes=[r for r in self["recientes"] if os.path.normcase(r) != os.path.normcase(ruta)])


def versiones():
    """Versiones de los componentes que hacen funcionar la app."""
    resultado = {}
    try:
        import numpy
        resultado["numpy"] = numpy.__version__
    except ImportError:
        resultado["numpy"] = "no disponible"
    try:
        import sounddevice
        resultado["sounddevice"] = sounddevice.__version__
        resultado["PortAudio"] = sounddevice.get_portaudio_version()[1].split(",")[0].replace("PortAudio ", "")
    except (ImportError, OSError):
        resultado["sounddevice"] = resultado["PortAudio"] = "no disponible"
    try:
        import soundfile
        resultado["soundfile"] = soundfile.__version__
        resultado["libsndfile"] = soundfile.__libsndfile_version__
    except (ImportError, OSError):
        resultado["soundfile"] = resultado["libsndfile"] = "no disponible"
    try:
        import soxr
        resultado["soxr"] = soxr.__version__
    except ImportError:
        resultado["soxr"] = "no disponible"
    from importlib import metadata
    for paquete, clave in (("mido", "mido"), ("python-rtmidi", "rtmidi"), ("segno", "segno")):
        try:
            resultado[clave] = metadata.version(paquete)
        except metadata.PackageNotFoundError:
            resultado[clave] = "no disponible"
    resultado["mido"] = f"{resultado['mido']} · rtmidi {resultado['rtmidi']}"
    return resultado
