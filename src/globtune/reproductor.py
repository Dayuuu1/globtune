"""Reproductor: la lógica del show entre los pads y el mezclador.

Modos de disparo, grupos exclusivos, pre-escucha por otra salida, volumen general,
precarga de los efectos cortos en memoria y estado de cada pad para la interfaz.
"""

import os
import threading
import time

import numpy as np

from . import analisis, config
from .analisis import ArchivoNoValido, CacheAudio
from .audio import RAMPA_CORTA, LectorDisco, LectorMemoria, Mezclador, Voz, reiniciar_portaudio
from .utils import db_a_lineal, fader_a_ganancia


class Reproductor:
    def __init__(self, ajustes):
        self.ajustes = ajustes
        self.cache = CacheAudio(limite_mb=1536)
        self.principal = Mezclador("principal")
        self.monitor = None           # mezclador de pre-escucha (solo con una salida aparte)
        self.voz_preescucha = None
        self._info = {}               # ruta → (firma, datos técnicos)
        self._candado_info = threading.Lock()
        self.precarga = (0, 0)        # (listos, total) de la precarga en curso
        self.pausa_general = False
        self.respaldo_activo = None   # dispositivo al que se pasó sola la salida al perder la principal
        self.recuperando = False      # se perdió todo: se busca una salida cada pocos segundos
        self._ultimo_intento = 0.0
        self._aviso_falla = False
        self.bus_de = {}              # id de sonido → banco (su fader en vivo)

    # ── Salidas ──

    def iniciar(self):
        aj = self.ajustes
        bloque, latencia = config.BUFERES.get(aj["bufer"], config.BUFERES["normal"])
        self.principal.limitador = bool(aj["limitador"])
        self.principal.atenuacion = db_a_lineal(-float(aj["atenuacion_db"]))
        self.principal.ganancia_master = fader_a_ganancia(float(aj["fader_master"]))
        self.principal.pares = max(1, int(aj["pares_salida"] or 1))
        self.principal.abrir(aj["dispositivo"], int(aj["frecuencia"] or 0), bloque, latencia, bool(aj["exclusivo"]),
                             sin_audio=config.SIN_AUDIO)
        self.respaldo_activo = None
        self.recuperando = False
        self._aviso_falla = False
        self._abrir_monitor()

    def _abrir_monitor(self):
        aj = self.ajustes
        self.monitor = None
        if aj["preescucha"] and aj["preescucha"] != aj["dispositivo"]:
            monitor = Mezclador("preescucha")
            monitor.limitador = True
            bloque_m, latencia_m = config.BUFERES["segura"]
            if monitor.abrir(aj["preescucha"], 0, bloque_m, latencia_m, False, sin_audio=config.SIN_AUDIO) or \
                    config.SIN_AUDIO:
                if monitor.dispositivo is None or monitor.dispositivo["clave"] == aj["preescucha"] or config.SIN_AUDIO:
                    self.monitor = monitor
                else:  # abrió la predeterminada: sería la misma que la principal
                    monitor.cerrar()
            else:
                monitor.cerrar()

    def reiniciar(self):
        """Cierra y vuelve a abrir las salidas (después de cambiar ajustes o conectar un dispositivo)."""
        self.cerrar()
        reiniciar_portaudio()
        self.iniciar()

    def cerrar(self):
        self.principal.cerrar()
        if self.monitor is not None:
            self.monitor.cerrar()
            self.monitor = None
        self.voz_preescucha = None

    @property
    def frecuencia(self):
        return self.principal.frecuencia

    def vigilar(self):
        """Llamar varias veces por segundo. Si la salida se desconectó, pasa lo que suena a la de respaldo
        (o a la predeterminada) sin cortarlo. Devuelve un aviso para mostrar, o None."""
        if config.SIN_AUDIO:
            return None
        aj = self.ajustes
        p = self.principal
        bloque, latencia = config.BUFERES.get(aj["bufer"], config.BUFERES["normal"])
        if p.en_falla:
            perdida = p.dispositivo or {}
            nombre = perdida.get("nombre", "la salida de audio")
            if not aj["cambio_automatico"]:
                if not self._aviso_falla:
                    self._aviso_falla = True
                    return f"Se perdió «{nombre}»: Ajustes › Reiniciar audio"
                return None
            claves = []
            for clave in (aj["respaldo"], ""):
                if clave not in claves and (not clave or clave != perdida.get("clave")):
                    claves.append(clave)
            nuevo = p.cambiar_a(claves, bloque, latencia)
            self._ultimo_intento = time.monotonic()
            if nuevo is not None and nuevo.get("clave") != perdida.get("clave"):
                self.respaldo_activo = nuevo
                self.recuperando = False
                return f"Se perdió «{nombre}»: ahora suena por «{nuevo['nombre']}»"
            if nuevo is not None:  # la misma salida volvió a abrir (fue un corte momentáneo)
                return None
            self.recuperando = True
            return f"Se perdió «{nombre}» y no hay otra salida: GlobTune la busca cada pocos segundos"
        if self.recuperando and time.monotonic() - self._ultimo_intento > 3.0:
            self._ultimo_intento = time.monotonic()
            # Volver a leer los dispositivos también corta la pre-escucha: se abre de nuevo después.
            if self.monitor is not None:
                self.monitor.cerrar()
                self.monitor = None
            reiniciar_portaudio()
            nuevo = p.cambiar_a([aj["dispositivo"], aj["respaldo"], ""], bloque, latencia)
            self._abrir_monitor()
            if nuevo is not None:
                self.recuperando = False
                self.respaldo_activo = None if nuevo.get("clave") == aj["dispositivo"] else nuevo
                return f"Audio recuperado: suena por «{nuevo['nombre']}»"
            return None
        if self.monitor is not None and self.monitor.en_falla:
            self.monitor.cerrar()
            self.monitor = None
            self.voz_preescucha = None
            return "Se perdió la salida de pre-escucha: ahora se escucha por la principal"
        return None

    def aplicar_ajustes_vivo(self):
        """Ajustes que cambian sin reabrir la salida."""
        self.principal.limitador = bool(self.ajustes["limitador"])
        self.principal.atenuacion = db_a_lineal(-float(self.ajustes["atenuacion_db"]))

    def volumen_general(self, fader):
        self.principal.ganancia_master = fader_a_ganancia(fader)

    # ── Archivos ──

    def info(self, ruta):
        """Datos técnicos del archivo (con caché). Lanza ArchivoNoValido."""
        try:
            estado = os.stat(ruta)
        except (OSError, TypeError) as e:
            raise ArchivoNoValido("El archivo no existe") from e
        firma = (estado.st_size, int(estado.st_mtime))
        with self._candado_info:
            guardado = self._info.get(ruta)
        if guardado and guardado[0] == firma:
            return guardado[1]
        datos = analisis.info(ruta)
        with self._candado_info:
            self._info[ruta] = (firma, datos)
        return datos

    def duracion(self, sonido):
        """Duración del pad con su recorte (o None si el archivo no se puede leer)."""
        try:
            total = self.info(sonido["archivo"])["duracion"]
        except ArchivoNoValido:
            return None
        fin = sonido["fin"] if sonido["fin"] is not None else total
        return max(0.0, min(fin, total) - (sonido["inicio"] or 0.0))

    def en_memoria(self, ruta):
        try:
            return self.info(ruta)["duracion"] <= float(self.ajustes["memoria_max_s"])
        except ArchivoNoValido:
            return False

    def precargar(self, rutas, al_avanzar=None):
        """Decodifica en segundo plano los efectos cortos: el primer toque suena al instante."""
        rutas = [r for r in dict.fromkeys(rutas) if r and os.path.isfile(r)]
        frecuencia = self.frecuencia

        def trabajo():
            cortas = [r for r in rutas if self.en_memoria(r)]
            self.precarga = (0, len(cortas))
            for i, ruta in enumerate(cortas):
                try:
                    self.cache.cargar(ruta, frecuencia)
                except Exception:
                    pass
                self.precarga = (i + 1, len(cortas))
                if al_avanzar:
                    al_avanzar(i + 1, len(cortas))

        threading.Thread(target=trabajo, daemon=True, name="GlobTune-precarga").start()

    # ── Voces ──

    def _crear_voz(self, sonido, mezclador, desde=None, preescucha=False, sin_fundidos=False):
        ruta = sonido["archivo"]
        datos_tecnicos = self.info(ruta)
        sr = mezclador.frecuencia
        inicio = sonido["inicio"] if desde is None else desde
        fin = sonido["fin"]
        total = datos_tecnicos["duracion"]
        if fin is not None and fin >= total - 0.001:
            fin = None
        audio = self.cache.obtener(ruta, sr)
        if audio is not None:
            lector = LectorMemoria(audio, sr, inicio, fin, sonido["bucle"])
        else:
            if total <= float(self.ajustes["memoria_max_s"]):
                self.cache.cargar_en_segundo_plano(ruta, sr)  # la próxima vez ya estará en memoria
            lector = LectorDisco(ruta, sr, inicio, fin, sonido["bucle"]).iniciar()
        duracion = max(0.0, (fin if fin is not None else total) - (inicio or 0.0))
        canal = 0 if preescucha else int(sonido.get("salida") or 0)
        bus = None if preescucha else self.bus_de.get(sonido["id"])
        return Voz(lector, sr, sonido_id=sonido["id"], nombre=sonido["nombre"], color=sonido["color"],
                   canal=canal, bus=bus,
                   ganancia=db_a_lineal(sonido["ganancia_db"]), pan=sonido["pan"],
                   fade_entrada=0.0 if sin_fundidos else sonido["fade_entrada"],
                   fade_salida=sonido["fade_salida"], bucle=sonido["bucle"], musica=sonido["musica"],
                   atenua=sonido["atenua"], duracion=duracion, grupo=sonido["grupo"], preescucha=preescucha)

    def voz_suelta(self, sonido):
        """Voz que no es de un pad (las canciones de las listas). Lanza ArchivoNoValido."""
        voz = self._crear_voz(sonido, self.principal)
        if self.pausa_general:
            self.reanudar_todo()
        self.principal.agregar(voz)
        return voz

    def usar_bancos(self, bancos):
        """Qué pad es de qué banco y el volumen de cada banco (fader en vivo)."""
        self.bus_de = {s["id"]: b["id"] for b in bancos for s in b["sonidos"]}
        self.principal.buses = {b["id"]: db_a_lineal(b.get("ganancia_db", 0.0)) for b in bancos}

    def volumen_banco(self, bid, db):
        buses = dict(self.principal.buses)
        buses[bid] = db_a_lineal(db)
        self.principal.buses = buses  # se reemplaza entero: el hilo de audio nunca ve un dict a medias

    def voces(self):
        """Voces que suenan en la salida principal (las más recientes primero)."""
        return sorted(self.principal.voces(), key=lambda v: -v.id)

    def voces_de(self, sid):
        return [v for v in self.principal.voces() if v.sonido_id == sid and not v.preescucha]

    def disparar(self, sonido, forzar_inicio=False):
        """Toque de un pad según su modo. Devuelve (acción, voz). Lanza ArchivoNoValido."""
        voces = [v for v in self.voces_de(sonido["id"]) if v.viva]
        modo = sonido["modo"]
        if voces and not forzar_inicio:
            if modo == "alternar":
                for voz in voces:
                    voz.detener()
                return "detenido", None
            if modo == "pausar":
                if any(v.estado == "sonando" for v in voces):
                    for voz in voces:
                        voz.pausar()
                    return "pausado", None
                for voz in voces:
                    voz.reanudar()
                return "reanudado", voces[0]
        voz = self._crear_voz(sonido, self.principal)
        if voces and modo != "superponer":
            for anterior in voces:
                anterior.detener(RAMPA_CORTA * 2)
        if sonido["grupo"]:
            for otra in self.principal.voces():
                if otra.grupo == sonido["grupo"] and otra.sonido_id != sonido["id"] and otra.viva:
                    otra.detener(otra.fade_salida if otra.fade_salida > 0 else 0.08)
        if self.pausa_general:
            self.reanudar_todo()
        self.principal.agregar(voz)
        return ("reiniciado" if voces and modo != "superponer" else "iniciado"), voz

    def detener(self, sid, fade=None):
        for voz in self.voces_de(sid):
            voz.detener(fade)

    def detener_voz(self, id_voz, fade=None):
        for voz in self.principal.voces():
            if voz.id == id_voz:
                voz.detener(fade)

    def detener_todo(self, fade=None):
        fade = float(self.ajustes["fade_detener_todo"]) if fade is None else fade
        self.principal.detener_todo(fade)
        self.detener_preescucha()
        self.pausa_general = False

    def pausar_todo(self):
        voces = [v for v in self.principal.voces() if v.viva]
        if self.pausa_general or not any(v.estado == "sonando" for v in voces):
            self.reanudar_todo()
            return False
        for voz in voces:
            voz.pausar()
        self.pausa_general = True
        return True

    def reanudar_todo(self):
        for voz in self.principal.voces():
            voz.reanudar()
        self.pausa_general = False

    def hay_sonando(self):
        return any(v.viva and not v.preescucha for v in self.principal.voces())

    def aplicar_en_vivo(self, sonido):
        """Cambios del editor que se oyen al momento en lo que ya suena."""
        for voz in self.voces_de(sonido["id"]):
            voz.ganancia = db_a_lineal(sonido["ganancia_db"])
            voz.pan = sonido["pan"]
            voz.canal = int(sonido.get("salida") or 0)
            voz.musica = sonido["musica"]
            voz.atenua = sonido["atenua"]
            voz.nombre = sonido["nombre"]
            voz.color = sonido["color"]
            voz.fade_salida = sonido["fade_salida"]
            voz.grupo = sonido["grupo"]

    def estados(self):
        """sonido → {estado, progreso, posicion, restante, voces} del pad (la voz más reciente manda)."""
        resultado = {}
        for voz in sorted(self.principal.voces(), key=lambda v: v.id):
            if voz.preescucha or voz.sonido_id is None:
                continue
            anterior = resultado.get(voz.sonido_id)
            estado = "pausado" if voz.estado in ("pausada", "pausando") else (
                "saliendo" if voz.estado == "deteniendo" else "sonando")
            if anterior and anterior["estado"] == "sonando" and estado == "saliendo":
                anterior["voces"] += 1
                continue
            resultado[voz.sonido_id] = {"estado": estado, "progreso": voz.progreso, "posicion": voz.posicion,
                                        "restante": voz.restante, "bucle": voz.bucle, "atenuada": voz.atenuada,
                                        "voces": (anterior["voces"] + 1) if anterior else 1, "nivel": voz.pico}
        return resultado

    # ── Pre-escucha ──

    @property
    def preescucha_separada(self):
        return self.monitor is not None

    def preescuchar(self, sonido, desde=None):
        """Escucha un sonido por la salida de pre-escucha (o la principal, si no hay otra). Devuelve la voz."""
        self.detener_preescucha()
        mezclador = self.monitor or self.principal
        # Sin bucle, sin grupo y sin atenuar la música: escuchar antes no debe cambiar lo que oye el público.
        prueba = {**sonido, "bucle": False, "atenua": False, "musica": False, "grupo": 0}
        voz = self._crear_voz(prueba, mezclador, desde=desde, preescucha=True, sin_fundidos=desde is not None)
        mezclador.agregar(voz)
        self.voz_preescucha = voz
        return voz

    def detener_preescucha(self):
        voz, self.voz_preescucha = self.voz_preescucha, None
        if voz is not None:
            voz.detener(RAMPA_CORTA * 3)

    def probar_salida(self, preescucha=False):
        """Tono de 1 kHz a -18 dBFS: medio segundo por la izquierda y medio por la derecha."""
        mezclador = self.monitor if preescucha and self.monitor is not None else self.principal
        sr = mezclador.frecuencia
        mitad = int(0.5 * sr)
        t = np.arange(mitad) / sr
        tono = (np.sin(2 * np.pi * 1000 * t) * db_a_lineal(-18)).astype(np.float32)
        rampa = np.minimum(1, np.minimum(np.arange(mitad), np.arange(mitad)[::-1]) / (0.01 * sr)).astype(np.float32)
        tono *= rampa
        silencio = np.zeros(mitad, np.float32)
        datos = np.stack([np.concatenate([tono, silencio]), np.concatenate([silencio, tono])], axis=1)
        voz = Voz(LectorMemoria(datos, sr), sr, nombre="Prueba de salida (izquierda → derecha)", color="gris",
                  duracion=1.0, preescucha=preescucha)
        mezclador.agregar(voz)
        return mezclador.dispositivo

    def estado_audio(self):
        m = self.principal
        return {
            "activo": m.activo, "sin_salida": m.sin_salida, "error": m.error, "frecuencia": m.frecuencia,
            "bloque": m.bloque, "latencia": m.latencia, "subcargas": m.subcargas,
            "dispositivo": m.dispositivo, "monitor": self.monitor.dispositivo if self.monitor else None,
            "canales": m.canales, "pares": m.pares,
            "respaldo": self.respaldo_activo, "recuperando": self.recuperando,
            "memoria": self.cache.ocupado(), "en_memoria": self.cache.cantidad(),
        }
