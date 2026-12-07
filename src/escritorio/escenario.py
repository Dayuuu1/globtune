"""Escenario: la botonera de pads por bancos.

En vivo, un clic (al apretar, sin esperar a soltar) dispara el pad y el clic derecho abre sus
opciones. En modo edición, un clic abre el editor, los pads se arrastran para ordenarlos
(o se sueltan sobre otro banco) y los huecos vacíos agregan sonidos.
"""

import flet as ft

from globtune import atajos, config, midi
from globtune.espectaculo import LIMITES_GRILLA, MODOS
from globtune.utils import mostrar_en_carpeta, plural, tiempo

from .animaciones import destello
from .estilo import (COLORES, DEGRADADO_MARCA, accion, actualizar, chip_opcion, color_pad, degradado, editable,
                     estado_vacio, etiqueta, icono_degradado, tarea, tecla)

TAMANOS = {"chico": 13, "normal": 16, "grande": 20}
ICONOS_MODO = {"reiniciar": ft.Icons.REPLAY, "alternar": ft.Icons.PLAY_CIRCLE_OUTLINE,
               "pausar": ft.Icons.PAUSE_CIRCLE_OUTLINE, "superponer": ft.Icons.LIBRARY_ADD}


class Pad:
    """Un pad con sonido: su aspecto cambia según esté quieto, sonando, en pausa o sin archivo."""

    def __init__(self, pagina, sonido):
        self.pagina = pagina
        self.app = pagina.app
        self.sonido = sonido
        self._firma = None
        aj = self.app.ajustes
        claro, intenso = color_pad(sonido["color"])[1], color_pad(sonido["color"])[0]
        self.colores = (intenso, claro)
        self.falta = self.app.duraciones.get(sonido["id"], 0) is None
        tam = TAMANOS.get(aj["tamano_texto"], 16)

        self.nombre = ft.Text(sonido["nombre"], size=tam, weight=ft.FontWeight.W_800, max_lines=3,
                              overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER)
        self.tiempo = ft.Text("", size=12, weight=ft.FontWeight.W_700, font_family="Consolas")
        iconos = []
        if sonido["bucle"]:
            iconos.append(ft.Icon(ft.Icons.REPEAT, size=14, tooltip="En bucle"))
        if sonido["grupo"]:
            iconos.append(ft.Text(f"G{sonido['grupo']}", size=11, weight=ft.FontWeight.W_800,
                                  tooltip=f"Grupo exclusivo {sonido['grupo']}"))
        if sonido["musica"]:
            iconos.append(ft.Icon(ft.Icons.MUSIC_NOTE, size=14, tooltip="Música de fondo: baja con los anuncios"))
        if sonido["atenua"]:
            iconos.append(ft.Icon(ft.Icons.CAMPAIGN, size=14, tooltip="Anuncio: baja la música"))
        if sonido["midi"]:
            iconos.append(ft.Icon(ft.Icons.PIANO, size=14, tooltip=f"MIDI: {midi.visible(sonido['midi'])}"))
        if sonido["salida"]:
            iconos.append(ft.Text(f"{2 * sonido['salida'] + 1}-{2 * sonido['salida'] + 2}", size=11,
                                  weight=ft.FontWeight.W_800, tooltip="Sale por " + config.nombre_par(
                                      sonido["salida"], self.app.ajustes["nombres_salidas"])))
        if self.falta:
            iconos.append(ft.Icon(ft.Icons.WARNING_ROUNDED, size=15, color="#F87171", tooltip="Falta el archivo"))
        self.iconos = iconos
        arriba = []
        if aj["mostrar_atajos"] and sonido["atajo"]:
            self.tecla = tecla(atajos.visible(sonido["atajo"]), oscuro=False)
            arriba.append(self.tecla)
        else:
            self.tecla = None
        arriba.append(ft.Container(expand=True))
        arriba.extend(iconos)
        self.modo = ft.Icon(ICONOS_MODO.get(sonido["modo"], ft.Icons.REPLAY), size=14,
                            tooltip=MODOS.get(sonido["modo"]))
        self.barra = ft.ProgressBar(value=0, bar_height=5, border_radius=5, visible=False,
                                    color=ft.Colors.WHITE, bgcolor=ft.Colors.with_opacity(0.25, ft.Colors.BLACK))
        self.etiqueta_estado = ft.Text("", size=10, weight=ft.FontWeight.W_900, visible=False)
        self.caja = ft.Container(
            expand=True, border_radius=14, padding=ft.Padding.only(left=10, right=10, top=8, bottom=8),
            animate=ft.Animation(140, ft.AnimationCurve.EASE_OUT), scale=1.0,
            animate_scale=ft.Animation(90, ft.AnimationCurve.EASE_OUT),
            opacity=0.55 if self.falta else 1.0,
            content=ft.Column([
                ft.Row(arriba, spacing=5, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Container(self.nombre, expand=True, alignment=ft.Alignment.CENTER),
                ft.Row([self.tiempo, self.etiqueta_estado, ft.Container(expand=True), self.modo], spacing=6,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.barra,
            ], spacing=4),
        )
        self.pintar(None)

    # ── Aspecto ──

    def _texto_tiempo(self, estado):
        duracion = self.app.duraciones.get(self.sonido["id"])
        if not self.app.ajustes["mostrar_tiempo"]:
            return ""
        if estado is None:
            return tiempo(duracion) if duracion else ("sin archivo" if self.falta else "")
        if estado["bucle"]:
            return f"∞ {tiempo(estado['posicion'])}"
        if self.app.ajustes["tiempo_restante"]:
            return f"-{tiempo(estado['restante'], decimas=estado['restante'] < 10)}"
        return tiempo(estado["posicion"])

    def pintar(self, estado):
        firma = (estado["estado"], round(estado["progreso"] * 300), self._texto_tiempo(estado), estado["voces"],
                 estado["atenuada"]) if estado else None
        if firma == self._firma and self._firma is not None:
            return False
        nuevo_estado = (estado or {}).get("estado")
        cambio_aspecto = self._firma is None or (self._firma[0] if self._firma else None) != nuevo_estado
        self._firma = firma if estado else ("quieto",)
        intenso, claro = self.colores
        self.tiempo.value = self._texto_tiempo(estado)
        if cambio_aspecto:
            if nuevo_estado in ("sonando", "saliendo"):
                self.caja.gradient = degradado([intenso, claro])
                self.caja.bgcolor = None
                self.caja.border = ft.Border.all(2, ft.Colors.with_opacity(0.9, ft.Colors.WHITE))
                self.caja.shadow = ft.BoxShadow(blur_radius=26, spread_radius=-4,
                                                color=ft.Colors.with_opacity(0.75, intenso))
                color_texto = ft.Colors.WHITE
            elif nuevo_estado == "pausado":
                self.caja.gradient = degradado([ft.Colors.with_opacity(0.55, intenso),
                                                ft.Colors.with_opacity(0.35, claro)])
                self.caja.bgcolor = None
                self.caja.border = ft.Border.all(2, "#FBBF24")
                self.caja.shadow = None
                color_texto = ft.Colors.WHITE
            else:
                self.caja.gradient = degradado([ft.Colors.with_opacity(0.30, intenso),
                                                ft.Colors.with_opacity(0.10, claro)])
                self.caja.bgcolor = ft.Colors.SURFACE_CONTAINER_LOW
                self.caja.border = ft.Border.all(1, ft.Colors.with_opacity(0.55, intenso))
                self.caja.shadow = None
                color_texto = ft.Colors.ON_SURFACE
            self.nombre.color = color_texto
            self.tiempo.color = color_texto if nuevo_estado else ft.Colors.ON_SURFACE_VARIANT
            self.modo.color = ft.Colors.with_opacity(0.8, color_texto) if nuevo_estado else claro
            for icono in self.iconos:
                if isinstance(icono, (ft.Icon, ft.Text)) and getattr(icono, "tooltip", "") != "Falta el archivo":
                    icono.color = color_texto if nuevo_estado else claro
            if self.tecla is not None:
                texto = self.tecla.content
                texto.color = ft.Colors.WHITE if nuevo_estado else ft.Colors.ON_SURFACE
                self.tecla.bgcolor = ft.Colors.with_opacity(0.25, ft.Colors.BLACK) if nuevo_estado else \
                    ft.Colors.SURFACE_CONTAINER_HIGHEST
            self.barra.visible = bool(nuevo_estado)
            self.etiqueta_estado.visible = nuevo_estado in ("pausado",) or bool(estado and estado["voces"] > 1)
        if estado:
            self.barra.value = 0 if estado["bucle"] else estado["progreso"]
            if estado["estado"] == "pausado":
                self.etiqueta_estado.value = "PAUSA"
                self.etiqueta_estado.color = "#FBBF24"
            elif estado["voces"] > 1:
                self.etiqueta_estado.value = f"×{estado['voces']}"
                self.etiqueta_estado.color = ft.Colors.WHITE
            self.etiqueta_estado.visible = estado["estado"] == "pausado" or estado["voces"] > 1
            if estado["atenuada"]:
                self.etiqueta_estado.value = "ATENUADA"
                self.etiqueta_estado.color = ft.Colors.WHITE
                self.etiqueta_estado.visible = True
        return True


class PaginaEscenario:
    def __init__(self, app):
        self.app = app
        self.banco = 0
        self.pads = {}
        self.titulo = ft.Text("", size=22, weight=ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self.resumen = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.modo = ft.SegmentedButton(
            segments=[ft.Segment(value="vivo", label=ft.Text("En vivo"), icon=ft.Icon(ft.Icons.PLAY_CIRCLE)),
                      ft.Segment(value="edicion", label=ft.Text("Edición"), icon=ft.Icon(ft.Icons.EDIT))],
            selected=["edicion" if app.modo_edicion else "vivo"], show_selected_icon=False,
            on_change=self._cambiar_modo)
        self.menu_agregar = ft.PopupMenuButton(
            content=ft.Container(
                content=ft.Row([ft.Icon(ft.Icons.ADD, color=ft.Colors.WHITE, size=18),
                                ft.Text("Agregar", color=ft.Colors.WHITE, weight=ft.FontWeight.W_700)],
                               spacing=6, tight=True),
                gradient=degradado(DEGRADADO_MARCA), border_radius=20,
                padding=ft.Padding.symmetric(horizontal=14, vertical=9)),
            tooltip="Agregar sonidos",
            items=[
                ft.PopupMenuItem(content="Audios…", icon=ft.Icons.AUDIO_FILE,
                                 on_click=tarea(app.agregar_desde_selector)),
                ft.PopupMenuItem(content="Carpeta completa (banco nuevo)…", icon=ft.Icons.CREATE_NEW_FOLDER,
                                 on_click=tarea(app.agregar_desde_carpeta)),
                ft.PopupMenuItem(content="Banco vacío", icon=ft.Icons.TAB, on_click=accion(self._nuevo_banco)),
            ])
        self.boton_deshacer = ft.IconButton(ft.Icons.UNDO, tooltip="Deshacer (Ctrl+Z)", on_click=accion(app.deshacer))
        self.boton_rehacer = ft.IconButton(ft.Icons.REDO, tooltip="Rehacer (Ctrl+Y)", on_click=accion(app.rehacer))
        self.boton_bloqueo = ft.IconButton(ft.Icons.LOCK_OPEN_OUTLINED, tooltip="Bloquear el show (Ctrl+L)",
                                           on_click=accion(app.alternar_bloqueo))
        cabecera = ft.Row([
            ft.Column([etiqueta("Escenario"), self.titulo, self.resumen], spacing=0, expand=True),
            ft.Row([self.boton_deshacer, self.boton_rehacer], spacing=0, tight=True),
            self.modo,
            self.menu_agregar,
            ft.Row([
                ft.IconButton(ft.Icons.FACT_CHECK_OUTLINED, tooltip="Revisión antes del show",
                              on_click=accion(app.revisar)),
                self.boton_bloqueo,
                ft.IconButton(ft.Icons.FULLSCREEN, tooltip="Pantalla completa (F11)",
                              on_click=accion(app.pantalla_completa)),
            ], spacing=0, tight=True),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10)
        self.bancos = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        self.boton_banco = ft.IconButton(ft.Icons.TUNE, tooltip="Configurar este banco",
                                         on_click=accion(self._configurar_banco))
        self.boton_nuevo_banco = ft.IconButton(ft.Icons.ADD, tooltip="Banco nuevo", on_click=accion(self._nuevo_banco))
        fila_bancos = ft.Row([
            self.bancos,
            self.boton_nuevo_banco,
            self.boton_banco,
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.grilla = ft.Column(expand=True, spacing=10)
        self.ayuda = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=22, top=16, bottom=10), expand=True,
            content=ft.Column([cabecera, fila_bancos, self.grilla, self.ayuda], spacing=12, expand=True),
        )
        app.suscribir("espectaculo", self._espectaculo_nuevo)
        app.suscribir("cambios", self._repintar_si_visible)
        app.suscribir("duraciones", self._repintar_si_visible)
        app.suscribir("modo", self._modo_cambiado)

    # ── Datos ──

    @property
    def espectaculo(self):
        return self.app.espectaculo

    def _espectaculo_nuevo(self):
        self.banco = 0
        self.al_mostrar()

    def _repintar_si_visible(self, *_):
        if self.app.visible("escenario"):
            self.al_mostrar()

    def _modo_cambiado(self):
        self.modo.selected = ["edicion" if self.app.modo_edicion else "vivo"]
        self.al_mostrar()

    def al_mostrar(self):
        esp = self.espectaculo
        if esp is None:
            return
        self.banco = max(0, min(self.banco, len(esp.bancos) - 1))
        resumen = esp.resumen()
        self.titulo.value = esp.nombre
        partes = [plural(resumen["sonidos"], "sonido"), plural(resumen["bancos"], "banco"),
                  plural(resumen["cues"], "cue")]
        if resumen["faltantes"]:
            partes.append(f"Faltan {resumen['faltantes']}")
        self.resumen.value = " · ".join(partes)
        self._pintar_bancos()
        self._pintar_grilla()
        self._pintar_cabecera()
        edicion = self.app.modo_edicion
        if self.app.bloqueado:
            self.ayuda.value = ("Show bloqueado: solo se puede disparar, usar la secuencia y el volumen · "
                                "Ctrl+L para desbloquear")
        else:
            self.ayuda.value = (
                "Edición: clic para editar · arrastra un pad para moverlo (o suéltalo sobre otro banco) · "
                "clic en un hueco para agregar · Ctrl+E vuelve a En vivo") if edicion else (
                "En vivo: clic dispara · clic derecho: opciones · Esc detiene todo · Espacio: GO de la secuencia · "
                "Ctrl+1…9 o RePág/AvPág cambian de banco")
        actualizar(self.control)

    def _pintar_cabecera(self):
        app = self.app
        bloqueado = app.bloqueado
        historial = app.historial
        self.boton_deshacer.disabled = bloqueado or not historial.puede_deshacer
        self.boton_rehacer.disabled = bloqueado or not historial.puede_rehacer
        que = historial.proximo_deshacer()
        self.boton_deshacer.tooltip = f"Deshacer: {que} (Ctrl+Z)" if que else "Deshacer (Ctrl+Z)"
        que = historial.proximo_rehacer()
        self.boton_rehacer.tooltip = f"Rehacer: {que} (Ctrl+Y)" if que else "Rehacer (Ctrl+Y)"
        self.modo.disabled = bloqueado
        self.menu_agregar.visible = not bloqueado
        self.boton_nuevo_banco.visible = self.boton_banco.visible = not bloqueado
        self.boton_bloqueo.icon = ft.Icons.LOCK if bloqueado else ft.Icons.LOCK_OPEN_OUTLINED
        self.boton_bloqueo.icon_color = "#F87171" if bloqueado else None
        self.boton_bloqueo.tooltip = "Desbloquear el show (Ctrl+L)" if bloqueado else "Bloquear el show (Ctrl+L)"

    # ── Bancos ──

    def _pintar_bancos(self):
        esp = self.espectaculo
        chips = []
        for i, banco in enumerate(esp.bancos):
            sonando = any(self.app.reproductor.voces_de(s["id"]) for s in banco["sonidos"])
            chip = chip_opcion(f"{i + 1}. {banco['nombre']}", i == self.banco, accion(self.ir_banco, i),
                               color="#22C55E" if sonando else None)
            chip.tooltip = f"Ctrl+{i + 1}" if i < 9 else None
            menu = ft.ContextMenu(content=chip, secondary_items=[] if self.app.bloqueado else [
                ft.PopupMenuItem(content="Renombrar…", icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
                                 on_click=accion(self._renombrar_banco, i)),
                ft.PopupMenuItem(content="Configurar grilla…", icon=ft.Icons.GRID_ON,
                                 on_click=accion(self._configurar_banco, i)),
                ft.PopupMenuItem(content="Mover a la izquierda", icon=ft.Icons.ARROW_BACK,
                                 on_click=accion(self._mover_banco, i, -1)),
                ft.PopupMenuItem(content="Mover a la derecha", icon=ft.Icons.ARROW_FORWARD,
                                 on_click=accion(self._mover_banco, i, 1)),
                ft.PopupMenuItem(content="Eliminar banco", icon=ft.Icons.DELETE_OUTLINE,
                                 on_click=accion(self._eliminar_banco, i)),
            ])
            if self.app.modo_edicion:
                menu = ft.DragTarget(group="pad", content=menu, data=i, on_accept=self._soltar_en_banco)
            chips.append(menu)
        self.bancos.controls = chips

    def ir_banco(self, indice, repintar=True):
        esp = self.espectaculo
        if esp is None or not 0 <= indice < len(esp.bancos):
            return
        self.banco = indice
        if repintar or self.app.visible("escenario"):
            self.al_mostrar()

    def cambiar_banco(self, paso):
        if self.espectaculo:
            self.ir_banco((self.banco + paso) % len(self.espectaculo.bancos))

    @editable
    def _nuevo_banco(self):
        indice = self.espectaculo.agregar_banco()
        self.banco = indice
        self.app.cambio(que="Banco nuevo")

    @editable
    def _renombrar_banco(self, indice):
        banco = self.espectaculo.bancos[indice]

        def guardar(nombre):
            self.espectaculo.configurar_banco(indice, nombre=nombre)
            self.app.cambio(que="Renombrar banco")

        self.app.pedir_texto("Renombrar banco", "Nombre", banco["nombre"], guardar)

    @editable
    def _mover_banco(self, indice, paso):
        nuevo = self.espectaculo.mover_banco(indice, indice + paso)
        self.banco = nuevo
        self.app.cambio(que="Mover banco")

    @editable
    def _eliminar_banco(self, indice):
        esp = self.espectaculo
        if len(esp.bancos) <= 1:
            self.app.aviso("El espectáculo necesita al menos un banco")
            return
        banco = esp.bancos[indice]

        def eliminar():
            for sonido in banco["sonidos"]:
                self.app.reproductor.detener(sonido["id"], 0.2)
            esp.quitar_banco(indice)
            self.banco = max(0, min(self.banco, len(esp.bancos) - 1))
            self.app.cambio(que=f"Eliminar banco «{banco['nombre']}»")

        texto = (f"Se quitan sus {plural(len(banco['sonidos']), 'pad')} (los archivos de audio no se borran)."
                 if banco["sonidos"] else "El banco está vacío.")
        self.app.confirmar(f"¿Eliminar «{banco['nombre']}»?", texto, "Eliminar", eliminar, peligro=True)

    @editable
    def _configurar_banco(self, indice=None):
        indice = self.banco if indice is None else indice
        banco = self.espectaculo.bancos[indice]
        nombre = self.app.campo(label="Nombre", value=banco["nombre"], border_radius=12, width=380)
        columnas = ft.Slider(min=LIMITES_GRILLA["columnas"][0], max=LIMITES_GRILLA["columnas"][1],
                             divisions=LIMITES_GRILLA["columnas"][1] - LIMITES_GRILLA["columnas"][0],
                             value=banco["columnas"], label="{value}", width=380)
        filas = ft.Slider(min=LIMITES_GRILLA["filas"][0], max=LIMITES_GRILLA["filas"][1],
                          divisions=LIMITES_GRILLA["filas"][1] - LIMITES_GRILLA["filas"][0], value=banco["filas"],
                          label="{value}", width=380)
        texto = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)

        def describir(_=None):
            texto.value = (f"{int(columnas.value)} columnas × {int(filas.value)} filas = "
                           f"{int(columnas.value * filas.value)} pads")
            actualizar(texto)

        async def cambio(_=None):
            describir()

        columnas.on_change = cambio
        filas.on_change = cambio
        describir()

        async def guardar(_=None):
            self.app.enfocar(nombre, False)
            self.app.cerrar_dialogo()
            self.espectaculo.configurar_banco(indice, nombre=nombre.value or banco["nombre"],
                                              columnas=int(columnas.value), filas=int(filas.value))
            self.app.cambio(que="Configurar banco")

        async def cancelar(_=None):
            self.app.enfocar(nombre, False)
            self.app.cerrar_dialogo()

        self.app.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text("Configurar banco"),
            content=ft.Column([nombre, ft.Text("Columnas", weight=ft.FontWeight.W_600), columnas,
                               ft.Text("Filas", weight=ft.FontWeight.W_600), filas, texto,
                               ft.Text("Si la grilla se achica, los pads que no entran pasan a los huecos libres.",
                                       size=12, color=ft.Colors.ON_SURFACE_VARIANT, width=380)],
                              tight=True, spacing=6),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar),
                     ft.FilledButton(content="Guardar", on_click=guardar)],
        ))

    # ── Grilla ──

    def _pintar_grilla(self):
        esp = self.espectaculo
        banco = esp.bancos[self.banco]
        columnas, filas = banco["columnas"], banco["filas"]
        por_posicion = {s["pos"]: s for s in banco["sonidos"]}
        self.pads = {}
        if not banco["sonidos"] and not self.app.modo_edicion and not any(True for _ in esp.sonidos()):
            self.grilla.controls = [self._primeros_pasos()]
            return
        if not banco["sonidos"] and not self.app.modo_edicion:
            self.grilla.controls = [ft.Container(expand=True, alignment=ft.Alignment.CENTER, content=estado_vacio(
                ft.Icons.GRID_VIEW_ROUNDED, "Banco vacío",
                "Agrega audios (WAV, MP3, OGG, FLAC…) y cada uno será un pad que se dispara con un clic o una tecla.",
                ft.Row([
                    ft.FilledButton(content="Agregar audios", icon=ft.Icons.AUDIO_FILE,
                                    on_click=tarea(self.app.agregar_desde_selector)),
                    ft.OutlinedButton(content="Modo edición", icon=ft.Icons.EDIT,
                                      on_click=accion(self.app.alternar_edicion, True)),
                ], tight=True, spacing=10)))]
            return
        filas_ctrl = []
        for f in range(filas):
            celdas = []
            for c in range(columnas):
                pos = f * columnas + c
                sonido = por_posicion.get(pos)
                celdas.append(self._celda(pos, sonido))
            filas_ctrl.append(ft.Row(celdas, expand=True, spacing=10,
                                     vertical_alignment=ft.CrossAxisAlignment.STRETCH))
        self.grilla.controls = filas_ctrl
        self.pintar_estados(self.app.reproductor.estados(), forzar=True)

    def _primeros_pasos(self):
        """Espectáculo recién creado (sin ningún sonido): qué hacer para dejarlo listo."""
        app = self.app
        esp = self.espectaculo

        def paso(icono, colores, titulo, texto, botones):
            return ft.Container(
                padding=ft.Padding.symmetric(horizontal=18, vertical=14),
                content=ft.Row([
                    icono_degradado(icono, colores, tam=44, radio=14, tam_icono=22),
                    ft.Column([
                        ft.Text(titulo, size=15, weight=ft.FontWeight.W_800),
                        ft.Text(texto, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                        ft.Container(ft.Row(botones, spacing=8, wrap=True), padding=ft.Padding.only(top=6)),
                    ], spacing=2, expand=True),
                ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
            )

        separador = ft.Divider(height=1, thickness=1, color=ft.Colors.OUTLINE_VARIANT)
        pasos = ft.Container(
            width=760, border_radius=18, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Column([
                paso(ft.Icons.LIBRARY_ADD, COLORES["naranja"], "1. Carga tus sonidos y efectos",
                     "Aplausos, cortinas, anuncios, canciones… Cada audio se vuelve un pad que suena con un clic o "
                     "con una tecla.",
                     [ft.FilledButton(content="Agregar audios…", icon=ft.Icons.AUDIO_FILE,
                                      on_click=tarea(app.agregar_desde_selector)),
                      ft.OutlinedButton(content="Una carpeta completa…", icon=ft.Icons.CREATE_NEW_FOLDER,
                                        on_click=tarea(app.agregar_desde_carpeta))]),
                separador,
                paso(ft.Icons.QUEUE_MUSIC, COLORES["cian"], "2. Agrega música de fondo",
                     "Canciones para el ingreso, la cena o el baile, con fundido entre una y otra. Bajan solas "
                     "cuando suena un anuncio.",
                     [ft.OutlinedButton(content="Ir a Música", icon=ft.Icons.ARROW_FORWARD,
                                        on_click=accion(app.ir_a, "musica"))]),
                separador,
                paso(ft.Icons.PLAYLIST_PLAY, COLORES["turquesa"], "3. Arma la secuencia (opcional)",
                     "Si el evento tiene guion, ordena los momentos y avánzalos uno a uno con la barra "
                     "espaciadora.",
                     [ft.OutlinedButton(content="Ir a Secuencia", icon=ft.Icons.ARROW_FORWARD,
                                        on_click=accion(app.ir_a, "secuencia"))]),
            ], spacing=0),
        )
        consejo = ft.Container(
            width=760, padding=ft.Padding.symmetric(horizontal=14, vertical=8), border_radius=12,
            bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.PRIMARY),
            content=ft.Row([
                ft.Icon(ft.Icons.LIGHTBULB_OUTLINE, size=18, color=ft.Colors.PRIMARY),
                ft.Text("Copia tus audios dentro de la carpeta del espectáculo: así se lleva completo a otra PC.",
                        size=12, expand=True),
                ft.TextButton(content="Abrir la carpeta", icon=ft.Icons.FOLDER_OPEN,
                              on_click=accion(lambda: mostrar_en_carpeta(esp.carpeta) if esp.carpeta else None)),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        return ft.Column([
            ft.Container(height=6),
            icono_degradado(ft.Icons.ROCKET_LAUNCH, DEGRADADO_MARCA, tam=72, radio=22, tam_icono=36),
            ft.Text(f"«{esp.nombre}» está listo", size=24, weight=ft.FontWeight.W_900,
                    text_align=ft.TextAlign.CENTER),
            ft.Text("Todavía no tiene sonidos. Estos pasos lo dejan listo para el evento.", size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT, text_align=ft.TextAlign.CENTER),
            ft.Container(height=4),
            pasos,
            consejo,
            ft.Text("Formatos: " + " · ".join(f.upper() for f in ("wav", "mp3", "ogg", "opus", "flac", "aiff")),
                    size=11, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=10, expand=True, scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def _celda(self, pos, sonido):
        edicion = self.app.modo_edicion
        if sonido is None:
            hueco = ft.Container(
                expand=True, border_radius=14, alignment=ft.Alignment.CENTER,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                bgcolor=ft.Colors.with_opacity(0.4, ft.Colors.SURFACE_CONTAINER_LOW) if edicion else None,
                content=ft.Column([ft.Icon(ft.Icons.ADD, color=ft.Colors.ON_SURFACE_VARIANT),
                                   ft.Text("Agregar", size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                                  tight=True, spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
                if edicion else None,
                on_click=tarea(self.app.agregar_desde_selector, self.banco, pos) if edicion else None,
                ink=edicion,
            )
            hueco = ft.ContextMenu(content=hueco, expand=True, secondary_items=[
                ft.PopupMenuItem(content="Agregar audio aquí…", icon=ft.Icons.AUDIO_FILE,
                                 on_click=tarea(self.app.agregar_desde_selector, self.banco, pos))])
            if edicion:
                return self._destino(hueco, pos)
            return hueco

        pad = Pad(self, sonido)
        self.pads[sonido["id"]] = pad
        sid = sonido["id"]

        async def tocar_abajo(_=None):
            if not self.app.modo_edicion:
                self.app.disparar(self.espectaculo.sonido(sid) or sonido)

        async def tocar(_=None):
            if self.app.modo_edicion:
                self.editar(sid)

        gestos = ft.GestureDetector(content=pad.caja, on_tap_down=tocar_abajo, on_tap=tocar,
                                    mouse_cursor=ft.MouseCursor.CLICK, expand=True)
        menu = ft.ContextMenu(content=gestos, expand=True, secondary_items=self._menu_pad(sonido))
        if not edicion:
            return menu
        arrastre = ft.Draggable(
            group="pad", data=sid, content=menu, expand=True,
            content_feedback=ft.Container(
                width=150, height=90, border_radius=14, alignment=ft.Alignment.CENTER, opacity=0.9,
                gradient=degradado(list(pad.colores)), padding=10,
                content=ft.Text(sonido["nombre"], color=ft.Colors.WHITE, weight=ft.FontWeight.W_800, size=14,
                                max_lines=2, text_align=ft.TextAlign.CENTER)),
            content_when_dragging=ft.Container(expand=True, border_radius=14,
                                               border=ft.Border.all(2, ft.Colors.PRIMARY)),
        )
        return self._destino(arrastre, pos)

    def _destino(self, contenido, pos):
        # DragTarget no se estira en la fila con `expand`: lo hace el Container que lo envuelve.
        return ft.Container(expand=True, content=ft.DragTarget(group="pad", content=contenido, data=pos,
                                                               on_accept=self._soltar))

    def _menu_pad(self, sonido):
        sid = sonido["id"]
        esp = self.espectaculo
        otros_bancos = [(i, b["nombre"]) for i, b in enumerate(esp.bancos) if i != self.banco]
        items = [
            ft.PopupMenuItem(content="Disparar", icon=ft.Icons.PLAY_ARROW,
                             on_click=accion(lambda: self.app.disparar(esp.sonido(sid)))),
            ft.PopupMenuItem(content="Detener", icon=ft.Icons.STOP,
                             on_click=accion(self.app.reproductor.detener, sid, None)),
            ft.PopupMenuItem(content="Pre-escuchar", icon=ft.Icons.HEADPHONES,
                             on_click=accion(lambda: self.app.preescuchar(esp.sonido(sid)))),
        ]
        if self.app.bloqueado:
            return items + [ft.PopupMenuItem(content="Mostrar el archivo", icon=ft.Icons.FOLDER_OPEN,
                                             on_click=accion(lambda: mostrar_en_carpeta(esp.sonido(sid)["archivo"])))]
        items += [
            ft.PopupMenuItem(),
            ft.PopupMenuItem(content="Editar…", icon=ft.Icons.EDIT, on_click=accion(self.editar, sid)),
            ft.PopupMenuItem(content="Agregar a la secuencia", icon=ft.Icons.PLAYLIST_ADD,
                             on_click=accion(self._a_secuencia, sid)),
            ft.PopupMenuItem(content="Duplicar", icon=ft.Icons.CONTENT_COPY, on_click=accion(self._duplicar, sid)),
        ]
        for i, nombre in otros_bancos[:8]:
            items.append(ft.PopupMenuItem(content=f"Mover a «{nombre}»", icon=ft.Icons.DRIVE_FILE_MOVE_OUTLINE,
                                          on_click=accion(self._mover_a_banco, sid, i)))
        items += [
            ft.PopupMenuItem(content="Mostrar el archivo", icon=ft.Icons.FOLDER_OPEN,
                             on_click=accion(lambda: mostrar_en_carpeta(esp.sonido(sid)["archivo"]))),
            ft.PopupMenuItem(content="Quitar pad", icon=ft.Icons.DELETE_OUTLINE, on_click=accion(self.quitar, sid)),
        ]
        return items

    def pintar_estados(self, estados, forzar=False):
        cambiados = []
        for sid, pad in self.pads.items():
            if forzar:
                pad._firma = None
            if pad.pintar(estados.get(sid)):
                cambiados.append(pad.caja)
        if not forzar:
            actualizar(*cambiados)

    def destello(self, sid):
        pad = self.pads.get(sid)
        if pad is not None and self.app.visible("escenario"):
            self.app.page.run_task(destello, pad.caja)

    # ── Acciones ──

    async def _cambiar_modo(self, e):
        self.app.alternar_edicion(e.control.selected[0] == "edicion")

    @editable
    def editar(self, sid):
        from .editor import EditorSonido
        sonido = self.espectaculo.sonido(sid)
        if sonido is not None:
            EditorSonido(self.app, sonido)

    @editable
    def _a_secuencia(self, sid):
        self.espectaculo.agregar_cue(tipo="sonido", sonido=sid)
        self.app.cambio(que="Agregar cue")
        self.app.aviso(f"Agregado a la secuencia (cue {len(self.espectaculo.secuencia)})", "Ver",
                       lambda: self.app.ir_a("secuencia"), duracion=3000)

    @editable
    def _duplicar(self, sid):
        copia = self.espectaculo.duplicar(sid)
        if copia:
            self.app.cambio([copia], f"Duplicar «{copia['nombre']}»")

    @editable
    def _mover_a_banco(self, sid, banco):
        self.espectaculo.mover_a_banco(sid, banco)
        self.app.cambio(que="Mover a otro banco")
        self.app.aviso(f"Movido a «{self.espectaculo.bancos[banco]['nombre']}»", "Ir",
                       lambda: self.ir_banco(banco), duracion=3000)

    @editable
    def quitar(self, sid):
        sonido = self.espectaculo.sonido(sid)
        if sonido is None:
            return

        def quitar():
            self.app.reproductor.detener(sid, 0.2)
            self.espectaculo.quitar_sonido(sid)
            self.app.cambio(que=f"Quitar «{sonido['nombre']}»")

        self.app.confirmar(f"¿Quitar «{sonido['nombre']}»?",
                           "Se quita el pad (y sus cues). El archivo de audio no se borra.", "Quitar", quitar,
                           peligro=True)

    @editable
    async def _soltar(self, e):
        sid = getattr(e.src, "data", None)
        if sid is None:
            return
        self.espectaculo.mover(sid, self.banco, e.control.data)
        self.app.cambio(que="Mover pad")

    @editable
    async def _soltar_en_banco(self, e):
        sid = getattr(e.src, "data", None)
        banco = e.control.data
        if sid is None or banco == self.banco:
            return
        self._mover_a_banco(sid, banco)
