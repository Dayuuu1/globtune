"""Espectáculo de GlobTune: bancos de pads con sonidos, lista de cues y paquetes para llevar a otra PC.

Se guarda como JSON (.globtune). Las rutas de los audios que están dentro de la carpeta del
espectáculo se guardan relativas, así la carpeta completa se puede copiar a otra computadora.
Un paquete (.gtpack) es un ZIP con el espectáculo y todos sus audios.
"""

import copy
import os
import zipfile

from . import config
from .utils import ahora_iso, guardar_json, leer_json, nombre_desde_archivo, nombre_seguro, nuevo_id, ruta_disponible

FORMATO = 1

COLORES = ["violeta", "indigo", "azul", "cian", "turquesa", "verde", "lima", "amarillo", "naranja", "rojo", "rosa",
           "gris"]
MODOS = {
    "reiniciar": "Reiniciar",
    "alternar": "Play / Stop",
    "pausar": "Play / Pausa",
    "superponer": "Superponer",
}
DESCRIPCION_MODOS = {
    "reiniciar": "Cada toque lo empieza de nuevo desde el principio.",
    "alternar": "Un toque lo inicia y el siguiente lo detiene (con su fundido de salida).",
    "pausar": "Un toque lo inicia y el siguiente lo pausa; otro toque sigue donde quedó.",
    "superponer": "Cada toque suma una copia nueva encima de las que ya suenan (aplausos, risas).",
}
CONTINUAR = {
    "manual": "Con GO",
    "con_anterior": "Junto con la anterior",
    "al_terminar": "Al terminar la anterior",
    "hora": "A una hora",
}
TIPOS_CUE = {
    "sonido": "Reproducir un sonido",
    "detener": "Detener un sonido",
    "lista": "Reproducir una lista de música",
    "detener_lista": "Detener la lista de música",
    "detener_todo": "Detener todo",
}

SONIDO_DEFECTO = {
    "nombre": "Sonido",
    "archivo": "",
    "color": "violeta",
    "pos": 0,
    "ganancia_db": 0.0,
    "pan": 0.0,
    "fade_entrada": 0.0,
    "fade_salida": 0.0,
    "inicio": 0.0,
    "fin": None,
    "bucle": False,
    "modo": "reiniciar",
    "grupo": 0,          # grupo exclusivo: al sonar uno, los demás del grupo se detienen (con su fundido)
    "atajo": "",
    "midi": "",          # nota, CC o programa del controlador MIDI que lo dispara («N1:60»)
    "salida": 0,         # par de salida: 0 = 1-2, 1 = 3-4… (con una interfaz de varios canales)
    "musica": False,     # música de fondo: baja sola mientras suena un anuncio
    "atenua": False,     # anuncio: baja la música de fondo mientras suena
    "notas": "",
}
BANCO_DEFECTO = {"nombre": "Banco", "columnas": 6, "filas": 4, "sonidos": [], "ganancia_db": 0.0}
CUE_DEFECTO = {"tipo": "sonido", "sonido": None, "lista": None, "nota": "", "continuar": "manual", "espera": 0.0,
               "fade": None, "hora": ""}   # hora: «HH:MM» para las cues que arrancan solas a una hora
LISTA_DEFECTO = {"nombre": "Música", "pistas": [], "fundido": 4.0, "aleatorio": False, "repetir": True,
                 "ganancia_db": 0.0, "salida": 0}

LIMITES_GRILLA = {"columnas": (2, 10), "filas": (1, 8)}


class EspectaculoNoValido(Exception):
    """El archivo no es un espectáculo de GlobTune (o está dañado)."""


def _normalizar_sonido(datos):
    sonido = {**SONIDO_DEFECTO, **{k: v for k, v in datos.items() if k in SONIDO_DEFECTO or k == "id"}}
    sonido["id"] = sonido.get("id") or nuevo_id("s")
    if sonido["color"] not in COLORES:
        sonido["color"] = "violeta"
    if sonido["modo"] not in MODOS:
        sonido["modo"] = "reiniciar"
    for clave in ("ganancia_db", "pan", "fade_entrada", "fade_salida", "inicio"):
        try:
            sonido[clave] = float(sonido[clave] or 0)
        except (TypeError, ValueError):
            sonido[clave] = 0.0
    sonido["pan"] = max(-1.0, min(1.0, sonido["pan"]))
    try:
        sonido["salida"] = max(0, min(7, int(sonido["salida"] or 0)))
    except (TypeError, ValueError):
        sonido["salida"] = 0
    sonido["ganancia_db"] = max(-60.0, min(24.0, sonido["ganancia_db"]))
    try:
        sonido["fin"] = float(sonido["fin"]) if sonido["fin"] is not None else None
    except (TypeError, ValueError):
        sonido["fin"] = None
    sonido["pos"] = max(0, int(sonido["pos"] or 0))
    sonido["grupo"] = max(0, int(sonido["grupo"] or 0))
    return sonido


def _normalizar_lista(datos, carpeta=None):
    lista = {**LISTA_DEFECTO, **{k: v for k, v in datos.items() if k in LISTA_DEFECTO or k == "id"}}
    lista["id"] = lista.get("id") or nuevo_id("l")
    for clave, minimo, maximo in (("fundido", 0.0, 15.0), ("ganancia_db", -40.0, 12.0)):
        try:
            lista[clave] = max(minimo, min(maximo, float(lista[clave])))
        except (TypeError, ValueError):
            lista[clave] = LISTA_DEFECTO[clave]
    lista["aleatorio"] = bool(lista["aleatorio"])
    lista["repetir"] = bool(lista["repetir"])
    try:
        lista["salida"] = max(0, min(7, int(lista["salida"] or 0)))
    except (TypeError, ValueError):
        lista["salida"] = 0
    pistas = []
    for p in lista["pistas"] or []:
        archivo = p.get("archivo") or ""
        if archivo and not os.path.isabs(archivo) and carpeta:
            archivo = os.path.normpath(os.path.join(carpeta, archivo))
        pistas.append({"id": p.get("id") or nuevo_id("p"), "archivo": archivo,
                       "nombre": p.get("nombre") or nombre_desde_archivo(archivo)})
    lista["pistas"] = pistas
    return lista


def _normalizar_cue(datos):
    cue = {**CUE_DEFECTO, **{k: v for k, v in datos.items() if k in CUE_DEFECTO or k == "id"}}
    cue["id"] = cue.get("id") or nuevo_id("c")
    if cue["tipo"] not in TIPOS_CUE:
        cue["tipo"] = "sonido"
    if cue["continuar"] not in CONTINUAR:
        cue["continuar"] = "manual"
    try:
        cue["espera"] = max(0.0, float(cue["espera"] or 0))
    except (TypeError, ValueError):
        cue["espera"] = 0.0
    cue["hora"] = hora_valida(cue["hora"])
    if cue["continuar"] == "hora" and not cue["hora"]:
        cue["continuar"] = "manual"
    return cue


def hora_valida(texto):
    """«20:30» (o «8:5», «0830», «20.30») como «HH:MM»; "" si no es una hora."""
    texto = str(texto or "").strip().replace(".", ":").replace("h", ":")
    if ":" not in texto and texto.isdigit() and len(texto) in (3, 4):
        texto = f"{texto[:-2]}:{texto[-2:]}"
    partes = texto.split(":")
    if len(partes) != 2 or not all(p.strip().isdigit() for p in partes):
        return ""
    horas, minutos = int(partes[0]), int(partes[1])
    if not (0 <= horas < 24 and 0 <= minutos < 60):
        return ""
    return f"{horas:02d}:{minutos:02d}"


class Espectaculo:
    def __init__(self, ruta=None, datos=None):
        datos = datos or {}
        self.ruta = ruta
        self.nombre = datos.get("nombre") or "Espectáculo sin título"
        self.notas = datos.get("notas", "")
        self.creado = datos.get("creado") or ahora_iso()
        self.modificado = datos.get("modificado") or self.creado
        carpeta = self.carpeta
        self.bancos = []
        for banco in datos.get("bancos") or [{**BANCO_DEFECTO, "nombre": "Banco 1"}]:
            nuevo = {**BANCO_DEFECTO, **{k: v for k, v in banco.items() if k in BANCO_DEFECTO or k == "id"}}
            nuevo["id"] = nuevo.get("id") or nuevo_id("b")
            nuevo["columnas"] = max(LIMITES_GRILLA["columnas"][0], min(LIMITES_GRILLA["columnas"][1],
                                                                      int(nuevo["columnas"])))
            nuevo["filas"] = max(LIMITES_GRILLA["filas"][0], min(LIMITES_GRILLA["filas"][1], int(nuevo["filas"])))
            try:
                nuevo["ganancia_db"] = max(-60.0, min(12.0, float(nuevo["ganancia_db"] or 0)))
            except (TypeError, ValueError):
                nuevo["ganancia_db"] = 0.0
            sonidos = []
            for s in banco.get("sonidos", []):
                sonido = _normalizar_sonido(s)
                if sonido["archivo"] and not os.path.isabs(sonido["archivo"]) and carpeta:
                    sonido["archivo"] = os.path.normpath(os.path.join(carpeta, sonido["archivo"]))
                sonidos.append(sonido)
            nuevo["sonidos"] = sonidos
            self.bancos.append(nuevo)
            self._acomodar(len(self.bancos) - 1)
        self.listas = [_normalizar_lista(lista, carpeta) for lista in datos.get("listas", [])]
        ids = {s["id"] for _, s in self.sonidos()}
        listas = {lista["id"] for lista in self.listas}
        self.secuencia = [_normalizar_cue(c) for c in datos.get("secuencia", [])
                          if c.get("tipo") in ("detener_todo", "detener_lista") or c.get("sonido") in ids
                          or (c.get("tipo") == "lista" and c.get("lista") in listas)]
        self.version = 0  # sube con cada cambio (la interfaz guarda y repinta cuando cambia)

    # ── Archivo ──

    @property
    def carpeta(self):
        return os.path.dirname(os.path.abspath(self.ruta)) if self.ruta else None

    @classmethod
    def nuevo(cls, nombre, ruta=None):
        if ruta is None:
            carpeta = os.path.join(config.ESPECTACULOS_DIR, nombre_seguro(nombre, "Espectáculo"))
            carpeta = ruta_disponible(carpeta)
            ruta = os.path.join(carpeta, nombre_seguro(nombre, "Espectáculo") + config.EXTENSION)
        espectaculo = cls(ruta, {"nombre": nombre})
        espectaculo.guardar()
        return espectaculo

    @classmethod
    def cargar(cls, ruta):
        datos = leer_json(ruta, {})
        if not datos or datos.get("app") != config.APP_NOMBRE:
            raise EspectaculoNoValido("No es un espectáculo de GlobTune o el archivo está dañado")
        return cls(ruta, datos)

    def _relativa(self, ruta, carpeta):
        if not ruta or not carpeta:
            return ruta
        try:
            if os.path.commonpath([os.path.abspath(ruta), carpeta]) == carpeta:
                return os.path.relpath(ruta, carpeta).replace("\\", "/")
        except ValueError:  # otra unidad de disco
            pass
        return ruta

    def a_dict(self, carpeta=None):
        carpeta = carpeta or self.carpeta
        bancos = []
        for banco in self.bancos:
            copia = copy.deepcopy(banco)
            for sonido in copia["sonidos"]:
                sonido["archivo"] = self._relativa(sonido["archivo"], carpeta)
            bancos.append(copia)
        listas = copy.deepcopy(self.listas)
        for lista in listas:
            for pista in lista["pistas"]:
                pista["archivo"] = self._relativa(pista["archivo"], carpeta)
        return {"app": config.APP_NOMBRE, "formato": FORMATO, "version_app": config.APP_VERSION,
                "nombre": self.nombre, "notas": self.notas, "creado": self.creado, "modificado": ahora_iso(),
                "bancos": bancos, "secuencia": copy.deepcopy(self.secuencia), "listas": listas}

    def guardar(self, ruta=None):
        if ruta:
            self.ruta = ruta
        if not self.ruta:
            raise ValueError("El espectáculo no tiene ruta")
        datos = self.a_dict()
        guardar_json(self.ruta, datos)
        self.modificado = datos["modificado"]

    def cambio(self):
        self.version += 1

    # ── Deshacer ──

    def instantanea(self):
        """Foto del contenido editable (rutas absolutas) para deshacer y rehacer."""
        return copy.deepcopy({"nombre": self.nombre, "notas": self.notas, "bancos": self.bancos,
                              "secuencia": self.secuencia, "listas": self.listas})

    def restaurar(self, foto):
        foto = copy.deepcopy(foto)
        self.nombre = foto["nombre"]
        self.notas = foto["notas"]
        self.bancos = foto["bancos"]
        self.secuencia = foto["secuencia"]
        self.listas = foto.get("listas", [])
        self.cambio()

    # ── Sonidos ──

    def sonidos(self):
        """(índice de banco, sonido) de todo el espectáculo."""
        for i, banco in enumerate(self.bancos):
            for sonido in banco["sonidos"]:
                yield i, sonido

    def sonido(self, sid):
        return next((s for _, s in self.sonidos() if s["id"] == sid), None)

    def ubicacion(self, sid):
        return next(((i, s) for i, s in self.sonidos() if s["id"] == sid), (None, None))

    def en_posicion(self, banco, pos):
        return next((s for s in self.bancos[banco]["sonidos"] if s["pos"] == pos), None)

    def capacidad(self, banco):
        return self.bancos[banco]["columnas"] * self.bancos[banco]["filas"]

    def posicion_libre(self, banco, desde=0):
        ocupadas = {s["pos"] for s in self.bancos[banco]["sonidos"]}
        pos = desde
        while pos in ocupadas:
            pos += 1
        return pos

    def _acomodar(self, banco):
        """Si hay pads fuera de la grilla, agrega filas (hasta el máximo) y reubica los que no entran."""
        datos = self.bancos[banco]
        if not datos["sonidos"]:
            return
        columnas = datos["columnas"]
        maximo = max(s["pos"] for s in datos["sonidos"])
        filas_necesarias = maximo // columnas + 1
        if filas_necesarias > datos["filas"]:
            datos["filas"] = min(LIMITES_GRILLA["filas"][1], filas_necesarias)
        capacidad = self.capacidad(banco)
        for sonido in sorted(datos["sonidos"], key=lambda s: s["pos"]):
            if sonido["pos"] >= capacidad:
                libre = self.posicion_libre(banco)
                sonido["pos"] = libre
        while max(s["pos"] for s in datos["sonidos"]) >= self.capacidad(banco) and datos["columnas"] < \
                LIMITES_GRILLA["columnas"][1]:
            datos["columnas"] += 1

    def agregar_sonido(self, banco, archivo, pos=None, **datos):
        """Crea un pad con el archivo en la primera posición libre (o en `pos`)."""
        if pos is None or self.en_posicion(banco, pos):
            pos = self.posicion_libre(banco, pos or 0)
        sonido = _normalizar_sonido({"nombre": nombre_desde_archivo(archivo), "archivo": os.path.abspath(archivo),
                                     "pos": pos, **datos})
        sonido["id"] = nuevo_id("s")
        self.bancos[banco]["sonidos"].append(sonido)
        self._acomodar(banco)
        self.cambio()
        return sonido

    def actualizar_sonido(self, sid, **cambios):
        sonido = self.sonido(sid)
        if sonido is None:
            return None
        cambios.pop("id", None)
        sonido.update(cambios)
        sonido.update(_normalizar_sonido(sonido))
        self.cambio()
        return sonido

    def quitar_sonido(self, sid):
        for banco in self.bancos:
            banco["sonidos"] = [s for s in banco["sonidos"] if s["id"] != sid]
        self.secuencia = [c for c in self.secuencia if c["sonido"] != sid or c["tipo"] == "detener_todo"]
        self.cambio()

    def mover(self, sid, banco_destino, pos_destino):
        """Mueve un pad; si el lugar está ocupado, los dos pads se intercambian."""
        banco_origen, sonido = self.ubicacion(sid)
        if sonido is None:
            return
        ocupante = self.en_posicion(banco_destino, pos_destino)
        if ocupante is sonido:
            return
        if ocupante is not None:
            if banco_origen == banco_destino:
                ocupante["pos"] = sonido["pos"]
            else:
                ocupante["pos"] = sonido["pos"]
                self.bancos[banco_destino]["sonidos"].remove(ocupante)
                self.bancos[banco_origen]["sonidos"].append(ocupante)
        if banco_origen != banco_destino:
            self.bancos[banco_origen]["sonidos"].remove(sonido)
            self.bancos[banco_destino]["sonidos"].append(sonido)
        sonido["pos"] = pos_destino
        self._acomodar(banco_destino)
        self.cambio()

    def mover_a_banco(self, sid, banco_destino):
        _, sonido = self.ubicacion(sid)
        if sonido is not None:
            self.mover(sid, banco_destino, self.posicion_libre(banco_destino))

    def duplicar(self, sid):
        banco, sonido = self.ubicacion(sid)
        if sonido is None:
            return None
        copia = {k: v for k, v in sonido.items() if k not in ("id", "pos", "atajo", "midi")}
        copia["nombre"] = sonido["nombre"] + " (copia)"
        return self.agregar_sonido(banco, sonido["archivo"], self.posicion_libre(banco, sonido["pos"]), **{
            k: v for k, v in copia.items() if k != "archivo"})

    def por_atajo(self, atajo):
        if not atajo:
            return None
        return next((s for _, s in self.sonidos() if s["atajo"] == atajo), None)

    def por_midi(self, clave):
        if not clave:
            return None
        return next((s for _, s in self.sonidos() if s["midi"] == clave), None)

    def faltantes(self):
        return [s for _, s in self.sonidos() if not s["archivo"] or not os.path.isfile(s["archivo"])]

    def pistas_faltantes(self):
        return [p for lista in self.listas for p in lista["pistas"] if not p["archivo"] or
                not os.path.isfile(p["archivo"])]

    def reubicar(self, carpeta):
        """Busca en `carpeta` (y subcarpetas) los audios que faltan, por nombre de archivo."""
        faltan = {}
        for sonido in self.faltantes() + self.pistas_faltantes():
            faltan.setdefault(os.path.basename(sonido["archivo"]).lower(), []).append(sonido)
        if not faltan:
            return 0
        encontrados = 0
        for raiz, _, archivos in os.walk(carpeta):
            for nombre in archivos:
                for sonido in faltan.pop(nombre.lower(), []):
                    sonido["archivo"] = os.path.join(raiz, nombre)
                    encontrados += 1
            if not faltan:
                break
        if encontrados:
            self.cambio()
        return encontrados

    def duracion_total(self, duraciones):
        return sum(duraciones.get(s["id"], 0) for _, s in self.sonidos())

    # ── Bancos ──

    def agregar_banco(self, nombre=None, columnas=None, filas=None):
        anterior = self.bancos[-1] if self.bancos else BANCO_DEFECTO
        self.bancos.append({"id": nuevo_id("b"), "nombre": nombre or f"Banco {len(self.bancos) + 1}",
                            "columnas": columnas or anterior["columnas"], "filas": filas or anterior["filas"],
                            "sonidos": [], "ganancia_db": 0.0})
        self.cambio()
        return len(self.bancos) - 1

    def quitar_banco(self, indice):
        if len(self.bancos) <= 1:
            return False
        ids = {s["id"] for s in self.bancos[indice]["sonidos"]}
        del self.bancos[indice]
        self.secuencia = [c for c in self.secuencia if c["sonido"] not in ids or c["tipo"] == "detener_todo"]
        self.cambio()
        return True

    def volumen_banco(self, indice, db):
        banco = self.bancos[indice]
        banco["ganancia_db"] = max(-60.0, min(12.0, round(float(db), 1)))
        self.cambio()
        return banco

    def configurar_banco(self, indice, nombre=None, columnas=None, filas=None):
        banco = self.bancos[indice]
        if nombre is not None:
            banco["nombre"] = nombre.strip() or banco["nombre"]
        if columnas is not None:
            banco["columnas"] = max(LIMITES_GRILLA["columnas"][0], min(LIMITES_GRILLA["columnas"][1], int(columnas)))
        if filas is not None:
            banco["filas"] = max(LIMITES_GRILLA["filas"][0], min(LIMITES_GRILLA["filas"][1], int(filas)))
        self._acomodar(indice)
        self.cambio()

    def mover_banco(self, origen, destino):
        destino = max(0, min(len(self.bancos) - 1, destino))
        banco = self.bancos.pop(origen)
        self.bancos.insert(destino, banco)
        self.cambio()
        return destino

    # ── Listas de música ──

    def lista(self, lid):
        return next((lista for lista in self.listas if lista["id"] == lid), None)

    def agregar_lista(self, nombre=None):
        lista = _normalizar_lista({"nombre": nombre or f"Lista {len(self.listas) + 1}"})
        self.listas.append(lista)
        self.cambio()
        return lista

    def actualizar_lista(self, lid, **cambios):
        lista = self.lista(lid)
        if lista is None:
            return None
        cambios.pop("id", None)
        cambios.pop("pistas", None)
        lista.update(_normalizar_lista({**lista, **cambios}))
        self.cambio()
        return lista

    def quitar_lista(self, lid):
        self.listas = [lista for lista in self.listas if lista["id"] != lid]
        self.secuencia = [c for c in self.secuencia if not (c["tipo"] == "lista" and c["lista"] == lid)]
        self.cambio()

    def agregar_pistas(self, lid, rutas):
        lista = self.lista(lid)
        if lista is None:
            return []
        nuevas = [{"id": nuevo_id("p"), "archivo": os.path.abspath(r), "nombre": nombre_desde_archivo(r)}
                  for r in rutas]
        lista["pistas"].extend(nuevas)
        self.cambio()
        return nuevas

    def quitar_pista(self, lid, pid):
        lista = self.lista(lid)
        if lista is not None:
            lista["pistas"] = [p for p in lista["pistas"] if p["id"] != pid]
            self.cambio()

    def mover_pista(self, lid, origen, destino):
        lista = self.lista(lid)
        if lista is None or not lista["pistas"]:
            return
        destino = max(0, min(len(lista["pistas"]) - 1, destino))
        lista["pistas"].insert(destino, lista["pistas"].pop(origen))
        self.cambio()

    # ── Secuencia ──

    def nombre_cue(self, cue):
        """Texto corto de lo que hace la cue («Aplausos», «Detener «Música»», «Lista «Cóctel»»)."""
        tipo = cue["tipo"]
        if tipo == "detener_todo":
            return "Detener todo"
        if tipo == "detener_lista":
            return "Detener la música"
        if tipo == "lista":
            lista = self.lista(cue["lista"])
            return f"Lista «{lista['nombre']}»" if lista else "(lista quitada)"
        sonido = self.sonido(cue["sonido"])
        nombre = sonido["nombre"] if sonido else "(sonido quitado)"
        return f"Detener «{nombre}»" if tipo == "detener" else nombre

    def agregar_cue(self, posicion=None, **datos):
        cue = _normalizar_cue(datos)
        cue["id"] = nuevo_id("c")
        if posicion is None or posicion >= len(self.secuencia):
            self.secuencia.append(cue)
        else:
            self.secuencia.insert(max(0, posicion), cue)
        self.cambio()
        return cue

    def actualizar_cue(self, cid, **cambios):
        cue = next((c for c in self.secuencia if c["id"] == cid), None)
        if cue is not None:
            cue.update(_normalizar_cue({**cue, **cambios}))
            self.cambio()
        return cue

    def quitar_cue(self, cid):
        self.secuencia = [c for c in self.secuencia if c["id"] != cid]
        self.cambio()

    def mover_cue(self, origen, destino):
        destino = max(0, min(len(self.secuencia) - 1, destino))
        cue = self.secuencia.pop(origen)
        self.secuencia.insert(destino, cue)
        self.cambio()

    # ── Paquetes ──

    def exportar_paquete(self, destino, progreso=None):
        """ZIP con el espectáculo y todos sus audios (los que faltan se omiten). Devuelve los omitidos."""
        datos = self.a_dict(carpeta="__paquete__")
        nombres = {}
        omitidos = []
        archivos = []
        originales = {s["id"]: s["archivo"] for _, s in self.sonidos()}
        originales.update({p["id"]: p["archivo"] for lista in self.listas for p in lista["pistas"]})
        elementos = [s for banco in datos["bancos"] for s in banco["sonidos"]]
        elementos += [p for lista in datos["listas"] for p in lista["pistas"]]
        for sonido in elementos:
            original = originales.get(sonido["id"])
            if not original or not os.path.isfile(original):
                omitidos.append(sonido["nombre"])
                continue
            clave = os.path.normcase(os.path.abspath(original))
            if clave not in nombres:
                base = nombre_seguro(os.path.basename(original), "audio.wav")
                candidato = base
                n = 2
                usados = set(nombres.values())
                while candidato.lower() in {u.lower() for u in usados}:
                    raiz, ext = os.path.splitext(base)
                    candidato = f"{raiz} ({n}){ext}"
                    n += 1
                nombres[clave] = candidato
                archivos.append((original, candidato))
            sonido["archivo"] = "audio/" + nombres[clave]
        temporal = destino + ".tmp"
        with zipfile.ZipFile(temporal, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as paquete:
            import json
            paquete.writestr("espectaculo.json", json.dumps(datos, ensure_ascii=False, indent=2))
            for i, (original, nombre) in enumerate(archivos):
                paquete.write(original, "audio/" + nombre)
                if progreso:
                    progreso(i + 1, len(archivos))
        os.replace(temporal, destino)
        return omitidos

    @classmethod
    def importar_paquete(cls, ruta_paquete, carpeta_destino=None):
        """Descomprime el paquete en Documentos/GlobTune/Espectáculos/<nombre> y abre el espectáculo."""
        import json
        try:
            with zipfile.ZipFile(ruta_paquete) as paquete:
                datos = json.loads(paquete.read("espectaculo.json").decode("utf-8"))
                if datos.get("app") != config.APP_NOMBRE:
                    raise EspectaculoNoValido("El paquete no es de GlobTune")
                nombre = nombre_seguro(datos.get("nombre"), "Espectáculo")
                carpeta = ruta_disponible(carpeta_destino or os.path.join(config.ESPECTACULOS_DIR, nombre))
                os.makedirs(os.path.join(carpeta, "audio"), exist_ok=True)
                for miembro in paquete.infolist():
                    partes = miembro.filename.replace("\\", "/").split("/")
                    # Solo «audio/<archivo>»: nada de rutas que salgan de la carpeta.
                    if len(partes) != 2 or partes[0] != "audio" or not partes[1] or miembro.is_dir():
                        continue
                    destino = os.path.join(carpeta, "audio", nombre_seguro(partes[1], "audio"))
                    with paquete.open(miembro) as origen, open(destino, "wb") as salida:
                        while True:
                            bloque = origen.read(1024 * 1024)
                            if not bloque:
                                break
                            salida.write(bloque)
        except (zipfile.BadZipFile, KeyError, ValueError) as e:
            raise EspectaculoNoValido("El paquete está dañado o no es de GlobTune") from e
        elementos = [s for banco in datos.get("bancos", []) for s in banco.get("sonidos", [])]
        elementos += [p for lista in datos.get("listas", []) for p in lista.get("pistas", [])]
        for sonido in elementos:
            archivo = (sonido.get("archivo") or "").replace("\\", "/")
            if archivo.startswith("audio/"):
                sonido["archivo"] = "audio/" + nombre_seguro(archivo[6:], "audio")
        ruta = os.path.join(carpeta, nombre + config.EXTENSION)
        espectaculo = cls(ruta, datos)
        espectaculo.guardar()
        return espectaculo

    def resumen(self):
        sonidos = [s for _, s in self.sonidos()]
        return {"sonidos": len(sonidos), "bancos": len(self.bancos), "cues": len(self.secuencia),
                "faltantes": len(self.faltantes()), "atajos": sum(1 for s in sonidos if s["atajo"]),
                "listas": len(self.listas), "pistas": sum(len(lista["pistas"]) for lista in self.listas)}
