"""Biblioteca de espectáculos: los que el usuario abrió y los que hay en Documentos › GlobTune › Espectáculos.

Lee de cada archivo solo lo que muestra la pantalla de inicio (nombre, cantidades, archivos que
faltan y los colores del primer banco para la portada) sin abrirlo, y lo recuerda mientras el
archivo no cambie. No usa la interfaz: sirve igual para la versión de Android.
"""

import os

from . import config
from .utils import leer_json

_FICHAS = {}  # ruta normalizada → (firma del archivo, ficha)


def _clave(ruta):
    return os.path.normcase(os.path.abspath(ruta))


def _firma(ruta):
    try:
        datos = os.stat(ruta)
    except OSError:
        return None
    return datos.st_mtime_ns, datos.st_size


def _nombre_archivo(ruta):
    return os.path.splitext(os.path.basename(ruta))[0]


def ficha(ruta):
    """Resumen de un espectáculo para su tarjeta.

    `existe` es False si el archivo ya no está; `valido`, False si no es un espectáculo de GlobTune.
    """
    firma = _firma(ruta)
    if firma is None:
        return {"ruta": ruta, "existe": False, "valido": False, "nombre": _nombre_archivo(ruta), "modificado": 0.0,
                "sonidos": 0, "bancos": 0, "cues": 0, "listas": 0, "pistas": 0, "faltan": 0, "portada": None,
                "demo": False}
    guardada = _FICHAS.get(_clave(ruta))
    if guardada and guardada[0] == firma:
        return guardada[1]
    datos = leer_json(ruta, {})
    valido = isinstance(datos, dict) and datos.get("app") == config.APP_NOMBRE
    datos = datos if valido else {}
    carpeta = os.path.dirname(os.path.abspath(ruta))
    bancos = [b for b in datos.get("bancos") or [] if isinstance(b, dict)]
    sonidos = [s for b in bancos for s in b.get("sonidos") or [] if isinstance(s, dict)]
    listas = [lista for lista in datos.get("listas") or [] if isinstance(lista, dict)]
    pistas = [p for lista in listas for p in lista.get("pistas") or [] if isinstance(p, dict)]
    faltan = 0
    for elemento in sonidos + pistas:
        archivo = elemento.get("archivo") or ""
        if archivo and not os.path.isabs(archivo):
            archivo = os.path.join(carpeta, archivo)
        if not archivo or not os.path.isfile(archivo):
            faltan += 1
    portada = None
    if bancos:
        primero = bancos[0]
        try:
            portada = {"columnas": int(primero.get("columnas") or 6), "filas": int(primero.get("filas") or 4),
                       "pads": {int(s.get("pos", 0)): s.get("color") or "violeta" for s in primero.get("sonidos") or []
                                if isinstance(s, dict)}}
        except (TypeError, ValueError):
            portada = None
    resultado = {
        "ruta": ruta, "existe": True, "valido": valido,
        "nombre": datos.get("nombre") or _nombre_archivo(ruta),
        "modificado": firma[0] / 1e9,
        "sonidos": len(sonidos), "bancos": len(bancos), "cues": len(datos.get("secuencia") or []),
        "listas": len(listas), "pistas": len(pistas), "faltan": faltan, "portada": portada,
        "demo": _clave(ruta) == _clave(config.DEMO_ESPECTACULO),
    }
    _FICHAS[_clave(ruta)] = (firma, resultado)
    return resultado


def _en_carpeta(carpeta):
    """Archivos de espectáculo en la carpeta y en sus subcarpetas directas (una por espectáculo)."""
    encontrados = []
    try:
        entradas = list(os.scandir(carpeta))
    except OSError:
        return encontrados
    for entrada in entradas:
        try:
            if entrada.is_file() and entrada.name.lower().endswith(config.EXTENSION):
                encontrados.append(entrada.path)
            elif entrada.is_dir():
                encontrados.extend(sub.path for sub in os.scandir(entrada.path)
                                   if sub.is_file() and sub.name.lower().endswith(config.EXTENSION))
        except OSError:
            continue
    return encontrados


def buscar(recientes, carpeta=None):
    """Fichas de los recientes y de los espectáculos de la carpeta, sin repetir, del último modificado al más viejo.

    Cada ficha trae además `reciente` (está en la lista de recientes) y `en_carpeta` (está en la carpeta de
    espectáculos: quitarlo de recientes no lo saca de la biblioteca). Un archivo de la carpeta que no es un
    espectáculo válido no se lista; un reciente que ya no está o está dañado, sí (para poder quitarlo).
    """
    carpeta = carpeta or config.ESPECTACULOS_DIR
    de_carpeta = {_clave(r): r for r in _en_carpeta(carpeta)}
    vistas = set()
    fichas = []
    for ruta, reciente in [(r, True) for r in recientes] + [(r, False) for r in de_carpeta.values()]:
        clave = _clave(ruta)
        if clave in vistas:
            continue
        vistas.add(clave)
        datos = ficha(ruta)
        if not reciente and not datos["valido"]:
            continue
        fichas.append({**datos, "reciente": reciente, "en_carpeta": clave in de_carpeta})
    fichas.sort(key=lambda f: f["modificado"], reverse=True)
    return fichas
