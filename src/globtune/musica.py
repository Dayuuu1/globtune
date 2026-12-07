"""Listas de música de fondo: canciones una tras otra con fundido cruzado.

Cada canción suena como una voz más del mezclador, marcada como «música de fondo»: baja sola
mientras suena un anuncio y se detiene con «Detener todo». Cuando a la canción le quedan los
segundos del fundido, empieza la siguiente subiendo mientras la anterior baja.
"""

import random

from .analisis import ArchivoNoValido

PREFIJO = "lista:"   # sonido_id de las voces de las listas (no chocan con los pads)


class ListaMusica:
    def __init__(self, reproductor):
        self.reproductor = reproductor
        self.lista = None          # la lista que suena (dict del espectáculo)
        self.orden = []            # índices de pistas en el orden en que van a sonar
        self.posicion = 0          # lugar en `orden` de la canción actual
        self.voz = None
        self.saliente = None       # la canción anterior mientras se funde
        self.error = None
        self.al_cambiar = None     # función(lista, pista) cuando empieza una canción (registro, interfaz)

    # ── Estado ──

    @property
    def activa(self):
        return self.lista is not None

    @property
    def pista(self):
        if not self.activa or not self.orden:
            return None
        indice = self.orden[self.posicion % len(self.orden)]
        pistas = self.lista["pistas"]
        return pistas[indice] if indice < len(pistas) else None

    def siguiente_pista(self):
        if not self.activa or not self.orden:
            return None
        if self.posicion + 1 >= len(self.orden) and not self.lista["repetir"]:
            return None
        indice = self.orden[(self.posicion + 1) % len(self.orden)]
        pistas = self.lista["pistas"]
        return pistas[indice] if indice < len(pistas) else None

    @property
    def pausada(self):
        return self.voz is not None and self.voz.estado in ("pausada", "pausando")

    def estado(self):
        pista = self.pista
        if pista is None:
            return None
        voz = self.voz
        siguiente = self.siguiente_pista()
        return {"lista": self.lista["nombre"], "lista_id": self.lista["id"], "pista": pista["nombre"],
                "pista_id": pista["id"], "numero": self.posicion % max(1, len(self.orden)) + 1,
                "total": len(self.orden), "posicion": voz.posicion if voz else 0.0,
                "duracion": voz.duracion if voz else 0.0, "progreso": voz.progreso if voz else 0.0,
                "pausada": self.pausada, "siguiente": siguiente["nombre"] if siguiente else None,
                "atenuada": bool(voz and voz.atenuada)}

    # ── Control ──

    def reproducir(self, lista, desde=None):
        """Empieza la lista (o salta a la pista `desde`, su id). Devuelve False si no tiene canciones."""
        if not lista or not lista["pistas"]:
            return False
        misma = self.activa and self.lista["id"] == lista["id"]
        self.lista = lista
        elegido = next((i for i, p in enumerate(lista["pistas"]) if p["id"] == desde), 0)
        self._ordenar(elegido)
        return self._empezar(cruzar=misma or self.voz is not None)

    def siguiente(self):
        if not self.activa:
            return False
        if self.posicion + 1 >= len(self.orden):
            if not self.lista["repetir"]:
                self.detener()
                return False
            self._nueva_vuelta()
        else:
            self.posicion += 1
        return self._empezar(cruzar=True)

    def anterior(self):
        if not self.activa:
            return False
        if self.voz is not None and self.voz.posicion > 4.0:  # como en un reproductor: vuelve al principio
            return self._empezar(cruzar=False)
        self.posicion = max(0, self.posicion - 1)
        return self._empezar(cruzar=True)

    def pausar(self):
        """Pausa o reanuda la canción actual. Devuelve True si quedó en pausa."""
        if self.voz is None:
            return False
        if self.pausada:
            self.voz.reanudar()
            return False
        self.voz.pausar()
        return True

    def detener(self, fade=None):
        if self.voz is not None:
            self.voz.detener(self.lista["fundido"] if fade is None and self.lista else (fade or 0.5))
        self.lista = None
        self.voz = None
        self.saliente = None
        self.orden = []

    def actualizar_lista(self, lista):
        """La lista se editó (o se deshizo un cambio): mantiene lo que suena si la canción sigue en ella."""
        if not self.activa or lista is None or lista["id"] != self.lista["id"]:
            if self.activa and lista is None:
                self.detener()
            return
        actual = self.pista
        self.lista = lista
        ids = [p["id"] for p in lista["pistas"]]
        if not ids:
            self.detener()
            return
        self._ordenar(ids.index(actual["id"]) if actual is not None and actual["id"] in ids else 0)
        if self.voz is not None:
            self.voz.ganancia = self._ganancia()
            self.voz.canal = int(lista.get("salida") or 0)

    # ── Bucle ──

    def tick(self):
        """Llamado varias veces por segundo: encadena las canciones. Devuelve la pista nueva si empezó una."""
        if not self.activa or self.voz is None:
            return None
        voz = self.voz
        if voz.estado == "deteniendo" or (voz.estado == "terminada" and voz.restante > 1.0):
            # La detuvo alguien más («Detener todo», el panel o un cue): la lista termina.
            self.lista = None
            self.voz = None
            self.orden = []
            return None
        if voz.estado in ("pausada", "pausando"):
            return None
        fundido = float(self.lista["fundido"])
        if voz.estado == "terminada" or voz.restante <= max(0.05, fundido):
            if self.posicion + 1 >= len(self.orden) and not self.lista["repetir"]:
                if voz.estado == "terminada":
                    self.lista = None
                    self.voz = None
                return None
            if self.siguiente():
                return self.pista
        return None

    # ── Interno ──

    def _ordenar(self, elegido):
        """Orden de esta vuelta con la pista `elegido` como actual.

        En orden normal sigue la lista desde ahí (la 2 va seguida de la 3); en aleatorio, la elegida
        va primero y el resto mezclado.
        """
        indices = list(range(len(self.lista["pistas"])))
        if self.lista["aleatorio"]:
            indices.remove(elegido)
            random.shuffle(indices)
            self.orden = [elegido, *indices]
            self.posicion = 0
        else:
            self.orden = indices
            self.posicion = elegido

    def _nueva_vuelta(self):
        ultimo = self.orden[-1] if self.orden else None
        indices = list(range(len(self.lista["pistas"])))
        if self.lista["aleatorio"]:
            random.shuffle(indices)
            if len(indices) > 1 and indices[0] == ultimo:  # que no se repita la misma canción seguida
                indices[0], indices[-1] = indices[-1], indices[0]
        self.orden = indices
        self.posicion = 0

    def _ganancia(self):
        from .utils import db_a_lineal
        return db_a_lineal(self.lista["ganancia_db"])

    def _empezar(self, cruzar):
        """Pone a sonar la pista actual. Si `cruzar`, la anterior baja mientras esta sube."""
        lista = self.lista
        fundido = float(lista["fundido"])
        for _ in range(len(self.orden)):
            pista = self.pista
            sonido = {"id": f"{PREFIJO}{lista['id']}:{pista['id']}", "nombre": pista["nombre"],
                      "archivo": pista["archivo"], "color": "violeta", "ganancia_db": lista["ganancia_db"],
                      "pan": 0.0, "fade_entrada": fundido if cruzar and self.voz is not None else 0.3,
                      "fade_salida": fundido, "inicio": 0.0, "fin": None, "bucle": False, "modo": "superponer",
                      "grupo": 0, "musica": True, "atenua": False, "salida": int(lista.get("salida") or 0)}
            try:
                nueva = self.reproductor.voz_suelta(sonido)
            except ArchivoNoValido as e:
                self.error = f"«{pista['nombre']}»: {e}"
                if self.posicion + 1 >= len(self.orden):
                    break
                self.posicion += 1  # salta la canción que no se puede leer
                continue
            anterior = self.voz
            if anterior is not None and anterior.viva:
                anterior.detener(fundido if cruzar else 0.3)
            self.saliente = anterior
            self.voz = nueva
            self.error = None
            if self.al_cambiar:
                self.al_cambiar(lista, pista)
            return True
        self.detener(0.3)
        return False
