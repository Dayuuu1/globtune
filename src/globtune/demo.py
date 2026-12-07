"""Espectáculo de demostración: efectos sintetizados con numpy (sin audios de terceros).

Se crea la primera vez que se abre GlobTune en %APPDATA%/GlobTune/demo, con tres bancos
(Evento, Concurso y Técnico), una secuencia de ejemplo y una lista de música de fondo.
"""

import os

import numpy as np
import soundfile as sf

from . import config
from .espectaculo import Espectaculo
from .utils import leer_json

SR = 44100
_rng = np.random.default_rng(2026)


# ── Bloques básicos ──

def _t(segundos):
    return np.arange(int(segundos * SR)) / SR


def _ruido(n):
    return _rng.standard_normal(n)


def _filtro(x, bajo=None, alto=None, suave=1.4):
    """Filtro pasa banda en el dominio de la frecuencia (para síntesis fuera de tiempo real)."""
    espectro = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    mascara = np.ones_like(f)
    if bajo:
        mascara *= 1 / (1 + (bajo / np.maximum(f, 1e-3)) ** (2 * suave))
    if alto:
        mascara *= 1 / (1 + (f / alto) ** (2 * suave))
    return np.fft.irfft(espectro * mascara, len(x))


def _convolucion(a, b):
    n = len(a) + len(b) - 1
    tam = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(a, tam) * np.fft.rfft(b, tam), tam)[:n]


def _envolvente(n, ataque=0.005, liberacion=0.05):
    env = np.ones(n)
    a, r = min(n, int(ataque * SR)), min(n, int(liberacion * SR))
    if a:
        env[:a] = np.linspace(0, 1, a)
    if r:
        env[-r:] *= np.linspace(1, 0, r)
    return env


def _campanita(frecuencia, segundos, caida=1.2, brillo=1.0):
    t = _t(segundos)
    parciales = [(1.0, 1.0), (2.0, 0.35 * brillo), (3.01, 0.12 * brillo), (4.2, 0.06 * brillo), (5.4, 0.03)]
    tono = sum(amp * np.sin(2 * np.pi * frecuencia * k * t) * np.exp(-t * k / caida) for k, amp in parciales)
    return tono * _envolvente(len(t), 0.004, 0.02)


def _diente(frecuencia, t, armonicos=18):
    """Onda de sierra limitada en banda (suena a metal/cuerda sin aliasing)."""
    if np.isscalar(frecuencia):
        fase = 2 * np.pi * frecuencia * t
    else:
        fase = 2 * np.pi * np.cumsum(frecuencia) / SR
    return sum(np.sin(k * fase) / k for k in range(1, armonicos + 1)) * 0.6


def _mezclar(longitud, *partes):
    salida = np.zeros(longitud)
    for inicio, senal in partes:
        a = int(inicio * SR)
        b = min(longitud, a + len(senal))
        if b > a:
            salida[a:b] += senal[:b - a]
    return salida


def _estereo(izq, der=None):
    der = izq if der is None else der
    return np.stack([izq, der], axis=1)


def _normalizar(x, pico_db=-1.0):
    pico = np.abs(x).max()
    return x * (10 ** (pico_db / 20) / pico) if pico > 0 else x


# ── Efectos ──

def aplausos(segundos=6.0, personas=28):
    n = int(segundos * SR)
    golpe = np.exp(-np.arange(int(0.03 * SR)) / (0.006 * SR))
    canales = []
    for _ in range(2):
        impulsos = np.zeros(n)
        for _ in range(personas):
            ritmo = _rng.uniform(3.5, 6.0)
            t = _rng.uniform(0, 0.25)
            while t < segundos:
                indice = int(t * SR)
                if indice < n:
                    impulsos[indice] += _rng.uniform(0.4, 1.0)
                t += (1 / ritmo) * _rng.uniform(0.85, 1.15)
        envolvente = _convolucion(impulsos, golpe)[:n]
        ruido = _filtro(_ruido(n), 700, 7000)
        canales.append(ruido * envolvente)
    forma = np.minimum(1, _t(segundos) / 0.35) * np.clip((segundos - _t(segundos)) / 2.2, 0, 1) ** 1.5
    return _normalizar(_estereo(canales[0] * forma, canales[1] * forma), -2)


def platillo(segundos=4.0):
    t = _t(segundos)
    ruido = _filtro(_ruido(len(t)), 3500, 16000)
    metal = sum(np.sin(2 * np.pi * f * t + _rng.uniform(0, 6)) for f in _rng.uniform(3000, 9000, 14)) * 0.08
    caida = np.exp(-t / 0.9) * 0.85 + np.exp(-t / 0.08) * 0.6
    golpe = (ruido + metal) * caida * _envolvente(len(t), 0.002, 0.3)
    return _normalizar(_estereo(golpe, np.roll(golpe, 37)), -2)


def redoble(segundos=3.2):
    n = int(segundos * SR)
    pista = np.zeros(n)
    t = 0.0
    while t < segundos - 0.05:
        largo = int(0.09 * SR)
        tt = np.arange(largo) / SR
        intensidad = 0.25 + 0.75 * (t / segundos) ** 1.6
        golpe = (_filtro(_ruido(largo), 180, 9000) * np.exp(-tt / 0.035)
                 + 0.5 * np.sin(2 * np.pi * 190 * tt) * np.exp(-tt / 0.03))
        a = int(t * SR)
        pista[a:a + largo] += golpe[:n - a] * intensidad * _rng.uniform(0.8, 1.0)
        t += 1 / 26 * _rng.uniform(0.9, 1.1)
    final = platillo(3.0)[:, 0]
    total = n + len(final)
    mezcla = _mezclar(total, (0, pista), (segundos, final * 0.9))
    return _normalizar(_estereo(mezcla, np.roll(mezcla, 23)), -1.5)


def campana(segundos=3.4):
    notas = [(0.0, 880.0), (0.42, 698.46), (0.84, 523.25)]
    total = int(segundos * SR)
    mezcla = _mezclar(total, *[(inicio, _campanita(f, segundos - inicio, 1.1)) for inicio, f in notas])
    return _normalizar(_estereo(mezcla), -3)


def correcto():
    notas = [523.25, 659.25, 783.99, 1046.5]
    partes = [(i * 0.085, _campanita(f, 0.9, 0.35, 0.6)) for i, f in enumerate(notas)]
    mezcla = _mezclar(int(1.3 * SR), *partes)
    return _normalizar(_estereo(mezcla), -2)


def incorrecto(segundos=0.95):
    t = _t(segundos)
    sierra = _diente(130.0, t) + _diente(137.0, t) * 0.8
    tono = _filtro(sierra, 60, 2200) * _envolvente(len(t), 0.01, 0.06)
    return _normalizar(_estereo(tono), -2)


def trombon_triste():
    notas = [(293.66, 0.48), (277.18, 0.48), (261.63, 0.48), (246.94, 1.5)]
    partes = []
    inicio = 0.0
    for i, (f, dur) in enumerate(notas):
        t = _t(dur)
        vibrato = f * (1 + (0.025 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.3) if i == 3 else 0))
        frecuencia = vibrato if i == 3 else np.full(len(t), f) * (1 - 0.01 * t)
        nota = _filtro(_diente(frecuencia, t, 14), 80, 1800) * _envolvente(len(t), 0.04, 0.12)
        partes.append((inicio, nota))
        inicio += dur
    mezcla = _mezclar(int((inicio + 0.1) * SR), *partes)
    return _normalizar(_estereo(mezcla), -2)


def cuenta_regresiva():
    pitido = lambda f, d: np.sin(2 * np.pi * f * _t(d)) * _envolvente(int(d * SR), 0.004, 0.02)  # noqa: E731
    partes = [(i, pitido(1000, 0.16)) for i in range(3)] + [(3.0, pitido(1500, 0.9))]
    return _normalizar(_estereo(_mezclar(int(4.1 * SR), *partes)), -4)


def tono_prueba(frecuencia=1000.0, segundos=6.0, nivel_db=-12.0):
    t = _t(segundos)
    tono = np.sin(2 * np.pi * frecuencia * t) * _envolvente(len(t), 0.01, 0.01)
    return _estereo(tono * 10 ** (nivel_db / 20))


def ruido_rosa(segundos=8.0, nivel_db=-18.0):
    n = int(segundos * SR)
    espectro = np.fft.rfft(_ruido(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    espectro /= np.sqrt(np.maximum(f, 20))
    rosa = np.fft.irfft(espectro, n)
    rosa *= 10 ** (nivel_db / 20) / np.sqrt(np.mean(rosa ** 2))
    return _estereo(rosa * _envolvente(n, 0.02, 0.02), np.roll(rosa, SR // 3) * _envolvente(n, 0.02, 0.02))


def suspenso(segundos=7.0):
    t = _t(segundos)
    tremolo = 0.6 + 0.4 * np.sin(2 * np.pi * 6 * t)
    grave = (np.sin(2 * np.pi * 55 * t) + 0.6 * np.sin(2 * np.pi * 82.4 * t) + 0.3 * np.sin(2 * np.pi * 110 * t))
    subida = np.sin(2 * np.pi * np.cumsum(380 + 420 * (t / segundos) ** 2) / SR) * 0.25
    cuerdas = _filtro(_diente(np.full(len(t), 220.0) * (1 + 0.003 * np.sin(2 * np.pi * 4.8 * t)), t, 12),
                      100, 3000) * 0.2
    crecer = (t / segundos) ** 1.3
    mezcla = (grave * 0.5 * tremolo + subida * crecer + cuerdas * crecer) * _envolvente(len(t), 0.8, 0.05)
    return _normalizar(_estereo(mezcla, np.roll(mezcla, 61)), -2)


def fanfarria():
    def metal(frecuencias, dur):
        t = _t(dur)
        sonido = sum(_diente(f * (1 + 0.002 * np.sin(2 * np.pi * 5 * t)), t, 16) for f in frecuencias)
        return _filtro(sonido, 90, 3800) * _envolvente(len(t), 0.03, 0.25)
    partes = [(0.0, metal([392.0], 0.16)), (0.18, metal([392.0], 0.16)), (0.36, metal([392.0], 0.16)),
              (0.54, metal([523.25, 659.25, 783.99, 1046.5], 1.9))]
    mezcla = _mezclar(int(2.6 * SR), *partes)
    return _normalizar(_estereo(mezcla, np.roll(mezcla, 41)), -1.5)


def grillos(segundos=7.0):
    n = int(segundos * SR)

    def grillo(frecuencia, desfase):
        pista = np.zeros(n)
        t = desfase
        while t < segundos - 0.3:
            for k in range(3):
                largo = int(0.022 * SR)
                tt = np.arange(largo) / SR
                pulso = np.sin(2 * np.pi * frecuencia * tt) * np.sin(np.pi * tt / tt[-1])
                a = int((t + k * 0.045) * SR)
                pista[a:a + largo] += pulso[:n - a]
            t += _rng.uniform(0.75, 1.0)
        return pista
    fondo = _filtro(_ruido(n), 200, 1200) * 0.01
    izq = grillo(4600, 0.1) + 0.35 * grillo(4300, 0.5) + fondo
    der = 0.35 * grillo(4600, 0.1) + grillo(4300, 0.5) + fondo
    return _normalizar(_estereo(izq, der) * _envolvente(n, 0.3, 0.6)[:, None], -6)


def whoosh(segundos=1.6):
    n = int(segundos * SR)
    t = _t(segundos)
    ruido = _ruido(n)
    salida = np.zeros(n)
    bandas = np.geomspace(250, 9000, 14)
    for i, f in enumerate(bandas):
        centro = 0.25 + 0.5 * i / (len(bandas) - 1)
        envolvente = np.exp(-((t / segundos - centro) ** 2) / 0.02)
        salida += _filtro(ruido, f * 0.8, f * 1.25, 2) * envolvente
    paneo = np.clip(t / segundos, 0, 1)
    return _normalizar(_estereo(salida * (1 - paneo), salida * paneo), -2)


def musica_fondo(compases=12, bpm=96, semitonos=0, orden=(0, 1, 2, 3)):
    """Bucle tranquilo (Do - La menor - Fa - Sol) que empalma sin cortes."""
    acorde_seg = 4 * 60 / bpm
    factor = 2 ** (semitonos / 12)
    acordes = [[261.63, 329.63, 392.0], [220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [196.0, 246.94, 293.66]]
    bajos = [65.41, 55.0, 43.65, 49.0]
    acordes = [[f * factor for f in acordes[i]] for i in orden]
    bajos = [bajos[i] * factor for i in orden]
    largo = compases * acorde_seg
    cola = 2.0
    n = int((largo + cola) * SR)
    izq = np.zeros(n)
    der = np.zeros(n)
    for c in range(compases):
        acorde = acordes[c % 4]
        inicio = c * acorde_seg
        t = _t(acorde_seg + cola)
        env = np.minimum(1, t / 0.6) * np.exp(-np.maximum(0, t - acorde_seg) / 0.5)
        colchon = sum(np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.003 * t)
                      + 0.2 * np.sin(2 * np.pi * f * 2 * t) for f in acorde) * env * 0.08
        bajo = np.sin(2 * np.pi * bajos[c % 4] * t) * env * 0.22
        a = int(inicio * SR)
        izq[a:a + len(t)] += (colchon + bajo)[:n - a]
        der[a:a + len(t)] += (colchon * 0.9 + bajo)[:n - a]
        for k in range(8):  # arpegio en corcheas
            f = acorde[[0, 1, 2, 1, 0, 2, 1, 2][k]] * 2
            nota = _campanita(f, 0.9, 0.5, 0.4) * 0.11
            b = a + int(k * acorde_seg / 8 * SR)
            destino = izq if k % 2 == 0 else der
            destino[b:b + len(nota)] += nota[:n - b] * 1.0
            (der if k % 2 == 0 else izq)[b:b + len(nota)] += nota[:n - b] * 0.45
    total = int(largo * SR)
    sobrante = n - total
    izq[:sobrante] += izq[total:]
    der[:sobrante] += der[total:]
    return _normalizar(_estereo(izq[:total], der[:total]), -4)


def cancion_coctel():
    return musica_fondo(compases=10, bpm=104, semitonos=2, orden=(2, 3, 0, 1))


def cancion_cena():
    return musica_fondo(compases=10, bpm=84, semitonos=-3, orden=(1, 2, 3, 0))


# ── Espectáculo ──

SONIDOS = [  # archivo, función, nombre, banco, posición, ajustes del pad
    ("aplausos.wav", aplausos, "Aplausos", 0, 0, {"color": "amarillo", "atajo": "Q", "modo": "superponer",
                                                 "fade_salida": 0.8}),
    ("fanfarria.wav", fanfarria, "Fanfarria", 0, 1, {"color": "naranja", "atajo": "W"}),
    ("redoble.wav", redoble, "Redoble y platillo", 0, 2, {"color": "rojo", "atajo": "E"}),
    ("platillo.wav", platillo, "Platillo", 0, 3, {"color": "rosa", "atajo": "R"}),
    ("campana.wav", campana, "Campana de anuncio", 0, 4, {"color": "cian", "atajo": "A", "atenua": True,
                                                          "notas": "Baja la música mientras suena"}),
    ("whoosh.wav", whoosh, "Transición (whoosh)", 0, 5, {"color": "azul", "atajo": "S"}),
    ("suspenso.wav", suspenso, "Suspenso", 0, 6, {"color": "indigo", "atajo": "D", "modo": "alternar",
                                                  "fade_salida": 1.0}),
    ("grillos.wav", grillos, "Grillos (silencio incómodo)", 0, 7, {"color": "lima", "atajo": "F",
                                                                   "modo": "alternar", "fade_salida": 0.8}),
    ("musica_fondo.wav", musica_fondo, "Música de fondo", 0, 8, {
        "color": "violeta", "atajo": "M", "modo": "alternar", "bucle": True, "musica": True, "grupo": 1,
        "fade_entrada": 2.0, "fade_salida": 2.5, "ganancia_db": -4.0,
        "notas": "Bucle continuo. Baja sola cuando suena un anuncio."}),
    ("correcto.wav", correcto, "Respuesta correcta", 1, 0, {"color": "verde", "atajo": "1"}),
    ("incorrecto.wav", incorrecto, "Respuesta incorrecta", 1, 1, {"color": "rojo", "atajo": "2"}),
    ("trombon.wav", trombon_triste, "Trombón triste", 1, 2, {"color": "naranja", "atajo": "3"}),
    ("cuenta_regresiva.wav", cuenta_regresiva, "Cuenta regresiva", 1, 3, {"color": "amarillo", "atajo": "4"}),
    ("tono_1khz.wav", tono_prueba, "Tono de prueba 1 kHz", 2, 0, {
        "color": "gris", "modo": "alternar", "bucle": True, "notas": "-12 dBFS para ajustar la consola"}),
    ("ruido_rosa.wav", ruido_rosa, "Ruido rosa", 2, 1, {"color": "rosa", "modo": "alternar", "bucle": True,
                                                        "notas": "Para ecualizar la sala"}),
    ("tono_1khz.wav", None, "Canal izquierdo", 2, 2, {"color": "azul", "modo": "alternar", "bucle": True,
                                                      "pan": -1.0}),
    ("tono_1khz.wav", None, "Canal derecho", 2, 3, {"color": "rojo", "modo": "alternar", "bucle": True,
                                                    "pan": 1.0}),
]
LISTAS = [  # nombre, [(archivo, función, título)], ajustes
    ("Cóctel", [("cancion_coctel.wav", cancion_coctel, "Atardecer en Re"),
                ("musica_fondo.wav", None, "Bucle en Do"),
                ("cancion_cena.wav", cancion_cena, "Cena en La")], {"fundido": 4.0, "ganancia_db": -4.0}),
]
BANCOS = [("Evento", 5, 2), ("Concurso", 4, 2), ("Técnico", 4, 2)]
SECUENCIA = [  # nombre del sonido, tipo, continuar, espera, nota
    ("Música de fondo", "sonido", "manual", 0, "Ingreso del público"),
    ("Campana de anuncio", "sonido", "manual", 0, "Bienvenida: la música baja sola"),
    ("Redoble y platillo", "sonido", "manual", 0, "Presentación del invitado"),
    ("Aplausos", "sonido", "al_terminar", 0, "Sale solo al terminar el redoble"),
    ("Fanfarria", "sonido", "con_anterior", 0.4, "Junto con los aplausos"),
    (None, "detener_todo", "manual", 0, "Cierre: todo se apaga con fundido"),
]


def crear(forzar=False):
    """Genera los audios y el espectáculo de demostración. Devuelve la ruta del .globtune."""
    ruta = config.DEMO_ESPECTACULO
    carpeta_audio = os.path.join(config.DEMO_DIR, "audio")
    if os.path.isfile(ruta) and not forzar:
        _agregar_listas_faltantes(ruta, carpeta_audio)
        return ruta
    os.makedirs(carpeta_audio, exist_ok=True)
    archivos = [(a, f) for a, f, *_ in SONIDOS] + [(a, f) for _, pistas, _ in LISTAS for a, f, _ in pistas]
    for archivo, funcion in archivos:
        destino = os.path.join(carpeta_audio, archivo)
        if funcion is not None and (forzar or not os.path.isfile(destino)):
            sf.write(destino, funcion().astype(np.float32), SR, subtype="PCM_16")
    espectaculo = Espectaculo(ruta, {"nombre": "Demostración", "bancos": [
        {"nombre": nombre, "columnas": columnas, "filas": filas} for nombre, columnas, filas in BANCOS]})
    ids = {}
    for archivo, _, nombre, banco, pos, ajustes in SONIDOS:
        sonido = espectaculo.agregar_sonido(banco, os.path.join(carpeta_audio, archivo), pos, nombre=nombre,
                                            **ajustes)
        ids[nombre] = sonido["id"]
    for nombre, tipo, continuar, espera, nota in SECUENCIA:
        espectaculo.agregar_cue(tipo=tipo, sonido=ids.get(nombre), continuar=continuar, espera=espera, nota=nota)
    _crear_listas(espectaculo, carpeta_audio)
    espectaculo.notas = "Espectáculo de ejemplo con efectos sintetizados por GlobTune."
    espectaculo.guardar()
    return ruta


def _crear_listas(espectaculo, carpeta_audio):
    for nombre, pistas, ajustes in LISTAS:
        for archivo, funcion, _ in pistas:
            destino = os.path.join(carpeta_audio, archivo)
            if funcion is not None and not os.path.isfile(destino):
                sf.write(destino, funcion().astype(np.float32), SR, subtype="PCM_16")
        lista = espectaculo.agregar_lista(nombre)
        espectaculo.agregar_pistas(lista["id"], [os.path.join(carpeta_audio, a) for a, _, _ in pistas])
        for pista, (_, _, titulo) in zip(lista["pistas"], pistas):
            pista["nombre"] = titulo
        espectaculo.actualizar_lista(lista["id"], **ajustes)


def _agregar_listas_faltantes(ruta, carpeta_audio):
    """Demostraciones creadas antes de las listas de música: se les agrega la de ejemplo (una sola vez)."""
    datos = leer_json(ruta, {})
    if not datos or "listas" in datos:
        return
    try:
        espectaculo = Espectaculo.cargar(ruta)
        _crear_listas(espectaculo, carpeta_audio)
        espectaculo.guardar()
    except Exception:
        pass  # la demostración sigue sirviendo sin la lista
