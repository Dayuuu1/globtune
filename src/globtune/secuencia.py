"""Secuencia de cues (modo teatro): GO dispara la cue en espera y las siguientes pueden seguir solas.

Cada cue continúa:
- «Con GO»: espera a que el operador apriete GO (barra espaciadora).
- «Junto con la anterior»: arranca cuando arranca la anterior (más su espera en segundos).
- «Al terminar la anterior»: arranca cuando la anterior deja de sonar (más su espera).
- «A una hora»: arranca sola a esa hora del reloj si es la cue en espera (por ejemplo, la música
  de ingreso a las 19:30). Si a esa hora todavía no le tocaba, espera a GO como cualquier otra.
"""

import datetime
import time

from .analisis import ArchivoNoValido


class Secuencia:
    def __init__(self, reproductor):
        self.reproductor = reproductor
        self.musica = None     # ListaMusica, para las cues que inician o detienen una lista
        self.espectaculo = None
        self.actual = 0        # índice de la cue en espera (la que dispara GO)
        self.espera = None     # continuación automática pendiente
        self.disparos = {}     # id de cue → voz del último disparo (None si no suena nada)
        self.error = None      # último problema (archivo que falta…) para mostrar en la interfaz
        self.reloj = datetime.datetime.now   # se cambia en las pruebas
        self._horas = set()    # (id de cue, fecha) ya disparadas por hora: una vez por día

    def usar(self, espectaculo):
        self.espectaculo = espectaculo
        self.reiniciar()

    @property
    def cues(self):
        return self.espectaculo.secuencia if self.espectaculo else []

    def reiniciar(self):
        self.actual = 0
        self.espera = None
        self.disparos = {}

    def cue_actual(self):
        cues = self.cues
        return cues[self.actual] if 0 <= self.actual < len(cues) else None

    # ── Control ──

    def go(self):
        """Dispara la cue en espera. Devuelve la cue o None si la lista terminó."""
        if self.actual >= len(self.cues):
            return None
        return self._disparar(self.actual)

    def seleccionar(self, indice):
        self.actual = max(0, min(len(self.cues), indice))
        self.espera = None

    def anterior(self):
        self.seleccionar(self.actual - 1)

    def siguiente(self):
        self.seleccionar(self.actual + 1)

    def detener(self):
        self.espera = None
        self.reproductor.detener_todo()

    def _disparar(self, indice):
        cues = self.cues
        cue = cues[indice]
        self.espera = None
        self.error = None
        voz = None
        try:
            if cue["tipo"] == "sonido":
                sonido = self.espectaculo.sonido(cue["sonido"])
                if sonido is not None:
                    _, voz = self.reproductor.disparar(sonido, forzar_inicio=True)
            elif cue["tipo"] == "detener":
                self.reproductor.detener(cue["sonido"], cue.get("fade"))
            elif cue["tipo"] == "lista" and self.musica is not None:
                lista = self.espectaculo.lista(cue["lista"])
                if lista is not None and self.musica.reproducir(lista):
                    voz = self.musica.voz
                elif lista is not None:
                    self.error = f"Cue {indice + 1}: la lista «{lista['nombre']}» no tiene canciones"
            elif cue["tipo"] == "detener_lista" and self.musica is not None:
                self.musica.detener(cue.get("fade"))
            elif cue["tipo"] == "detener_todo":
                self.reproductor.detener_todo(cue.get("fade"))
        except ArchivoNoValido as e:
            self.error = f"Cue {indice + 1}: {e}"
        self.disparos[cue["id"]] = voz
        self.actual = indice + 1
        if self.actual < len(cues) and cues[self.actual]["continuar"] not in ("manual", "hora"):
            self.espera = {"indice": self.actual, "id": cues[self.actual]["id"], "voz": voz,
                           "desde": time.monotonic(), "listo": None}
        return cue

    def hora_de(self, cue):
        """Momento de hoy en que arranca una cue «a una hora» (o None)."""
        if cue is None or cue["continuar"] != "hora" or not cue.get("hora"):
            return None
        horas, minutos = (int(x) for x in cue["hora"].split(":"))
        return self.reloj().replace(hour=horas, minute=minutos, second=0, microsecond=0)

    def _tick_hora(self):
        cue = self.cue_actual()
        momento = self.hora_de(cue)
        if momento is None:
            return None
        ahora = self.reloj()
        marca = (cue["id"], momento.date())
        # Solo dentro del minuto: si se llegó a esta cue más tarde, espera a GO.
        if momento <= ahora < momento + datetime.timedelta(minutes=1) and marca not in self._horas:
            self._horas.add(marca)
            return self._disparar(self.actual)
        return None

    def tick(self):
        """Llamado varias veces por segundo: dispara las continuaciones automáticas. Devuelve la cue disparada."""
        por_hora = self._tick_hora()
        if por_hora is not None:
            return por_hora
        espera = self.espera
        if not espera:
            return None
        cues = self.cues
        if espera["indice"] >= len(cues) or cues[espera["indice"]]["id"] != espera["id"]:
            self.espera = None  # la lista cambió mientras esperaba
            return None
        cue = cues[espera["indice"]]
        ahora = time.monotonic()
        if cue["continuar"] == "con_anterior":
            listo = espera["desde"]
        else:
            voz = espera["voz"]
            if voz is not None and voz.estado != "terminada":
                return None
            if espera["listo"] is None:
                espera["listo"] = ahora
            listo = espera["listo"]
        if ahora >= listo + float(cue["espera"] or 0):
            return self._disparar(espera["indice"])
        return None

    def falta_hora(self):
        """Segundos hasta que la cue en espera arranque sola por la hora (None si no es «a una hora» o ya pasó)."""
        momento = self.hora_de(self.cue_actual())
        if momento is None:
            return None
        falta = (momento - self.reloj()).total_seconds()
        return falta if falta > -60 else None

    def falta(self):
        """Segundos que faltan para la continuación automática (None si espera a que termine algo)."""
        espera = self.espera
        if not espera or espera["indice"] >= len(self.cues):
            return None
        cue = self.cues[espera["indice"]]
        inicio = espera["desde"] if cue["continuar"] == "con_anterior" else espera["listo"]
        if inicio is None:
            return None
        return max(0.0, inicio + float(cue["espera"] or 0) - time.monotonic())

    def estado_cue(self, cue):
        """«sonando», «hecha», «espera» (la próxima) o None."""
        indice = next((i for i, c in enumerate(self.cues) if c["id"] == cue["id"]), -1)
        if cue["id"] in self.disparos:
            voz = self.disparos[cue["id"]]
            if voz is not None and voz.estado != "terminada":
                return "sonando"
            if indice < self.actual:
                return "hecha"
        if indice == self.actual:
            return "espera"
        return None
