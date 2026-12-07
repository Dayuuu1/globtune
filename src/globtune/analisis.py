"""Lectura de archivos de audio: datos técnicos, forma de onda, decodificación y caché en memoria.

Todo pasa a estéreo float32 a la frecuencia del mezclador (soxr para cambiar de frecuencia).
La forma de onda y los picos de cada archivo se guardan en %APPDATA%/GlobTune/analisis para
que el editor la muestre al instante la próxima vez.
"""

import collections
import hashlib
import os
import threading

import numpy as np
import soundfile as sf

from . import config
from .utils import guardar_json, leer_json, lineal_a_db

try:
    import soxr
except ImportError:  # sin soxr se usa interpolación lineal (suena peor, pero funciona)
    soxr = None

PUNTOS_ONDA = 720
VERSION_ANALISIS = 3   # sube cuando cambia lo que se guarda (3: sonoridad en LUFS)
BLOQUE_LECTURA = 65536


class ArchivoNoValido(Exception):
    """El archivo no existe o no es un audio que se pueda leer."""


# ── Conversión ──

def a_estereo(datos):
    """(n, canales) → (n, 2) float32. Mono se duplica; más de dos canales se mezclan en dos."""
    if datos.ndim == 1:
        datos = datos[:, None]
    canales = datos.shape[1]
    if canales == 2:
        resultado = datos
    elif canales == 1:
        resultado = np.repeat(datos, 2, axis=1)
    else:
        izquierda = datos[:, 0::2].mean(axis=1)
        derecha = datos[:, 1::2].mean(axis=1)
        resultado = np.stack([izquierda, derecha], axis=1)
    return np.ascontiguousarray(resultado, dtype=np.float32)


def resamplear(datos, origen, destino):
    if origen == destino or len(datos) == 0:
        return datos
    if soxr is not None:
        return np.ascontiguousarray(soxr.resample(datos, origen, destino, quality="HQ"), dtype=np.float32)
    n = int(round(len(datos) * destino / origen))
    x = np.linspace(0, len(datos) - 1, n)
    return np.stack([np.interp(x, np.arange(len(datos)), datos[:, c]) for c in range(2)], axis=1).astype(np.float32)


class Resampleador:
    """Cambio de frecuencia por bloques (lectura desde disco) sin cortes entre bloques."""

    def __init__(self, origen, destino):
        self.activo = origen != destino
        self.origen, self.destino = origen, destino
        self._flujo = soxr.ResampleStream(origen, destino, 2, dtype="float32", quality="HQ") \
            if self.activo and soxr is not None else None

    def procesar(self, bloque, ultimo=False):
        if not self.activo:
            return bloque
        if self._flujo is not None:
            return np.ascontiguousarray(self._flujo.resample_chunk(bloque, last=ultimo), dtype=np.float32)
        return resamplear(bloque, self.origen, self.destino)


# ── Datos técnicos ──

def info(ruta):
    """Duración, frecuencia, canales y formato sin decodificar el archivo."""
    if not ruta or not os.path.isfile(ruta):
        raise ArchivoNoValido("El archivo no existe")
    try:
        datos = sf.info(ruta)
    except Exception as e:
        raise ArchivoNoValido(f"No es un audio que GlobTune pueda leer ({type(e).__name__})") from e
    return {
        "duracion": float(datos.frames / datos.samplerate) if datos.samplerate else 0.0,
        "cuadros": int(datos.frames),
        "frecuencia": int(datos.samplerate),
        "canales": int(datos.channels),
        "formato": datos.format,
        "subtipo": datos.subtype_info or datos.subtype,
        "tamano": os.path.getsize(ruta),
    }


class Sonoridad:
    """Sonoridad integrada (LUFS) según ITU-R BS.1770-4, midiendo lo que suena (estéreo).

    El filtro K se aplica en frecuencia sobre tramos de 100 ms (FFT y su respuesta exacta): para
    igualar volúmenes entre sonidos la diferencia con el filtro en el tiempo es de décimas de dB.
    Los bloques de 400 ms se solapan 75 % y pasan por las dos compuertas (-70 LUFS y -10 LU).
    """

    def __init__(self, frecuencia):
        self.sr = int(frecuencia)
        self.tramo = max(1, self.sr // 10)
        self._pendiente = np.zeros((0, 2), dtype=np.float32)
        self._energias = []                # media cuadrática ponderada de cada tramo (suma de canales)
        self._peso = self._filtro_k()

    def _filtro_k(self):
        sr = self.sr
        # Etapa 1: estante de agudos (+4 dB) que imita la cabeza.
        f0, ganancia, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
        k = np.tan(np.pi * f0 / sr)
        vh = 10 ** (ganancia / 20)
        vb = vh ** 0.4996667741545416
        a0 = 1 + k / q + k * k
        b_1 = np.array([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0])
        a_1 = np.array([1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])
        # Etapa 2: paso alto (RLB) que ignora los graves más profundos.
        f0, q = 38.13547087602444, 0.5003270373238773
        k = np.tan(np.pi * f0 / sr)
        a0 = 1 + k / q + k * k
        b_2 = np.array([1.0, -2.0, 1.0])
        a_2 = np.array([1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])
        w = np.linspace(0, np.pi, self.tramo // 2 + 1)
        z = np.exp(-1j * w)

        def respuesta(b, a):
            return np.abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)) ** 2
        peso = respuesta(b_1, a_1) * respuesta(b_2, a_2)
        # Parseval con rfft: los bins intermedios cuentan dos veces.
        doble = np.full(len(peso), 2.0)
        doble[0] = 1.0
        if self.tramo % 2 == 0:
            doble[-1] = 1.0
        return (peso * doble / (self.tramo * self.tramo)).astype(np.float64)

    def agregar(self, bloque):
        bloque = a_estereo(bloque)
        datos = np.concatenate([self._pendiente, bloque]) if len(self._pendiente) else bloque
        completos = len(datos) // self.tramo
        for inicio in range(0, completos, 200):  # de a 20 s para no usar mucha memoria
            fin = min(completos, inicio + 200)
            tramos = datos[inicio * self.tramo:fin * self.tramo].reshape(fin - inicio, self.tramo, 2)
            espectro = np.fft.rfft(tramos.astype(np.float64), axis=1)
            energia = (np.abs(espectro) ** 2 * self._peso[None, :, None]).sum(axis=(1, 2))
            self._energias.extend(energia.tolist())
        self._pendiente = datos[completos * self.tramo:].copy()

    def integrada(self):
        """LUFS integrados, o None si es silencio (o dura menos de un instante)."""
        energias = list(self._energias)
        if len(self._pendiente):
            resto = np.zeros((self.tramo, 2), dtype=np.float32)
            resto[:len(self._pendiente)] = self._pendiente
            espectro = np.fft.rfft(resto.astype(np.float64), axis=0)
            energias.append(float((np.abs(espectro) ** 2 * self._peso[:, None]).sum()) * self.tramo /
                            max(1, len(self._pendiente)))
        if not energias:
            return None
        e = np.array(energias)
        bloques = np.convolve(e, np.full(4, 0.25), mode="valid") if len(e) >= 4 else np.array([e.mean()])
        with np.errstate(divide="ignore"):
            sonoridad = -0.691 + 10 * np.log10(bloques)
        sobre_absoluta = bloques[sonoridad > -70]
        if not len(sobre_absoluta):
            return None
        relativa = -0.691 + 10 * np.log10(sobre_absoluta.mean()) - 10
        finales = bloques[(sonoridad > -70) & (sonoridad > relativa)]
        return round(float(-0.691 + 10 * np.log10(finales.mean())), 2) if len(finales) else None


def _clave(ruta):
    try:
        estado = os.stat(ruta)
        texto = f"{os.path.normcase(os.path.abspath(ruta))}|{estado.st_size}|{int(estado.st_mtime)}"
    except OSError:
        texto = ruta
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


_analisis_memoria = {}
_candado_analisis = threading.Lock()


def analisis_guardado(ruta):
    """El análisis ya calculado (memoria o disco) o None."""
    clave = _clave(ruta)
    with _candado_analisis:
        if clave in _analisis_memoria:
            return _analisis_memoria[clave]
    datos = leer_json(os.path.join(config.ANALISIS_DIR, clave + ".json"), {})
    if datos.get("version") == VERSION_ANALISIS:
        with _candado_analisis:
            _analisis_memoria[clave] = datos
        return datos
    return None


def analizar(ruta, puntos=PUNTOS_ONDA):
    """Datos técnicos + forma de onda (picos por tramo, de 0 a 1) + pico y nivel medio en dB.

    Lee el archivo por bloques: no hace falta tenerlo entero en memoria.
    """
    guardado = analisis_guardado(ruta)
    if guardado:
        return guardado
    datos = info(ruta)
    total = max(1, datos["cuadros"])
    tramo = max(1, total // puntos)
    picos = []
    pico = 0.0
    suma_cuadrados = 0.0
    leidos = 0
    pendiente = np.zeros(0, dtype=np.float32)
    medidor = Sonoridad(datos["frecuencia"] or 48000)
    try:
        with sf.SoundFile(ruta) as archivo:
            while True:
                bloque = archivo.read(BLOQUE_LECTURA, dtype="float32", always_2d=True)
                if len(bloque) == 0:
                    break
                medidor.agregar(bloque)
                mono = np.abs(bloque).max(axis=1)
                suma_cuadrados += float(np.square(bloque, dtype=np.float64).sum()) / bloque.shape[1]
                leidos += len(bloque)
                pico = max(pico, float(mono.max()))
                pendiente = np.concatenate([pendiente, mono])
                completos = len(pendiente) // tramo
                if completos:
                    picos.extend(pendiente[:completos * tramo].reshape(completos, tramo).max(axis=1).tolist())
                    pendiente = pendiente[completos * tramo:]
    except Exception as e:
        raise ArchivoNoValido(f"No se pudo leer el audio ({type(e).__name__})") from e
    if len(pendiente):
        picos.append(float(pendiente.max()))
    if len(picos) > puntos:  # reduce a `puntos` exactos
        indices = np.linspace(0, len(picos), puntos + 1).astype(int)
        picos = [max(picos[a:b] or [0.0]) for a, b in zip(indices[:-1], indices[1:])]
    escala = pico if pico > 0 else 1.0
    datos.update({
        "version": VERSION_ANALISIS,
        "lufs": medidor.integrada(),
        "duracion": leidos / datos["frecuencia"] if datos["frecuencia"] else datos["duracion"],
        "cuadros": leidos,
        "pico_db": round(lineal_a_db(pico), 2),
        "rms_db": round(lineal_a_db((suma_cuadrados / max(1, leidos)) ** 0.5), 2),
        "onda": [round(p / escala, 3) for p in picos],
    })
    clave = _clave(ruta)
    with _candado_analisis:
        _analisis_memoria[clave] = datos
    try:
        guardar_json(os.path.join(config.ANALISIS_DIR, clave + ".json"), datos)
    except OSError:
        pass
    return datos


def ganancia_igualada(datos, objetivo=-16.0, techo=-1.0, minimo=-40.0, maximo=12.0):
    """Ganancia (dB) para que el sonido quede en `objetivo` LUFS sin que el pico pase de `techo` dBFS.

    Devuelve (ganancia, limitada): `limitada` es True cuando el pico no dejó llegar al objetivo.
    Si el audio es silencio (sin sonoridad medible) solo lleva el pico al techo.
    """
    pico = datos.get("pico_db")
    lufs = datos.get("lufs")
    tope = maximo if pico is None or pico <= -120 else min(maximo, techo - pico)
    if lufs is None:
        deseada = tope
    else:
        deseada = objetivo - lufs
    ganancia = max(minimo, min(deseada, tope))
    return round(ganancia, 1), deseada > tope + 0.05


def cargar(ruta, frecuencia):
    """Archivo completo en memoria: estéreo float32 a `frecuencia`."""
    if not os.path.isfile(ruta):
        raise ArchivoNoValido("El archivo no existe")
    try:
        datos, origen = sf.read(ruta, dtype="float32", always_2d=True)
    except Exception as e:
        raise ArchivoNoValido(f"No se pudo leer el audio ({type(e).__name__})") from e
    return resamplear(a_estereo(datos), origen, frecuencia)


# ── Caché de audio decodificado ──

class CacheAudio:
    """Audios decodificados en memoria, listos para sonar al instante. Se descartan los menos usados."""

    def __init__(self, limite_mb=1024):
        self.limite = limite_mb * 1024 * 1024
        self._datos = collections.OrderedDict()  # (ruta normalizada, frecuencia) → (firma, array)
        self._candado = threading.Lock()
        self._cargando = set()

    @staticmethod
    def _firma(ruta):
        try:
            estado = os.stat(ruta)
            return estado.st_size, int(estado.st_mtime)
        except OSError:
            return None

    def obtener(self, ruta, frecuencia):
        """El audio si ya está en memoria (y el archivo no cambió); si no, None."""
        clave = (os.path.normcase(os.path.abspath(ruta)), frecuencia)
        with self._candado:
            entrada = self._datos.get(clave)
            if entrada is None:
                return None
            self._datos.move_to_end(clave)
        firma, datos = entrada
        return datos if firma == self._firma(ruta) else None

    def cargar(self, ruta, frecuencia):
        """Decodifica (si hace falta) y guarda. Devuelve el array."""
        datos = self.obtener(ruta, frecuencia)
        if datos is not None:
            return datos
        datos = cargar(ruta, frecuencia)
        clave = (os.path.normcase(os.path.abspath(ruta)), frecuencia)
        with self._candado:
            self._datos[clave] = (self._firma(ruta), datos)
            self._datos.move_to_end(clave)
            while self._ocupado() > self.limite and len(self._datos) > 1:
                self._datos.popitem(last=False)
        return datos

    def cargar_en_segundo_plano(self, ruta, frecuencia):
        clave = (os.path.normcase(os.path.abspath(ruta)), frecuencia)
        with self._candado:
            if clave in self._cargando or clave in self._datos:
                return
            self._cargando.add(clave)

        def trabajo():
            try:
                self.cargar(ruta, frecuencia)
            except Exception:
                pass
            finally:
                with self._candado:
                    self._cargando.discard(clave)

        threading.Thread(target=trabajo, daemon=True).start()

    def _ocupado(self):
        return sum(datos.nbytes for _, datos in self._datos.values())

    def ocupado(self):
        with self._candado:
            return self._ocupado()

    def cantidad(self):
        with self._candado:
            return len(self._datos)

    def vaciar(self):
        with self._candado:
            self._datos.clear()
