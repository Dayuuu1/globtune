"""Registro del evento: qué sonó, cuándo y cómo se disparó.

Un archivo CSV por día en Documentos/GlobTune/Registros (separado por «;» y con BOM, así Excel en
español lo abre bien). Sirve para el informe al cliente y para declarar la música usada. La
escritura va por un hilo aparte: anotar nunca demora un disparo.
"""

import csv
import datetime
import os
import queue
import threading

from . import config

COLUMNAS = ["Fecha", "Hora", "Evento", "Sonido", "Archivo", "Origen", "Detalle", "Espectáculo"]
EVENTOS = {
    "disparo": "Disparo",
    "detenido": "Detenido",
    "pausado": "Pausa",
    "reanudado": "Reanudado",
    "detener_todo": "Detener todo",
    "pausa_general": "Pausar todo",
    "cue": "Cue",
    "musica": "Música",
    "bloqueo": "Bloqueo",
    "audio": "Audio",
    "espectaculo": "Espectáculo",
}


class Registro:
    def __init__(self, carpeta=None, activo=True):
        self.carpeta = carpeta or config.REGISTROS_DIR
        self.activo = activo
        self.recientes = []          # últimas anotaciones de esta sesión (para verlas en la app)
        self._cola = queue.Queue()
        self._hilo = threading.Thread(target=self._escribir, daemon=True, name="GlobTune-registro")
        self._hilo.start()

    def archivo(self, fecha=None):
        fecha = fecha or datetime.date.today()
        return os.path.join(self.carpeta, f"GlobTune {fecha.isoformat()}.csv")

    def anotar(self, evento, sonido="", archivo="", origen="", detalle="", espectaculo=""):
        if not self.activo:
            return
        ahora = datetime.datetime.now()
        fila = [ahora.strftime("%Y-%m-%d"), ahora.strftime("%H:%M:%S"), EVENTOS.get(evento, evento), sonido,
                os.path.basename(archivo or ""), origen, detalle, espectaculo]
        self.recientes.append(fila)
        del self.recientes[:-500]
        self._cola.put(fila)

    def esperar(self, segundos=2.0):
        """Espera a que se escriba lo pendiente (al cerrar la app y en las pruebas)."""
        fin = threading.Event()
        self._cola.put(fin)
        fin.wait(segundos)

    def _escribir(self):
        while True:
            fila = self._cola.get()
            if isinstance(fila, threading.Event):
                fila.set()
                continue
            try:
                ruta = self.archivo(datetime.date.fromisoformat(fila[0]))
                nuevo = not os.path.isfile(ruta)
                os.makedirs(os.path.dirname(ruta), exist_ok=True)
                with open(ruta, "a", newline="", encoding="utf-8-sig" if nuevo else "utf-8") as f:
                    escritor = csv.writer(f, delimiter=";")
                    if nuevo:
                        escritor.writerow(COLUMNAS)
                    escritor.writerow(fila)
            except OSError:
                pass  # sin disco o sin permiso: el show sigue igual


def leer(ruta, maximo=2000):
    """Filas de un archivo de registro (sin la cabecera), las últimas `maximo`."""
    try:
        with open(ruta, newline="", encoding="utf-8-sig") as f:
            filas = list(csv.reader(f, delimiter=";"))
    except OSError:
        return []
    return filas[1:][-maximo:]
