"""Mezclador de audio en tiempo real de GlobTune.

PortAudio (sounddevice) pide bloques de audio desde su propio hilo; `Mezclador._procesar`
suma ahí las voces activas con numpy, aplica el volumen general y un limitador suave, y mide
los picos para los vúmetros. Cada `Voz` es un sonido que está sonando: tiene su volumen,
balance, envolvente (fundidos de entrada y salida, pausa sin chasquidos) y atenuación
automática («ducking») si es música de fondo y suena un anuncio.

El audio viene de un lector:
- `LectorMemoria`: el archivo ya decodificado (efectos cortos: suenan al instante).
- `LectorDisco`: un hilo decodifica por adelantado unos segundos (pistas largas: no ocupan memoria).

Sin tarjeta de sonido (o en las pruebas) el mismo mezclador corre con un reloj propio en silencio.
"""

import collections
import itertools
import threading
import time

import numpy as np
import soundfile as sf

from .analisis import Resampleador, a_estereo

try:
    import sounddevice as sd
except (ImportError, OSError):  # sin PortAudio la app funciona en silencio
    sd = None

RAMPA_CORTA = 0.012       # s: fundido mínimo al detener o pausar (evita chasquidos)
UMBRAL_LIMITADOR = 0.89   # ≈ -1 dBFS
BUFER_DISCO = 3.0         # s decodificados por adelantado en las pistas largas
LIMITE_SILENCIO = 0.8      # s sin que la tarjeta pida audio: se considera desconectada

_ids = itertools.count(1)

NOMBRES_API = {"Windows WASAPI": "WASAPI", "MME": "MME", "Windows DirectSound": "DirectSound",
               "Windows WDM-KS": "WDM-KS", "ASIO": "ASIO"}
ORDEN_API = ["ASIO", "Windows WASAPI", "MME", "Windows DirectSound", "Windows WDM-KS"]


# ── Lectores ──

class LectorMemoria:
    """Lee un audio ya decodificado (estéreo float32 a la frecuencia del mezclador)."""

    def __init__(self, datos, frecuencia, inicio=0.0, fin=None, bucle=False):
        total = len(datos)
        self.datos = datos
        self.ini = min(total, max(0, int((inicio or 0) * frecuencia)))
        self.fin = total if fin is None else min(total, max(self.ini, int(fin * frecuencia)))
        self.pos = self.ini
        self.bucle = bucle
        self.total = self.fin - self.ini

    def iniciar(self):
        return self

    def cerrar(self):
        pass

    @property
    def transcurrido(self):
        return self.pos - self.ini

    @property
    def restantes(self):
        return self.fin - self.pos

    def leer(self, n):
        """Devuelve (cuadros, terminado). Con bucle nunca termina."""
        if self.total <= 0:
            return self.datos[0:0], True
        if not self.bucle:
            m = min(n, self.fin - self.pos)
            trozo = self.datos[self.pos:self.pos + m]
            self.pos += m
            return trozo, self.pos >= self.fin
        partes = []
        faltan = n
        while faltan > 0:
            m = min(faltan, self.fin - self.pos)
            partes.append(self.datos[self.pos:self.pos + m])
            self.pos += m
            faltan -= m
            if self.pos >= self.fin:
                self.pos = self.ini
        return (partes[0] if len(partes) == 1 else np.concatenate(partes)), False


class LectorDisco:
    """Lee del disco en un hilo aparte, unos segundos por delante de lo que suena."""

    def __init__(self, ruta, frecuencia, inicio=0.0, fin=None, bucle=False, segundos_bufer=BUFER_DISCO):
        self.ruta = ruta
        self.frecuencia = frecuencia
        self.inicio_s = inicio or 0.0
        self.fin_s = fin
        self.bucle = bucle
        self.max_cuadros = int(segundos_bufer * frecuencia)
        self._cola = collections.deque()  # bloques de audio; None marca la vuelta del bucle
        self._disponibles = 0
        self._desfase = 0
        self._candado = threading.Lock()
        self._hay_espacio = threading.Event()
        self._parar = False
        self.terminado_lectura = False
        self.error = None
        self.transcurrido = 0
        self.total = None
        self._hilo = threading.Thread(target=self._trabajo, daemon=True, name="GlobTune-disco")

    def iniciar(self):
        self._hilo.start()
        return self

    def cerrar(self):
        self._parar = True
        self._hay_espacio.set()

    @property
    def restantes(self):
        return None if self.total is None else max(0, self.total - self.transcurrido)

    def _poner(self, bloque):
        with self._candado:
            self._cola.append(bloque)
            if bloque is not None:
                self._disponibles += len(bloque)

    def _trabajo(self):
        try:
            with sf.SoundFile(self.ruta) as archivo:
                origen = archivo.samplerate
                cuadros = archivo.frames
                ini = max(0, min(int(self.inicio_s * origen), max(0, cuadros - 1)))
                fin = cuadros if self.fin_s is None else max(ini, min(cuadros, int(self.fin_s * origen)))
                self.total = int((fin - ini) * self.frecuencia / origen)
                while not self._parar:
                    archivo.seek(ini)
                    resampleador = Resampleador(origen, self.frecuencia)
                    restante = fin - ini
                    tamano = 4096  # el primer bloque es pequeño: empieza a sonar antes
                    while restante > 0 and not self._parar:
                        while self._disponibles >= self.max_cuadros and not self._parar:
                            self._hay_espacio.wait(0.1)
                            self._hay_espacio.clear()
                        bloque = archivo.read(min(tamano, restante), dtype="float32", always_2d=True)
                        tamano = 16384
                        if len(bloque) == 0:
                            break
                        restante -= len(bloque)
                        bloque = resampleador.procesar(a_estereo(bloque), ultimo=restante <= 0)
                        if len(bloque):
                            self._poner(bloque)
                    if not self.bucle or self._parar:
                        break
                    self._poner(None)
        except Exception as e:
            self.error = e
        finally:
            self.terminado_lectura = True

    def leer(self, n):
        # Se mira antes de vaciar la cola: si el hilo ya terminó, todo lo que falta está en ella.
        termino = self.terminado_lectura
        salida = np.empty((n, 2), dtype=np.float32)
        llenado = 0
        with self._candado:
            while llenado < n and self._cola:
                bloque = self._cola[0]
                if bloque is None:
                    self._cola.popleft()
                    self.transcurrido = 0
                    continue
                m = min(n - llenado, len(bloque) - self._desfase)
                salida[llenado:llenado + m] = bloque[self._desfase:self._desfase + m]
                llenado += m
                self._desfase += m
                self._disponibles -= m
                self.transcurrido += m
                if self._desfase >= len(bloque):
                    self._cola.popleft()
                    self._desfase = 0
            vacia = not self._cola
        self._hay_espacio.set()
        return salida[:llenado], (termino and vacia)


# ── Voz ──

class Voz:
    """Un sonido que está sonando en un mezclador."""

    def __init__(self, lector, frecuencia, sonido_id=None, nombre="", color="violeta", ganancia=1.0, pan=0.0,
                 fade_entrada=0.0, fade_salida=0.0, bucle=False, musica=False, atenua=False, duracion=0.0,
                 grupo=0, preescucha=False, canal=0, bus=None):
        self.id = next(_ids)
        self.lector = lector
        self.sr = frecuencia
        self.sonido_id = sonido_id
        self.nombre = nombre
        self.color = color
        self.ganancia = ganancia
        self.pan = pan
        self.fade_entrada = fade_entrada or 0.0
        self.fade_salida = fade_salida or 0.0
        self.bucle = bucle
        self.musica = musica
        self.atenua = atenua
        self.duracion = duracion
        self.grupo = grupo
        self.preescucha = preescucha
        self.canal = int(canal or 0)   # par de salida: 0 = 1-2, 1 = 3-4… (si la tarjeta no lo tiene, va a 1-2)
        self.bus = bus                 # banco del pad: su fader en vivo multiplica esta voz
        self.estado = "sonando"  # sonando | pausando | pausada | deteniendo | terminada
        self.env = 0.0 if self.fade_entrada > 0 else 1.0
        self.env_objetivo = 1.0
        self.env_paso = 1.0 / (self.fade_entrada * frecuencia) if self.fade_entrada > 0 else 1.0
        self.duck = 1.0
        self.pico = 0.0
        self.auto_fade = False
        self.creada = time.monotonic()
        self.error = None

    # ── Para la interfaz ──

    @property
    def posicion(self):
        return self.lector.transcurrido / self.sr

    @property
    def restante(self):
        return max(0.0, self.duracion - self.posicion)

    @property
    def progreso(self):
        return min(1.0, self.posicion / self.duracion) if self.duracion > 0 else 0.0

    @property
    def viva(self):
        return self.estado not in ("deteniendo", "terminada")

    @property
    def atenuada(self):
        return self.duck < 0.97

    # ── Control (desde el hilo de la interfaz) ──

    def _rampa(self, objetivo, segundos):
        segundos = max(segundos, RAMPA_CORTA)
        distancia = abs(objetivo - self.env) or 1.0
        self.env_paso = distancia / (segundos * self.sr)
        self.env_objetivo = objetivo

    def detener(self, fade=None):
        if self.estado == "terminada":
            return
        if self.estado == "pausada":
            self.env = 0.0
        self.estado = "deteniendo"
        self._rampa(0.0, self.fade_salida if fade is None else fade)

    def pausar(self):
        if self.estado == "sonando":
            self.estado = "pausando"
            self._rampa(0.0, RAMPA_CORTA * 2)

    def reanudar(self):
        if self.estado in ("pausando", "pausada"):
            self.estado = "sonando"
            self._rampa(1.0, RAMPA_CORTA * 2)

    # ── Mezcla (hilo de audio) ──

    def _envolvente(self, m):
        if self.env == self.env_objetivo:
            return self.env
        pasos = self.env_paso * np.arange(1, m + 1, dtype=np.float32)
        if self.env_objetivo > self.env:
            curva = np.minimum(self.env + pasos, self.env_objetivo)
        else:
            curva = np.maximum(self.env - pasos, self.env_objetivo)
        self.env = float(curva[-1])
        return curva

    def _rampa_duck(self, m, objetivo):
        if abs(self.duck - objetivo) < 1e-4:
            self.duck = objetivo
            return objetivo
        segundos = 0.35 if objetivo < self.duck else 0.9  # baja rápido, vuelve despacio
        pasos = (1.0 / (segundos * self.sr)) * np.arange(1, m + 1, dtype=np.float32)
        curva = np.maximum(self.duck - pasos, objetivo) if objetivo < self.duck else np.minimum(self.duck + pasos,
                                                                                               objetivo)
        self.duck = float(curva[-1])
        return curva

    def mezclar(self, salida, n, duck_objetivo=1.0, extra=1.0):
        """Suma la voz a `salida` (dos columnas). `extra`: ganancia del bus (número o rampa de `n`).

        Devuelve False cuando terminó.
        """
        if self.estado == "terminada":
            return False
        if self.estado == "pausada":
            self.pico = 0.0
            return True
        if self.estado == "deteniendo" and self.env <= 0:
            return False
        datos, fin = self.lector.leer(n)
        m = len(datos)
        if m:
            if (not self.bucle and self.fade_salida > 0 and self.estado == "sonando" and not self.auto_fade):
                restantes = self.lector.restantes
                if restantes is not None and restantes <= self.fade_salida * self.sr:
                    # Fundido automático antes del final del sonido.
                    self.auto_fade = True
                    self.env_objetivo = 0.0
                    self.env_paso = max(self.env, 1e-3) / max(1, restantes + m)
            env = self._envolvente(m)
            duck = self._rampa_duck(m, duck_objetivo)
            if isinstance(extra, np.ndarray):
                extra = extra[:m]
            factor = env * env * duck * self.ganancia * extra  # envolvente al cuadrado: fundido que suena natural
            izquierda = min(1.0, 1.0 - self.pan)
            derecha = min(1.0, 1.0 + self.pan)
            if isinstance(factor, np.ndarray):
                salida[:m, 0] += datos[:, 0] * (factor * izquierda)
                salida[:m, 1] += datos[:, 1] * (factor * derecha)
                maximo = float(factor.max())
            else:
                salida[:m, 0] += datos[:, 0] * (factor * izquierda)
                salida[:m, 1] += datos[:, 1] * (factor * derecha)
                maximo = float(factor)
            self.pico = float(np.abs(datos).max()) * maximo
        if self.estado == "pausando" and self.env <= 0:
            self.estado = "pausada"
        if self.estado == "deteniendo" and self.env <= 0:
            return False
        if self.auto_fade and self.env <= 0:
            return False
        if getattr(self.lector, "error", None) is not None:
            self.error = self.lector.error
            return False
        return not fin


# ── Dispositivos ──

def dispositivos():
    """Salidas de audio disponibles, ordenadas por tipo de controlador."""
    if sd is None:
        return []
    try:
        apis = sd.query_hostapis()
        lista = sd.query_devices()
    except Exception:
        return []
    resultado = []
    for d in lista:
        if d["max_output_channels"] < 1:
            continue
        api = apis[d["hostapi"]]["name"]
        resultado.append({
            "clave": f"{api}|{d['name']}",
            "nombre": d["name"],
            "api": api,
            "api_corta": NOMBRES_API.get(api, api),
            "indice": d["index"],
            "canales": d["max_output_channels"],
            "frecuencia": int(d["default_samplerate"]),
            "predeterminado": d["index"] == apis[d["hostapi"]]["default_output_device"],
        })
    orden = {api: i for i, api in enumerate(ORDEN_API)}
    resultado.sort(key=lambda x: (orden.get(x["api"], 99), not x["predeterminado"], x["nombre"].lower()))
    return resultado


def buscar_dispositivo(clave="", exacto=False):
    """La salida guardada en los ajustes o, si ya no está, la predeterminada (WASAPI si existe).

    Con `exacto`, una clave que no aparece devuelve None en lugar de la predeterminada.
    """
    lista = dispositivos()
    if not lista:
        return None
    if clave:
        igual = next((d for d in lista if d["clave"] == clave), None)
        if igual:
            return igual
        nombre = clave.split("|", 1)[-1]
        parecido = next((d for d in lista if d["nombre"] == nombre), None)
        if parecido or exacto:
            return parecido
    return next((d for d in lista if d["api"] == "Windows WASAPI" and d["predeterminado"]), None) or \
        next((d for d in lista if d["predeterminado"]), lista[0])


def reiniciar_portaudio():
    """Vuelve a leer la lista de dispositivos (auriculares o interfaces conectados después)."""
    if sd is None:
        return
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass


# ── Mezclador ──

class Mezclador:
    def __init__(self, nombre="principal"):
        self.nombre = nombre
        self.frecuencia = 48000
        self.bloque = 512
        self.latencia = 0.0
        self.dispositivo = None
        self.error = None        # texto del último problema al abrir la salida
        self.sin_salida = True   # True si corre con el reloj propio (sin tarjeta de sonido)
        self.limitador = True
        self.pares = 1           # pares de salida pedidos (1 = estéreo; 4 = ocho canales)
        self.canales = 2         # canales que tiene abierto el stream
        self.buses = {}          # bus (banco) → ganancia lineal de su fader
        self._buses_actual = {}
        self.ganancia_master = 1.0
        self.atenuacion = 0.25   # ganancia de la música mientras suena un anuncio (-12 dB)
        self.subcargas = 0
        self.cuadros = 0
        self.limitando_hasta = 0.0
        self._master = 1.0
        self._voces = []
        self._candado = threading.Lock()
        self._picos = np.zeros(2, dtype=np.float32)
        self._stream = None
        self._hilo_nulo = None
        self._parar_nulo = False
        self._ultimo_callback = 0.0   # vigilancia: si la tarjeta deja de pedir audio, se desconectó
        self._cerrando_stream = False
        self.caido = False

    # ── Salida ──

    def abrir(self, clave="", frecuencia=0, bloque=512, latencia=0.03, exclusivo=False, sin_audio=False):
        """Abre la salida. Si falla, prueba la predeterminada y, si tampoco, corre en silencio."""
        self.cerrar()
        self.error = None
        if sin_audio or sd is None:
            if sd is None and not sin_audio:
                self.error = "No se encontró PortAudio: GlobTune funciona en silencio"
            self._abrir_nulo(frecuencia or 48000, bloque)
            return False
        intentos = [clave, ""] if clave else [""]
        ultimo_error = None
        for intento in intentos:
            dispositivo = buscar_dispositivo(intento)
            if dispositivo is None:
                break
            try:
                self._abrir_stream(dispositivo, frecuencia, bloque, latencia, exclusivo)
                if intento != clave:
                    self.error = f"La salida elegida no está disponible: se usa «{dispositivo['nombre']}»"
                return True
            except Exception as e:
                ultimo_error = e
                exclusivo = False  # el segundo intento, siempre en modo compartido
        self.error = (f"No se pudo abrir la salida de audio ({ultimo_error})" if ultimo_error else
                      "No hay salidas de audio: GlobTune funciona en silencio")
        self._abrir_nulo(frecuencia or 48000, bloque)
        return False

    def _abrir_stream(self, dispositivo, frecuencia, bloque, latencia, exclusivo):
        sr = int(frecuencia or dispositivo["frecuencia"] or 48000)
        extra = None
        if dispositivo["api"] == "Windows WASAPI":
            # En modo compartido Windows convierte la frecuencia si no coincide con la del sistema.
            extra = sd.WasapiSettings(exclusive=bool(exclusivo), auto_convert=not exclusivo)
        disponibles = max(2, int(dispositivo.get("canales") or 2) // 2 * 2)
        pedidos = max(2, min(2 * max(1, int(self.pares)), disponibles))
        intentos = [pedidos, 2] if pedidos > 2 else [2]
        for i, canales in enumerate(intentos):
            try:
                self.canales = canales
                stream = sd.OutputStream(device=dispositivo["indice"], samplerate=sr, channels=canales,
                                         dtype="float32", blocksize=bloque, latency=latencia,
                                         callback=self._callback, finished_callback=self._termino,
                                         extra_settings=extra, dither_off=True)
                break
            except Exception:
                if i == len(intentos) - 1:
                    raise
        self.caido = False
        self._ultimo_callback = time.monotonic()
        stream.start()
        self._stream = stream
        self.frecuencia = sr
        self.bloque = bloque
        self.latencia = float(stream.latency or 0.0)
        self.dispositivo = dispositivo
        self.sin_salida = False

    def _abrir_nulo(self, frecuencia, bloque):
        self.canales = 2 * max(1, int(self.pares))
        self.frecuencia = int(frecuencia)
        self.bloque = bloque
        self.latencia = bloque / self.frecuencia
        self.dispositivo = None
        self.sin_salida = True
        self._parar_nulo = False
        self._hilo_nulo = threading.Thread(target=self._bucle_nulo, daemon=True, name=f"GlobTune-{self.nombre}")
        self._hilo_nulo.start()

    def _bucle_nulo(self):
        periodo = self.bloque / self.frecuencia
        siguiente = time.perf_counter()
        while not self._parar_nulo:
            self._procesar(self.bloque)
            siguiente += periodo
            espera = siguiente - time.perf_counter()
            if espera > 0:
                time.sleep(espera)
            else:
                siguiente = time.perf_counter()

    def _cerrar_salida(self):
        """Cierra el stream (o el reloj silencioso) sin tocar las voces."""
        stream, self._stream = self._stream, None
        if stream is not None:
            self._cerrando_stream = True
            try:
                stream.abort()
                stream.close()
            except Exception:
                pass
            self._cerrando_stream = False
        if self._hilo_nulo is not None:
            self._parar_nulo = True
            self._hilo_nulo.join(timeout=1)
            self._hilo_nulo = None

    def _termino(self):
        if not self._cerrando_stream:
            self.caido = True

    @property
    def en_falla(self):
        """La tarjeta de sonido dejó de pedir audio (se desconectó o el controlador falló)."""
        if self._stream is None or self._cerrando_stream:
            return False
        return self.caido or not self.activo or time.monotonic() - self._ultimo_callback > LIMITE_SILENCIO

    def cambiar_a(self, claves, bloque, latencia):
        """Pasa lo que suena a otra salida sin cortarlo: prueba las claves en orden ("" = predeterminada).

        Devuelve el dispositivo abierto o None (en ese caso sigue el reloj silencioso).
        """
        self._cerrar_salida()
        for clave in claves:
            dispositivo = buscar_dispositivo(clave, exacto=True)
            if dispositivo is None:
                continue
            try:
                self._abrir_stream(dispositivo, self.frecuencia, bloque, latencia, False)
                return dispositivo
            except Exception:
                continue
        self._abrir_nulo(self.frecuencia, bloque)
        return None

    def cerrar(self):
        """Cierra la salida y descarta lo que estaba sonando."""
        self._cerrar_salida()
        with self._candado:
            voces, self._voces = self._voces, []
        for voz in voces:
            voz.estado = "terminada"
            voz.lector.cerrar()

    @property
    def activo(self):
        if self._stream is not None:
            try:
                return bool(self._stream.active)
            except Exception:
                return False
        return self._hilo_nulo is not None and self._hilo_nulo.is_alive()

    # ── Voces ──

    def agregar(self, voz):
        with self._candado:
            self._voces.append(voz)
        return voz

    def voces(self):
        with self._candado:
            return [v for v in self._voces if v.estado != "terminada"]

    def detener_todo(self, fade=0.0):
        for voz in self.voces():
            voz.detener(fade)

    def leer_niveles(self):
        """Picos (izquierda, derecha) desde la última lectura, para los vúmetros (de todos los pares)."""
        picos = self._picos.copy()
        self._picos[:] = 0
        if len(picos) < 2:
            return 0.0, 0.0
        return float(picos[0::2].max()), float(picos[1::2].max())

    def par_de(self, voz):
        """Par de salida donde suena la voz (el suyo o 1-2 si la tarjeta no tiene tantos canales)."""
        return voz.canal if 0 <= voz.canal and 2 * voz.canal + 2 <= self.canales else 0

    def _ganancias_bus(self, n):
        """Rampa o número por bus para este bloque (el fader se mueve sin clics)."""
        resultado = {}
        for bus, objetivo in self.buses.items():
            actual = self._buses_actual.get(bus, objetivo)
            if abs(actual - objetivo) > 1e-5:
                resultado[bus] = np.linspace(actual, objetivo, n, dtype=np.float32)
            else:
                resultado[bus] = objetivo
            self._buses_actual[bus] = objetivo
        return resultado

    # ── Hilo de audio ──

    def _callback(self, salida, cuadros, _tiempo, estado):
        self._ultimo_callback = time.monotonic()
        if estado.output_underflow:
            self.subcargas += 1
        try:
            salida[:] = self._procesar(cuadros)
        except Exception as e:  # nunca dejar que una excepción corte el audio
            salida.fill(0)
            self.error = f"Error de mezcla: {e}"

    def _procesar(self, n):
        canales = self.canales
        mezcla = np.zeros((n, canales), dtype=np.float32)
        with self._candado:
            voces = list(self._voces)
        if voces:
            hay_anuncio = any(v.atenua and v.estado == "sonando" for v in voces)
            duck = self.atenuacion if hay_anuncio else 1.0
            buses = self._ganancias_bus(n) if self.buses else {}
            terminadas = []
            for voz in voces:
                try:
                    par = self.par_de(voz)
                    destino = mezcla[:, 2 * par:2 * par + 2] if canales > 2 else mezcla
                    viva = voz.mezclar(destino, n, duck if voz.musica else 1.0, buses.get(voz.bus, 1.0))
                except Exception as e:
                    voz.error = e
                    viva = False
                if not viva:
                    terminadas.append(voz)
            if terminadas:
                with self._candado:
                    self._voces = [v for v in self._voces if v not in terminadas]
                for voz in terminadas:
                    voz.estado = "terminada"
                    voz.pico = 0.0
                    voz.lector.cerrar()
        objetivo = self.ganancia_master
        if self._master != objetivo:
            mezcla *= np.linspace(self._master, objetivo, n, dtype=np.float32)[:, None]
            self._master = objetivo
        elif objetivo != 1.0:
            mezcla *= objetivo
        if self.limitador:
            absoluto = np.abs(mezcla)
            if absoluto.max(initial=0.0) > UMBRAL_LIMITADOR:
                # Limitador suave: por encima de -1 dBFS comprime con una curva tanh en lugar de recortar.
                exceso = absoluto > UMBRAL_LIMITADOR
                margen = 1.0 - UMBRAL_LIMITADOR
                absoluto[exceso] = UMBRAL_LIMITADOR + margen * np.tanh((absoluto[exceso] - UMBRAL_LIMITADOR) / margen)
                np.copysign(absoluto, mezcla, out=mezcla)
                self.limitando_hasta = time.monotonic() + 0.4
        np.clip(mezcla, -1.0, 1.0, out=mezcla)
        if n:
            if self._picos.shape[0] != canales:
                self._picos = np.zeros(canales, dtype=np.float32)
            np.maximum(self._picos, np.abs(mezcla).max(axis=0), out=self._picos)
        self.cuadros += n
        return mezcla
