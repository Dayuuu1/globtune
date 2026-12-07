"""Música de fondo: listas de canciones que suenan solas, una tras otra, con fundido cruzado.

Arriba, el reproductor (anterior, play/pausa, siguiente, detener con fundido); debajo, las
listas del espectáculo con sus ajustes y sus canciones (se reordenan arrastrando por el asa).
Las canciones son música de fondo: bajan solas mientras suena un anuncio.
"""

import os
import threading

import flet as ft

from globtune import config
from globtune.analisis import ArchivoNoValido
from globtune.utils import plural, recortar, tiempo

from .estilo import (DEGRADADO_MARCA, accion, actualizar, chip_opcion, degradado, editable, estado_vacio,
                     etiqueta, insignia, tarea, texto_titulo)

VIOLETA = "#8B5CF6"


class PaginaMusica:
    def __init__(self, app):
        self.app = app
        self.seleccionada = None       # id de la lista que se ve
        self.duraciones = {}           # ruta → segundos
        self.filas = {}
        self._firma = None
        self.resumen = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        cabecera = ft.Row([
            ft.Column([etiqueta("Música de fondo"), texto_titulo("Listas de música", 22), self.resumen], spacing=0,
                      expand=True),
            ft.Container(
                content=ft.Row([ft.Icon(ft.Icons.ADD, color=ft.Colors.WHITE, size=18),
                                ft.Text("Nueva lista", color=ft.Colors.WHITE, weight=ft.FontWeight.W_700)],
                               spacing=6, tight=True),
                gradient=degradado(DEGRADADO_MARCA), border_radius=20, ink=True,
                padding=ft.Padding.symmetric(horizontal=14, vertical=9), on_click=accion(self._nueva)),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=12)

        # Reproductor
        self.sonando = ft.Text("Nada sonando", size=22, weight=ft.FontWeight.W_800, max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS)
        self.detalle = ft.Text("Elige una lista y toca Play", size=13, color=ft.Colors.ON_SURFACE_VARIANT,
                               max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self.barra = ft.ProgressBar(value=0, bar_height=6, border_radius=6, color="#A78BFA",
                                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        self.tiempos = ft.Text("", size=12, font_family="Consolas", color=ft.Colors.ON_SURFACE_VARIANT)
        self.despues = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS)
        self.icono_play = ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, color=ft.Colors.WHITE, size=40)
        self.play = ft.Container(
            width=76, height=76, border_radius=38, gradient=degradado(DEGRADADO_MARCA), alignment=ft.Alignment.CENTER,
            ink=True, on_click=accion(self._play), content=self.icono_play, tooltip="Reproducir / pausar",
            shadow=ft.BoxShadow(blur_radius=18, spread_radius=-6, color=ft.Colors.with_opacity(0.6, VIOLETA)))
        reproductor = ft.Container(
            padding=18, border_radius=20, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1, ft.Colors.with_opacity(0.6, VIOLETA)),
            content=ft.Row([
                self.play,
                ft.Column([etiqueta("Sonando"), self.sonando, self.detalle,
                           ft.Row([ft.Container(self.barra, expand=True), self.tiempos], spacing=10,
                                  vertical_alignment=ft.CrossAxisAlignment.CENTER),
                           self.despues], spacing=4, expand=True),
                ft.Column([
                    ft.Row([ft.IconButton(ft.Icons.SKIP_PREVIOUS, tooltip="Anterior", icon_size=28,
                                          on_click=accion(app.musica_anterior)),
                            ft.IconButton(ft.Icons.SKIP_NEXT, tooltip="Siguiente (con fundido)", icon_size=28,
                                          on_click=accion(app.musica_siguiente))], spacing=0, tight=True),
                    ft.OutlinedButton(content="Detener", icon=ft.Icons.STOP, on_click=accion(app.musica_detener),
                                      tooltip="Baja con el fundido de la lista"),
                ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            ], spacing=18, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

        # Listas y ajustes de la lista elegida
        self.chips = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        self.texto_fundido = ft.Text("", size=12, weight=ft.FontWeight.W_700, font_family="Consolas", width=46)
        self.fundido = ft.Slider(min=0, max=12, divisions=24, width=150, on_change=self._mover_fundido,
                                 on_change_end=self._soltar_fundido)
        self.texto_volumen = ft.Text("", size=12, weight=ft.FontWeight.W_700, font_family="Consolas", width=60)
        self.volumen = ft.Slider(min=-30, max=6, divisions=72, width=140, on_change=self._mover_volumen,
                                 on_change_end=self._soltar_volumen)
        self.aleatorio = ft.Switch(label="Aleatorio", on_change=self._cambio_aleatorio)
        self.repetir = ft.Switch(label="Repetir", on_change=self._cambio_repetir,
                                 tooltip="Al terminar la última canción vuelve a la primera")
        self.salida = ft.Dropdown(dense=True, border_radius=10, width=170, on_select=self._cambio_salida,
                                  tooltip="Por qué par de canales sale la música")
        self.ajustes = ft.Container(
            padding=ft.Padding.symmetric(horizontal=14, vertical=8), border_radius=14,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Row([
                ft.Icon(ft.Icons.SWAP_HORIZ, size=18, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Text("Fundido", size=13, tooltip="Fundido cruzado entre canciones"), self.fundido,
                self.texto_fundido,
                ft.Icon(ft.Icons.VOLUME_UP, size=18, color=ft.Colors.ON_SURFACE_VARIANT),
                self.volumen, self.texto_volumen,
                self.aleatorio, self.repetir, self.salida,
            ], spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        self.pistas = ft.ReorderableListView(expand=True, spacing=6, on_reorder=self._reordenar,
                                             padding=ft.Padding.only(right=8))
        self.vacio_pistas = ft.Container(expand=True, alignment=ft.Alignment.CENTER, visible=False, content=estado_vacio(
            ft.Icons.LIBRARY_MUSIC, "La lista está vacía",
            "Agrega canciones (MP3, WAV, FLAC, OGG…): suenan una tras otra con fundido cruzado.",
            ft.Row([ft.FilledButton(content="Agregar canciones", icon=ft.Icons.AUDIO_FILE,
                                    on_click=tarea(self._agregar_canciones)),
                    ft.OutlinedButton(content="Carpeta completa", icon=ft.Icons.CREATE_NEW_FOLDER,
                                      on_click=tarea(self._agregar_carpeta))], tight=True, spacing=10)))
        self.sin_listas = ft.Container(expand=True, alignment=ft.Alignment.CENTER, visible=False, content=estado_vacio(
            ft.Icons.QUEUE_MUSIC, "Música para cada momento",
            "Crea listas para el cóctel, la cena o el baile. Suenan solas con fundido cruzado y bajan cuando "
            "hay un anuncio.",
            ft.FilledButton(content="Crear la primera lista", icon=ft.Icons.ADD, on_click=accion(self._nueva))))
        self.barra_lista = ft.Row([
            self.chips,
            ft.TextButton(content="Canciones…", icon=ft.Icons.AUDIO_FILE, on_click=tarea(self._agregar_canciones)),
            ft.TextButton(content="Carpeta…", icon=ft.Icons.CREATE_NEW_FOLDER, on_click=tarea(self._agregar_carpeta)),
            ft.PopupMenuButton(icon=ft.Icons.MORE_VERT, tooltip="Más opciones de la lista", items=[
                ft.PopupMenuItem(content="Renombrar…", icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
                                 on_click=accion(self._renombrar)),
                ft.PopupMenuItem(content="Agregar a la secuencia", icon=ft.Icons.PLAYLIST_ADD,
                                 on_click=accion(self._a_secuencia)),
                ft.PopupMenuItem(content="Eliminar la lista", icon=ft.Icons.DELETE_OUTLINE,
                                 on_click=accion(self._eliminar)),
            ]),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.contenido = ft.Column([self.barra_lista, self.ajustes, ft.Stack([self.pistas, self.vacio_pistas],
                                                                              expand=True)],
                                   spacing=10, expand=True)
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=22, top=16, bottom=10), expand=True,
            content=ft.Column([cabecera, reproductor, ft.Stack([self.contenido, self.sin_listas], expand=True)],
                              spacing=14, expand=True),
        )
        app.suscribir("espectaculo", self._espectaculo_nuevo)
        app.suscribir("cambios", self._si_visible)

    # ── Datos ──

    @property
    def esp(self):
        return self.app.espectaculo

    def lista(self):
        esp = self.esp
        if esp is None or not esp.listas:
            return None
        lista = esp.lista(self.seleccionada)
        if lista is None:
            lista = esp.listas[0]
            self.seleccionada = lista["id"]
        return lista

    def _espectaculo_nuevo(self):
        self.seleccionada = None
        self._si_visible()

    def _si_visible(self, *_):
        if self.app.visible("musica"):
            self.al_mostrar()

    # ── Pintado ──

    def al_mostrar(self):
        esp = self.esp
        if esp is None:
            return
        lista = self.lista()
        total = sum(len(x["pistas"]) for x in esp.listas)
        self.resumen.value = (f"{plural(len(esp.listas), 'lista')} · {plural(total, 'canción', 'canciones')} · "
                              "bajan solas cuando suena un anuncio") if esp.listas else "Sin listas todavía"
        self.sin_listas.visible = lista is None
        self.contenido.visible = lista is not None
        sonando = self.app.musica.lista["id"] if self.app.musica.activa else None
        self.chips.controls = [
            chip_opcion(f"{x['nombre']} ({len(x['pistas'])})", x["id"] == self.seleccionada,
                        accion(self._elegir, x["id"]), color="#22C55E" if x["id"] == sonando else None)
            for x in esp.listas]
        if lista is not None:
            self.fundido.value = lista["fundido"]
            self.texto_fundido.value = f"{lista['fundido']:g} s"
            self.volumen.value = lista["ganancia_db"]
            self.texto_volumen.value = f"{lista['ganancia_db']:+.1f} dB"
            self.aleatorio.value = lista["aleatorio"]
            self.repetir.value = lista["repetir"]
            pares = max(1, int(self.app.ajustes["pares_salida"] or 1), lista["salida"] + 1)
            self.salida.options = [ft.DropdownOption(key=str(p), text=config.nombre_par(
                p, self.app.ajustes["nombres_salidas"])) for p in range(pares)]
            self.salida.value = str(lista["salida"])
            self.salida.visible = pares > 1
            self.filas = {}
            self.pistas.controls = [self._fila(i, p) for i, p in enumerate(lista["pistas"])]
            self.vacio_pistas.visible = not lista["pistas"]
            self._calcular_duraciones(lista)
        self._firma = None
        self.refrescar_vivo()
        actualizar(self.control)

    def _fila(self, indice, pista):
        falta = not os.path.isfile(pista["archivo"])
        duracion = self.duraciones.get(pista["archivo"])
        estado = ft.Text("", size=11, weight=ft.FontWeight.W_800, color="#22D3EE")
        caja = ft.Container(
            padding=ft.Padding.only(left=12, right=44, top=6, bottom=6), border_radius=12,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Row([
                ft.Text(str(indice + 1), width=28, size=13, weight=ft.FontWeight.W_800,
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Column([
                    ft.Text(pista["nombre"], weight=ft.FontWeight.W_700, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(os.path.basename(pista["archivo"]), size=12, color=ft.Colors.ON_SURFACE_VARIANT,
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ], spacing=1, expand=True),
                insignia("Falta el archivo", icono=ft.Icons.WARNING_ROUNDED) if falta else estado,
                ft.Text(tiempo(duracion) if duracion else "—", size=13, width=56, font_family="Consolas"),
                ft.IconButton(ft.Icons.PLAY_ARROW, tooltip="Sonar desde esta canción", disabled=falta,
                              on_click=accion(self._desde, pista["id"])),
                ft.IconButton(ft.Icons.HEADPHONES, tooltip="Pre-escuchar", disabled=falta,
                              on_click=accion(self._preescuchar, pista)),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Quitar de la lista",
                              on_click=accion(self._quitar, pista["id"])),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        self.filas[pista["id"]] = {"caja": caja, "estado": estado}
        return caja

    def refrescar_vivo(self):
        musica = self.app.musica
        estado = musica.estado()
        firma = None if estado is None else (estado["pista_id"], round(estado["progreso"], 3), estado["pausada"],
                                             estado["atenuada"])
        if firma == self._firma:
            return
        nueva_pista = (estado or {}).get("pista_id") != (self._firma or (None,))[0]
        self._firma = firma
        cambiados = [self.sonando, self.detalle, self.barra, self.tiempos, self.despues, self.play]
        if estado is None:
            self.sonando.value = "Nada sonando"
            lista = self.lista()
            self.detalle.value = (f"Play empieza «{lista['nombre']}»" if lista and lista["pistas"] else
                                  "Elige una lista y toca Play")
            self.barra.value = 0
            self.tiempos.value = ""
            self.despues.value = ""
            self.icono_play.icon = ft.Icons.PLAY_ARROW_ROUNDED
        else:
            self.sonando.value = estado["pista"]
            detalle = f"{estado['lista']} · canción {estado['numero']} de {estado['total']}"
            if estado["pausada"]:
                detalle += " · EN PAUSA"
            elif estado["atenuada"]:
                detalle += " · atenuada por un anuncio"
            self.detalle.value = detalle
            self.barra.value = estado["progreso"]
            self.tiempos.value = f"{tiempo(estado['posicion'])} / {tiempo(estado['duracion'])}"
            self.despues.value = (f"Después: {recortar(estado['siguiente'], 60)}" if estado["siguiente"] else
                                  "Es la última canción")
            self.icono_play.icon = ft.Icons.PLAY_ARROW_ROUNDED if estado["pausada"] else ft.Icons.PAUSE_ROUNDED
        if nueva_pista:
            actual = (estado or {}).get("pista_id")
            for pid, fila in self.filas.items():
                sonando = pid == actual
                fila["estado"].value = "SONANDO" if sonando else ""
                fila["caja"].border = ft.Border.all(2 if sonando else 1, "#A78BFA" if sonando else
                                                    ft.Colors.OUTLINE_VARIANT)
                cambiados.append(fila["caja"])
        actualizar(*cambiados)

    def _calcular_duraciones(self, lista):
        faltan = [p["archivo"] for p in lista["pistas"] if p["archivo"] not in self.duraciones]
        if not faltan:
            return

        def trabajo():
            for ruta in faltan:
                try:
                    self.duraciones[ruta] = self.app.reproductor.info(ruta)["duracion"]
                except ArchivoNoValido:
                    self.duraciones[ruta] = None
            self.app.despachar(self._si_visible)

        threading.Thread(target=trabajo, daemon=True).start()

    # ── Reproductor ──

    def _play(self):
        musica = self.app.musica
        lista = self.lista()
        if musica.activa and (lista is None or musica.lista["id"] == lista["id"]):
            self.app.musica_pausar()
        elif lista is not None:
            self.app.musica_reproducir(lista["id"])

    def _desde(self, pid):
        lista = self.lista()
        if lista is not None:
            self.app.musica_reproducir(lista["id"], pid)

    def _preescuchar(self, pista):
        self.app.preescuchar({"id": "previa", "nombre": pista["nombre"], "archivo": pista["archivo"],
                              "color": "violeta", "ganancia_db": 0.0, "pan": 0.0, "fade_entrada": 0.0,
                              "fade_salida": 0.0, "inicio": 0.0, "fin": None, "bucle": False, "musica": False,
                              "atenua": False, "grupo": 0})

    def _elegir(self, lid):
        self.seleccionada = lid
        self.al_mostrar()

    # ── Edición ──

    @editable
    def _nueva(self):
        def crear(nombre):
            lista = self.esp.agregar_lista(nombre)
            self.seleccionada = lista["id"]
            self.app.cambio(que=f"Nueva lista «{nombre}»")
            self.app.ir_a("musica")
        self.app.pedir_texto("Nueva lista de música", "Nombre", f"Lista {len(self.esp.listas) + 1}", crear,
                             boton="Crear", ayuda="Por ejemplo: Ingreso, Cóctel, Cena, Baile")

    @editable
    def _renombrar(self):
        lista = self.lista()
        if lista is None:
            return

        def guardar(nombre):
            self.esp.actualizar_lista(lista["id"], nombre=nombre)
            self.app.cambio(que="Renombrar lista")
        self.app.pedir_texto("Renombrar lista", "Nombre", lista["nombre"], guardar)

    @editable
    def _eliminar(self):
        lista = self.lista()
        if lista is None:
            return

        def eliminar():
            if self.app.musica.activa and self.app.musica.lista["id"] == lista["id"]:
                self.app.musica_detener()
            self.esp.quitar_lista(lista["id"])
            self.seleccionada = None
            self.app.cambio(que=f"Eliminar lista «{lista['nombre']}»")
        self.app.confirmar(f"¿Eliminar «{lista['nombre']}»?", "Se quita la lista (y sus cues). Los archivos de "
                           "música no se borran.", "Eliminar", eliminar, peligro=True)

    @editable
    def _a_secuencia(self):
        lista = self.lista()
        if lista is not None:
            self.esp.agregar_cue(tipo="lista", lista=lista["id"])
            self.app.cambio(que="Agregar cue")
            self.app.aviso(f"Agregada a la secuencia (cue {len(self.esp.secuencia)})", "Ver",
                           lambda: self.app.ir_a("secuencia"), duracion=3000)

    @editable
    async def _agregar_canciones(self):
        lista = self.lista()
        if lista is None:
            return
        rutas = await self.app.elegir_audios()
        self._agregar_rutas(lista, rutas)

    @editable
    async def _agregar_carpeta(self):
        lista = self.lista()
        if lista is None:
            return
        carpeta = await self.app.elegir_carpeta("Carpeta con música")
        if carpeta:
            rutas = self.app.audios_de_carpeta(carpeta, maximo=1000)
            if not rutas:
                self.app.aviso("Esa carpeta no tiene audios que GlobTune pueda leer")
            self._agregar_rutas(lista, rutas)

    def _agregar_rutas(self, lista, rutas):
        if not rutas:
            return
        nuevas = self.esp.agregar_pistas(lista["id"], rutas)
        self.app.cambio(que=f"Agregar {plural(len(nuevas), 'canción', 'canciones')}")
        self.app.aviso(f"Se agregaron {plural(len(nuevas), 'canción', 'canciones')}", duracion=2500)

    @editable
    def _quitar(self, pid):
        lista = self.lista()
        if lista is not None:
            self.esp.quitar_pista(lista["id"], pid)
            self.app.cambio(que="Quitar canción")

    async def _reordenar(self, e):
        lista = self.lista()
        if lista is None or e.old_index is None or e.new_index is None or e.old_index == e.new_index:
            return
        if not self.app.puede_editar():
            self.al_mostrar()
            return
        self.esp.mover_pista(lista["id"], e.old_index, e.new_index)
        self.app.cambio(que="Mover canción")

    async def _mover_fundido(self, e):
        self.texto_fundido.value = f"{float(e.control.value):g} s"
        actualizar(self.texto_fundido)

    async def _soltar_fundido(self, e):
        self._ajustar(fundido=float(e.control.value))

    async def _mover_volumen(self, e):
        self.texto_volumen.value = f"{float(e.control.value):+.1f} dB"
        actualizar(self.texto_volumen)

    async def _soltar_volumen(self, e):
        self._ajustar(ganancia_db=float(e.control.value))

    async def _cambio_aleatorio(self, e):
        self._ajustar(aleatorio=bool(e.control.value))

    async def _cambio_repetir(self, e):
        self._ajustar(repetir=bool(e.control.value))

    async def _cambio_salida(self, e):
        self._ajustar(salida=int(e.control.value or 0))

    def _ajustar(self, **cambios):
        lista = self.lista()
        if lista is None:
            return
        if not self.app.puede_editar():
            self.al_mostrar()
            return
        self.esp.actualizar_lista(lista["id"], **cambios)
        self.app.cambio(que="Ajustes de la lista")

