"""Atajos de teclado: nombres comunes para Flet y pynput, teclas reservadas y atajos globales.

Un atajo se guarda como texto: «F1», «Q», «Ctrl+3», «Shift+Numpad 1». Los atajos globales
(pynput) funcionan aunque la ventana de GlobTune no esté activa, por ejemplo mientras se
proyecta una presentación.
"""

import threading
import time

MODIFICADORES = ("Ctrl", "Alt", "Shift", "Win")
TECLAS_MODIFICADORAS = {
    "Shift", "Shift Left", "Shift Right", "Control", "Control Left", "Control Right", "Alt", "Alt Left",
    "Alt Right", "Alt Graph", "AltGraph", "Meta", "Meta Left", "Meta Right", "Caps Lock", "Num Lock", "Fn",
    "Scroll Lock", "Context Menu",
}
RESERVADOS = {
    "Escape": "Detener todo (con fundido)",
    "Shift+Escape": "Cortar todo al instante",
    "Space": "GO: siguiente cue de la secuencia",
    "Ctrl+P": "Pausar o reanudar todo",
    "F11": "Pantalla completa",
    "Ctrl+E": "Modo edición",
    "Page Up": "Banco anterior",
    "Page Down": "Banco siguiente",
    **{f"Ctrl+{n}": f"Ir al banco {n}" for n in range(1, 10)},
    "Ctrl+Z": "Deshacer",
    "Ctrl+Y": "Rehacer",
    "Ctrl+Shift+Z": "Rehacer",
    "Ctrl+L": "Bloquear o desbloquear el show",
}
# Teclas que se ignoran si llegan repetidas así de rápido (tecla mantenida apretada).
ANTIRREBOTE = 0.14


def normalizar(tecla, ctrl=False, alt=False, shift=False, meta=False):
    """Texto del atajo o None si es solo una tecla modificadora."""
    if not tecla:
        return None
    tecla = str(tecla)
    if tecla in TECLAS_MODIFICADORAS:
        return None
    if tecla in (" ", "Spacebar"):
        tecla = "Space"
    elif tecla in ("Esc",):
        tecla = "Escape"
    elif len(tecla) == 1:
        tecla = tecla.upper()
    mods = [m for m, activo in zip(MODIFICADORES, (ctrl, alt, shift, meta)) if activo]
    return "+".join(mods + [tecla])


def desde_evento(evento):
    """ft.KeyboardEvent → atajo."""
    return normalizar(evento.key, evento.ctrl, evento.alt, evento.shift, evento.meta)


def visible(atajo):
    """Texto corto para las etiquetas de los pads."""
    if not atajo:
        return ""
    return (atajo.replace("Numpad ", "Num ").replace("Arrow ", "").replace("Space", "Espacio")
            .replace("Page Up", "RePág").replace("Page Down", "AvPág").replace("Escape", "Esc"))


def es_reservado(atajo):
    return atajo in RESERVADOS


class Antirrebote:
    """Descarta las repeticiones automáticas de una tecla mantenida apretada."""

    def __init__(self):
        self._ultimo = {}

    def aceptar(self, atajo):
        ahora = time.monotonic()
        anterior = self._ultimo.get(atajo, 0.0)
        self._ultimo[atajo] = ahora
        return ahora - anterior > ANTIRREBOTE


# ── Atajos globales ──

def _nombre_pynput(tecla, keyboard):
    Key = keyboard.Key
    especiales = {
        Key.space: "Space", Key.esc: "Escape", Key.enter: "Enter", Key.tab: "Tab", Key.backspace: "Backspace",
        Key.delete: "Delete", Key.insert: "Insert", Key.home: "Home", Key.end: "End", Key.page_up: "Page Up",
        Key.page_down: "Page Down", Key.up: "Arrow Up", Key.down: "Arrow Down", Key.left: "Arrow Left",
        Key.right: "Arrow Right",
    }
    for n in range(1, 21):
        clave = getattr(Key, f"f{n}", None)
        if clave is not None:
            especiales[clave] = f"F{n}"
    if tecla in especiales:
        return especiales[tecla]
    vk = getattr(tecla, "vk", None)
    if vk is not None:
        if 65 <= vk <= 90 or 48 <= vk <= 57:
            return chr(vk)
        if 96 <= vk <= 105:
            return f"Numpad {vk - 96}"
        numpad = {106: "Numpad Multiply", 107: "Numpad Add", 109: "Numpad Subtract", 110: "Numpad Decimal",
                  111: "Numpad Divide"}
        if vk in numpad:
            return numpad[vk]
    caracter = getattr(tecla, "char", None)
    if caracter and caracter.isprintable():
        return caracter.upper()
    return None


class AtajosGlobales:
    """Escucha el teclado de todo Windows (pynput) y llama a `al_atajo(atajo)` desde su propio hilo."""

    def __init__(self, al_atajo):
        self.al_atajo = al_atajo
        self._oyente = None
        self._modificadores = set()
        self._apretadas = set()
        self._candado = threading.Lock()

    @property
    def activo(self):
        return self._oyente is not None and self._oyente.is_alive()

    def iniciar(self):
        """Devuelve None si arrancó, o el motivo por el que no se pudo."""
        if self.activo:
            return None
        try:
            from pynput import keyboard
        except Exception as e:
            return f"No se pudo cargar pynput ({type(e).__name__})"
        self._keyboard = keyboard
        Key = keyboard.Key
        self._mapa_mods = {
            Key.ctrl: "Ctrl", Key.ctrl_l: "Ctrl", Key.ctrl_r: "Ctrl", Key.alt: "Alt", Key.alt_l: "Alt",
            Key.alt_r: "Alt", Key.alt_gr: "Alt", Key.shift: "Shift", Key.shift_l: "Shift", Key.shift_r: "Shift",
            Key.cmd: "Win", Key.cmd_l: "Win", Key.cmd_r: "Win",
        }
        try:
            self._oyente = keyboard.Listener(on_press=self._apretar, on_release=self._soltar)
            self._oyente.daemon = True
            self._oyente.start()
        except Exception as e:
            self._oyente = None
            return f"Windows no permitió escuchar el teclado ({type(e).__name__})"
        return None

    def detener(self):
        oyente, self._oyente = self._oyente, None
        if oyente is not None:
            try:
                oyente.stop()
            except Exception:
                pass
        self._modificadores.clear()
        self._apretadas.clear()

    def _apretar(self, tecla):
        try:
            modificador = self._mapa_mods.get(tecla)
            if modificador:
                self._modificadores.add(modificador)
                return
            nombre = _nombre_pynput(tecla, self._keyboard)
            if not nombre:
                return
            with self._candado:
                if nombre in self._apretadas:  # repetición automática
                    return
                self._apretadas.add(nombre)
            mods = [m for m in MODIFICADORES if m in self._modificadores]
            self.al_atajo("+".join(mods + [nombre]))
        except Exception:
            pass

    def _soltar(self, tecla):
        try:
            modificador = self._mapa_mods.get(tecla)
            if modificador:
                self._modificadores.discard(modificador)
                return
            nombre = _nombre_pynput(tecla, self._keyboard)
            with self._candado:
                self._apretadas.discard(nombre)
        except Exception:
            pass
