"""Control por MIDI: pads, GO, «Detener todo» y volumen general desde un controlador.

Sirve cualquier controlador USB (pads tipo APC/LPD, teclados, pedaleras, Stream Deck con MIDI).
Cada mensaje que «dispara» se convierte en una clave corta:

    N1:60   nota 60 (Do4) pulsada en el canal 1
    CC1:20  control 20 que sube (de menos de 64 a 64 o más) en el canal 1
    PC1:5   cambio de programa 5 en el canal 1

Las acciones continuas (el volumen general) siguen al fader o la perilla en todo su recorrido.
Si el controlador tiene luces, se encienden mientras suena el pad (nota u CC de vuelta al aparato).
Los puertos se vigilan: si el controlador se desconecta y vuelve, se reconecta solo.
"""

import re
import threading
import time

try:
    import mido
    mido.set_backend("mido.backends.rtmidi", load=False)
    DISPONIBLE = True
except Exception:  # sin la librería (por ejemplo en Android): la app funciona igual sin MIDI
    mido = None
    DISPONIBLE = False

TODOS = "*"            # entrada elegida: todos los controladores conectados
ACCIONES = {           # acción → texto
    "go": "GO (siguiente cue)",
    "detener_todo": "Detener todo",
    "pausar_todo": "Pausar todo",
    "banco_anterior": "Banco anterior",
    "banco_siguiente": "Banco siguiente",
    "musica_pausar": "Música: reproducir / pausar",
    "musica_siguiente": "Música: siguiente canción",
    "volumen_general": "Volumen general (fader o perilla)",
}
CONTINUAS = {"volumen_general"}
NOTAS = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
_CLAVE = re.compile(r"^(N|CC|PC)(\d{1,2}):(\d{1,3})$")


def clave(mensaje):
    """(clave, valor 0–127, dispara) de un mensaje MIDI, o None si no interesa (relojes, soltar nota…).

    `dispara` es False para un CC que no cruzó hacia arriba: sirve a las acciones continuas, no a los pads.
    """
    tipo = mensaje.type
    if tipo == "note_on" and mensaje.velocity > 0:
        return f"N{mensaje.channel + 1}:{mensaje.note}", mensaje.velocity, True
    if tipo == "control_change":
        return f"CC{mensaje.channel + 1}:{mensaje.control}", mensaje.value, None  # None: lo decide el borde
    if tipo == "program_change":
        return f"PC{mensaje.channel + 1}:{mensaje.program}", 127, True
    return None


def es_clave(texto):
    return bool(texto) and _CLAVE.match(texto) is not None


def visible(texto):
    """«Nota Do4 · canal 1», «CC 20 · canal 1», «Programa 5 · canal 1»."""
    coincide = _CLAVE.match(texto or "")
    if not coincide:
        return texto or ""
    tipo, canal, numero = coincide.group(1), coincide.group(2), int(coincide.group(3))
    if tipo == "N":
        return f"Nota {NOTAS[numero % 12]}{numero // 12 - 1} · canal {canal}"
    if tipo == "CC":
        return f"CC {numero} · canal {canal}"
    return f"Programa {numero} · canal {canal}"


def corto(texto):
    """Versión mínima para una insignia: «Do4», «CC20», «PC5» (con el canal si no es el 1)."""
    coincide = _CLAVE.match(texto or "")
    if not coincide:
        return ""
    tipo, canal, numero = coincide.group(1), coincide.group(2), int(coincide.group(3))
    base = f"{NOTAS[numero % 12]}{numero // 12 - 1}" if tipo == "N" else f"{tipo}{numero}"
    return base if canal == "1" else f"{base}/{canal}"


def nombre_base(puerto):
    """Windows numera los puertos («APC MINI 0», «APC MINI 1»): sin el número se emparejan entrada y salida."""
    return re.sub(r"\s+\d+$", "", puerto or "").strip()


class ControlMidi:
    def __init__(self, al_mensaje):
        """`al_mensaje(clave, valor, dispara, puerto)` se llama desde el hilo de MIDI."""
        self.al_mensaje = al_mensaje
        self.elegida = ""               # "" = sin MIDI, TODOS o el nombre (sin número) de un controlador
        self.luces = True
        self.entradas = {}              # nombre del puerto → puerto abierto
        self.salidas = {}               # nombre base → puerto de salida (para las luces)
        self.error = None
        self.ultimo = None              # (clave, momento) del último mensaje recibido
        self._cc = {}                   # clave de CC → último valor (para disparar solo al subir)
        self._encendidas = {}           # clave → True/False enviado a las luces
        self._candado = threading.Lock()

    @property
    def conectado(self):
        return bool(self.entradas)

    @staticmethod
    def puertos():
        """Nombres (sin número) de los controladores conectados."""
        if not DISPONIBLE:
            return []
        try:
            return list(dict.fromkeys(nombre_base(p) for p in mido.get_input_names()))
        except Exception:
            return []

    def usar(self, elegida, luces=True):
        self.elegida = elegida or ""
        self.luces = bool(luces)
        self.cerrar()
        return self.vigilar()

    def vigilar(self):
        """Abre los controladores elegidos que aparecieron y suelta los que se fueron.

        Devuelve un mensaje para mostrar si algo cambió («Controlador MIDI conectado: …»).
        """
        if not DISPONIBLE:
            self.error = "MIDI no disponible en este equipo"
            return None
        if not self.elegida:
            if self.entradas:
                self.cerrar()
            return None
        try:
            presentes = mido.get_input_names()
            salidas = mido.get_output_names()
        except Exception as e:
            self.error = f"No se pudo leer los puertos MIDI ({type(e).__name__})"
            return None
        self.error = None
        queridos = [p for p in presentes if self.elegida == TODOS or nombre_base(p) == self.elegida]
        mensajes = []
        with self._candado:
            for nombre in list(self.entradas):
                if nombre not in queridos:
                    self._cerrar_puerto(nombre)
                    mensajes.append(f"Se desconectó el controlador MIDI «{nombre_base(nombre)}»")
            for nombre in queridos:
                if nombre in self.entradas:
                    continue
                try:
                    self.entradas[nombre] = mido.open_input(
                        nombre, callback=lambda m, p=nombre: self._recibir(m, p))
                except Exception as e:
                    self.error = f"No se pudo abrir «{nombre_base(nombre)}»: {e}"
                    continue
                base = nombre_base(nombre)
                salida = next((s for s in salidas if nombre_base(s) == base), None)
                if salida and base not in self.salidas:
                    try:
                        self.salidas[base] = mido.open_output(salida)
                    except Exception:
                        pass  # sin luces, pero los pads funcionan
                mensajes.append(f"Controlador MIDI conectado: «{base}»")
        if queridos and not self.entradas and self.error:
            return self.error
        if self.elegida != TODOS and not queridos and not mensajes:
            self.error = f"«{self.elegida}» no está conectado"
        if mensajes:
            self._encendidas.clear()   # al reconectar, las luces se vuelven a mandar
        return " · ".join(mensajes) or None

    def cerrar(self):
        with self._candado:
            for nombre in list(self.entradas):
                self._cerrar_puerto(nombre)
            for salida in self.salidas.values():
                try:
                    salida.close()
                except Exception:
                    pass
            self.salidas = {}
            self._encendidas.clear()

    def _cerrar_puerto(self, nombre):
        puerto = self.entradas.pop(nombre, None)
        if puerto is not None:
            try:
                puerto.close()
            except Exception:
                pass
        base = nombre_base(nombre)
        if not any(nombre_base(n) == base for n in self.entradas):
            salida = self.salidas.pop(base, None)
            if salida is not None:
                try:
                    salida.close()
                except Exception:
                    pass

    # ── Entrada ──

    def _recibir(self, mensaje, puerto=""):
        resultado = clave(mensaje)
        if resultado is None:
            return
        texto, valor, dispara = resultado
        if dispara is None:  # CC: dispara solo al cruzar hacia arriba (botón que se pulsa o fader que pasa la mitad)
            anterior = self._cc.get(texto, 0)
            self._cc[texto] = valor
            dispara = valor >= 64 > anterior
        self.ultimo = (texto, time.monotonic())
        try:
            self.al_mensaje(texto, valor, dispara, nombre_base(puerto))
        except Exception:
            pass

    def simular(self, mensaje, puerto="Prueba"):
        """Para las pruebas: procesa un mensaje como si viniera del controlador."""
        self._recibir(mensaje, puerto)

    # ── Luces ──

    def encender(self, claves):
        """Deja encendidas las luces de `claves` (pads sonando) y apaga las demás que estaban encendidas."""
        if not self.luces or not self.salidas:
            return
        claves = set(claves)
        cambios = [(c, True) for c in claves if not self._encendidas.get(c)]
        cambios += [(c, False) for c, encendida in self._encendidas.items() if encendida and c not in claves]
        for texto, encendida in cambios:
            mensaje = self._mensaje_luz(texto, encendida)
            if mensaje is None:
                continue
            for salida in list(self.salidas.values()):
                try:
                    salida.send(mensaje)
                except Exception:
                    pass
            self._encendidas[texto] = encendida

    @staticmethod
    def _mensaje_luz(texto, encendida):
        coincide = _CLAVE.match(texto or "")
        if not coincide or not DISPONIBLE:
            return None
        tipo, canal, numero = coincide.group(1), int(coincide.group(2)) - 1, int(coincide.group(3))
        if tipo == "N":
            return mido.Message("note_on", channel=canal, note=numero, velocity=127 if encendida else 0)
        if tipo == "CC":
            return mido.Message("control_change", channel=canal, control=numero, value=127 if encendida else 0)
        return None
