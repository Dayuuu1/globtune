"""Inicio: la biblioteca de espectáculos (abrir, crear, importar) y el que está abierto, con sus notas.

Es la primera pantalla al abrir GlobTune. Cada espectáculo es una tarjeta con una portada que
dibuja en miniatura su primer banco de pads; al crear uno nuevo se abre en el Escenario para
cargarle los audios.
"""

import os
from datetime import datetime

import flet as ft

from globtune import biblioteca, config, demo
from globtune.utils import hace_cuanto, mostrar_en_carpeta, plural

from .estilo import (COLORES, DEGRADADO_MARCA, accion, actualizar, boton_principal, color_pad, etiqueta, insignia,
                     insignia_color, tarea, texto_titulo)

ORDENES = {"recientes": "Recientes", "nombre": "Nombre"}
TONOS = ["violeta", "azul", "turquesa", "rosa", "naranja", "indigo", "cian", "verde"]
B = ft.ResponsiveRowBreakpoint
COLUMNAS_TARJETA = {B.XS: 12, B.SM: 6, B.MD: 6, B.LG: 6, B.XL: 4, B.XXL: 3}
ALTO_PORTADA = 116
ALTO_TARJETA = 212
ROJO = "#F87171"


def saludo():
    hora = datetime.now().hour
    if 5 <= hora < 12:
        return "Buenos días"
    return "Buenas tardes" if 12 <= hora < 20 else "Buenas noches"


def portada(nombre, datos, alto, ancho=None, radio=0):
    """Miniatura del primer banco: cada pad con su color sobre un fondo propio del espectáculo.

    `datos` es {"columnas", "filas", "pads": {posición: color}}; sin pads muestra un ícono.
    """
    tono = COLORES[TONOS[sum(map(ord, nombre or "")) % len(TONOS)]]
    caja = ft.Container(
        height=alto, width=ancho, border_radius=radio,
        gradient=ft.LinearGradient(begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
                                   colors=[ft.Colors.with_opacity(0.50, tono[0]),
                                           ft.Colors.with_opacity(0.12, tono[1])]),
    )
    pads = (datos or {}).get("pads") or {}
    if not pads:
        caja.alignment = ft.Alignment.CENTER
        caja.content = ft.Icon(ft.Icons.THEATER_COMEDY, size=alto * 0.4, color=ft.Colors.with_opacity(0.9, tono[1]))
        return caja
    total = max(1, datos["columnas"])
    columnas, filas = min(total, 8), min(max(1, datos["filas"]), 5)

    def celda(pos):
        color = pads.get(pos)
        return ft.Container(expand=True, border_radius=4,
                            bgcolor=color_pad(color)[0] if color else ft.Colors.with_opacity(0.10, ft.Colors.ON_SURFACE))

    caja.padding = 12
    caja.content = ft.Column([
        ft.Row([celda(f * total + c) for c in range(columnas)], spacing=4, expand=True,
               vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        for f in range(filas)], spacing=4, expand=True)
    return caja


def portada_de(espectaculo):
    banco = espectaculo.bancos[0] if espectaculo.bancos else None
    if banco is None:
        return None
    return {"columnas": banco["columnas"], "filas": banco["filas"],
            "pads": {s["pos"]: s["color"] for s in banco["sonidos"]}}


class PaginaInicio:
    def __init__(self, app):
        self.app = app
        self.orden = "recientes"
        self.saludo = etiqueta("")
        self.busqueda = app.campo(hint_text="Buscar espectáculo", prefix_icon=ft.Icons.SEARCH, dense=True,
                                  border_radius=12, width=240, on_change=self._buscar)
        self.contador = ft.Text("", size=11, weight=ft.FontWeight.W_700, color=ft.Colors.ON_SURFACE_VARIANT)

        cabecera = ft.Row([
            ft.Column([
                self.saludo,
                texto_titulo("Tus espectáculos", 26),
                ft.Text("Elige un evento para seguir preparándolo o crea uno nuevo.", size=13,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=2, expand=True),
            ft.OutlinedButton(content="Importar paquete…", icon=ft.Icons.UNARCHIVE, on_click=tarea(self._importar),
                              tooltip="Un archivo .gtpack con un espectáculo armado en otra PC"),
            ft.OutlinedButton(content="Abrir…", icon=ft.Icons.FOLDER_OPEN, on_click=tarea(app.elegir_espectaculo),
                              tooltip=f"Un archivo {config.EXTENSION} o {config.EXTENSION_PAQUETE}"),
            boton_principal("Nuevo espectáculo", ft.Icons.ADD, accion(self._nuevo), alto=42, tam_texto=14),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # ── El espectáculo abierto ──
        self.portada_actual = ft.Container(width=212, height=136, border_radius=14,
                                           clip_behavior=ft.ClipBehavior.ANTI_ALIAS)
        self.nombre = ft.Text("", size=24, weight=ft.FontWeight.W_900, max_lines=2,
                              overflow=ft.TextOverflow.ELLIPSIS)
        self.ruta = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS)
        self.insignias = ft.Row(spacing=6, wrap=True, run_spacing=6)
        self.notas = app.campo(label="Notas del evento", multiline=True, min_lines=5, max_lines=7, border_radius=12,
                               text_size=13, hint_text="Cliente, lugar, horario, contacto del técnico, pies de entrada…")

        async def guardar_notas(e):
            app.enfocar(self.notas, False)
            if app.espectaculo and (self.notas.value or "") != app.espectaculo.notas:
                app.espectaculo.notas = self.notas.value or ""
                app.cambio(que="Editar las notas del evento")

        self.notas.on_blur = guardar_notas
        mas = ft.PopupMenuButton(
            icon=ft.Icons.MORE_HORIZ, tooltip="Más acciones",
            items=[
                ft.PopupMenuItem(content="Renombrar…", icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
                                 on_click=accion(self._renombrar)),
                ft.PopupMenuItem(content="Guardar como…", icon=ft.Icons.SAVE_AS, on_click=tarea(app.guardar_como)),
                ft.PopupMenuItem(content="Abrir la carpeta", icon=ft.Icons.FOLDER_OPEN,
                                 on_click=accion(self._abrir_carpeta)),
            ])
        acciones = ft.Row([
            boton_principal("Continuar", ft.Icons.PLAY_ARROW_ROUNDED, accion(app.ir_a, "escenario"), alto=40,
                            tam_texto=14, tooltip="Ir al Escenario"),
            ft.OutlinedButton(content="Exportar paquete…", icon=ft.Icons.ARCHIVE, on_click=tarea(app.exportar_paquete),
                              tooltip="Un solo archivo .gtpack con el espectáculo y todos sus audios, para llevarlo "
                                      "a otra PC"),
            mas,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)  # sin wrap: el botón con degradado se estiraría
        actual = ft.Container(
            padding=1.5, border_radius=22, gradient=ft.LinearGradient(colors=DEGRADADO_MARCA + ["#EC4899"]),
            content=ft.Container(
                padding=18, border_radius=21, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                content=ft.ResponsiveRow([
                    ft.Row([
                        self.portada_actual,
                        ft.Column([etiqueta("Abierto ahora", ft.Colors.PRIMARY), self.nombre, self.insignias,
                                   self.ruta, ft.Container(acciones, padding=ft.Padding.only(top=4))],
                                   spacing=6, expand=True),
                    ], spacing=18, vertical_alignment=ft.CrossAxisAlignment.START,
                        col={B.XS: 12, B.XL: 8}),
                    ft.Container(self.notas, col={B.XS: 12, B.XL: 4}),
                ], spacing=18, run_spacing=14, vertical_alignment=ft.CrossAxisAlignment.START),
            ),
        )

        # ── Biblioteca ──
        self.selector_orden = ft.SegmentedButton(
            segments=[ft.Segment(value=k, label=ft.Text(t)) for k, t in ORDENES.items()], selected=[self.orden],
            show_selected_icon=False, on_change=self._ordenar)
        barra = ft.Row([
            etiqueta("Biblioteca"),
            self.contador,
            ft.Container(expand=True),
            ft.TextButton(content="Demostración", icon=ft.Icons.AUTO_AWESOME, on_click=accion(self._demo),
                          tooltip="Un espectáculo de ejemplo con efectos y música para probar todo"),
            self.busqueda,
            self.selector_orden,
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.grilla = ft.ResponsiveRow(spacing=14, run_spacing=14)
        self.pie = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=14, top=16, bottom=10), expand=True,
            content=ft.ListView(controls=[cabecera, actual, ft.Container(barra, padding=ft.Padding.only(top=8)),
                                          self.grilla, self.pie],
                                spacing=14, expand=True, padding=ft.Padding.only(right=8, bottom=24)),
        )
        app.suscribir("espectaculo", self._si_visible)
        app.suscribir("cambios", self._si_visible)

    def _si_visible(self, *_):
        if self.app.visible("inicio"):
            self.al_mostrar()

    # ── Pintado ──

    def al_mostrar(self):
        esp = self.app.espectaculo
        self.saludo.value = saludo().upper()
        if esp is not None:
            r = esp.resumen()
            self.nombre.value = esp.nombre
            self.ruta.value = esp.ruta
            self.ruta.tooltip = esp.ruta
            demo_abierta = esp.ruta and os.path.normcase(esp.ruta) == os.path.normcase(config.DEMO_ESPECTACULO)
            self.insignias.controls = (
                ([insignia("EJEMPLO", ft.Colors.TERTIARY, ft.Colors.WHITE, ft.Icons.AUTO_AWESOME)]
                 if demo_abierta else [])
                + [insignia(plural(r["sonidos"], "sonido"), icono=ft.Icons.GRAPHIC_EQ),
                   insignia(plural(r["bancos"], "banco"), icono=ft.Icons.GRID_VIEW),
                   insignia(plural(r["cues"], "cue"), icono=ft.Icons.PLAYLIST_PLAY),
                   insignia(plural(r["listas"], "lista de música", "listas de música"), icono=ft.Icons.QUEUE_MUSIC),
                   insignia(plural(r["atajos"], "tecla asignada", "teclas asignadas"), icono=ft.Icons.KEYBOARD)]
                + ([insignia_color(f"Faltan {r['faltantes']}", ROJO, ft.Icons.WARNING_ROUNDED)]
                   if r["faltantes"] else []))
            self.portada_actual.content = portada(esp.nombre, portada_de(esp), 136, 212)
            if not self.app.escribiendo:
                self.notas.value = esp.notas
        self._pintar_grilla()
        self.pie.value = (f"Los espectáculos nuevos se guardan en {config.ESPECTACULOS_DIR}, cada uno en su carpeta. "
                          "Los cambios se guardan solos.")
        actualizar(self.control)

    def _pintar_grilla(self):
        esp = self.app.espectaculo
        actual = os.path.normcase(os.path.abspath(esp.ruta)) if esp is not None and esp.ruta else ""
        fichas = biblioteca.buscar(self.app.ajustes["recientes"])
        for i, f in enumerate(fichas):
            if f["existe"] and os.path.normcase(os.path.abspath(f["ruta"])) == actual:
                # Lo que todavía no se guardó (el guardado espera un momento) se ve igual.
                r = esp.resumen()
                fichas[i] = {**f, "nombre": esp.nombre, "sonidos": r["sonidos"], "bancos": r["bancos"],
                             "listas": r["listas"], "faltan": r["faltantes"] + len(esp.pistas_faltantes()),
                             "portada": portada_de(esp), "actual": True}
        texto = (self.busqueda.value or "").strip().lower()
        visibles = [f for f in fichas if not texto or all(p in f["nombre"].lower() for p in texto.split())]
        if self.orden == "nombre":
            visibles.sort(key=lambda f: f["nombre"].lower())
        self.contador.value = plural(len(fichas), "espectáculo")
        tarjetas = [self._tarjeta_nueva()] if not texto else []
        tarjetas += [self._tarjeta(f) for f in visibles]
        if texto and not visibles:
            tarjetas.append(ft.Container(
                padding=ft.Padding.symmetric(vertical=24), alignment=ft.Alignment.CENTER,
                content=ft.Text(f"Ningún espectáculo se llama «{self.busqueda.value.strip()}»",
                                color=ft.Colors.ON_SURFACE_VARIANT)))
        self.grilla.controls = tarjetas

    def _con_hover(self, caja, color):
        caja.animate_scale = ft.Animation(140, ft.AnimationCurve.EASE_OUT)
        borde = caja.border

        async def hover(e):
            encima = bool(e.data)
            caja.scale = 1.012 if encima else 1.0
            caja.border = ft.Border.all(1.5, color) if encima else borde
            caja.shadow = ft.BoxShadow(blur_radius=24, spread_radius=-8, offset=ft.Offset(0, 8),
                                       color=ft.Colors.with_opacity(0.45, color)) if encima else None
            actualizar(caja)

        caja.on_hover = hover
        return caja

    def _tarjeta_nueva(self):
        caja = ft.Container(
            col=COLUMNAS_TARJETA, height=ALTO_TARJETA, border_radius=16, ink=True, on_click=accion(self._nuevo),
            border=ft.Border.all(1, ft.Colors.OUTLINE), alignment=ft.Alignment.CENTER,
            bgcolor=ft.Colors.with_opacity(0.06, ft.Colors.PRIMARY), tooltip="Crear un espectáculo vacío",
            content=ft.Column([
                ft.Container(width=56, height=56, border_radius=28, alignment=ft.Alignment.CENTER,
                             gradient=ft.LinearGradient(colors=DEGRADADO_MARCA),
                             content=ft.Icon(ft.Icons.ADD, color=ft.Colors.WHITE, size=30)),
                ft.Text("Nuevo espectáculo", size=15, weight=ft.FontWeight.W_800),
                ft.Text("Una carpeta propia para los audios de tu evento", size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT, text_align=ft.TextAlign.CENTER),
            ], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding.symmetric(horizontal=20),
        )
        return self._con_hover(caja, "#7C3AED")

    def _tarjeta(self, f):
        es_actual = f.get("actual", False)
        abre = f["existe"] and f["valido"]
        marcas = []
        if es_actual:
            marcas.append(insignia("ABIERTO", ft.Colors.PRIMARY, ft.Colors.ON_PRIMARY, ft.Icons.CIRCLE, tam=10))
        if f.get("demo"):
            marcas.append(insignia("EJEMPLO", ft.Colors.TERTIARY, ft.Colors.WHITE, ft.Icons.AUTO_AWESOME, tam=10))
        if not f["existe"]:
            marcas.append(insignia("NO SE ENCUENTRA", "#7F1D1D", "#FECACA", ft.Icons.ERROR_OUTLINE, tam=10))
        elif not f["valido"]:
            marcas.append(insignia("ARCHIVO DAÑADO", "#7F1D1D", "#FECACA", ft.Icons.ERROR_OUTLINE, tam=10))
        elif f["faltan"]:
            marcas.append(insignia(f"FALTAN {f['faltan']}", "#7F1D1D", "#FECACA", ft.Icons.WARNING_ROUNDED, tam=10))
        cubierta = ft.Stack([
            portada(f["nombre"], f["portada"], ALTO_PORTADA),
            ft.Container(ft.Row(marcas, spacing=6), left=10, top=10),
        ], height=ALTO_PORTADA)
        if abre:
            partes = [plural(f["sonidos"], "sonido"), plural(f["bancos"], "banco")]
            if f["listas"]:
                partes.append(plural(f["listas"], "lista", "listas") + " de música")
            detalle = " · ".join(partes)
            cuando = hace_cuanto(datetime.fromtimestamp(f["modificado"]).isoformat())
            fecha = f"Modificado {cuando}" if cuando else ""
        else:
            detalle = os.path.dirname(f["ruta"])
            fecha = "Quítalo de la lista o búscalo con «Abrir…»"
        opciones = []
        if abre and not es_actual:
            opciones.append(ft.PopupMenuItem(content="Abrir", icon=ft.Icons.PLAY_ARROW,
                                             on_click=accion(self._abrir, f["ruta"])))
        if f["existe"]:
            opciones.append(ft.PopupMenuItem(content="Mostrar en la carpeta", icon=ft.Icons.FOLDER_OPEN,
                                             on_click=accion(mostrar_en_carpeta, f["ruta"])))
        if f["reciente"] and not f["en_carpeta"] and not es_actual:
            opciones.append(ft.PopupMenuItem(content="Quitar de la lista", icon=ft.Icons.CLOSE,
                                             on_click=accion(self._quitar_reciente, f["ruta"])))
        cuerpo = ft.Container(
            padding=ft.Padding.only(left=14, right=2, top=10, bottom=8),
            content=ft.Row([
                ft.Column([
                    ft.Text(f["nombre"], size=15, weight=ft.FontWeight.W_800, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(detalle, size=12, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Row([ft.Icon(ft.Icons.SCHEDULE, size=13, color=ft.Colors.ON_SURFACE_VARIANT),
                            ft.Text(fecha, size=11, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS, expand=True)], spacing=4)
                    if fecha else ft.Container(),
                ], spacing=2, expand=True),
                ft.PopupMenuButton(icon=ft.Icons.MORE_VERT, icon_size=18, tooltip="Opciones", items=opciones)
                if opciones else ft.Container(),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.START),
        )
        caja = ft.Container(
            col=COLUMNAS_TARJETA, height=ALTO_TARJETA, border_radius=16, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1.5, ft.Colors.PRIMARY) if es_actual else ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS, ink=abre, opacity=1.0 if abre else 0.7,
            on_click=accion(self._abrir, f["ruta"]) if abre else None,
            tooltip=("Seguir con este espectáculo" if es_actual else "Abrir") if abre else None,
            content=ft.Column([cubierta, cuerpo], spacing=0),
        )
        return self._con_hover(caja, "#A78BFA") if abre else caja

    # ── Acciones ──

    async def _buscar(self, e):
        self._pintar_grilla()
        actualizar(self.grilla, self.contador)

    async def _ordenar(self, e):
        self.orden = e.control.selected[0]
        self._pintar_grilla()
        actualizar(self.grilla)

    def _nuevo(self):
        self.app.pedir_texto(
            "Nuevo espectáculo", "Nombre del evento", "", self.app.nuevo_espectaculo, "Crear",
            ayuda="Se crea una carpeta en Documentos › GlobTune › Espectáculos y se abre para que le cargues los "
                  "audios. Te conviene copiar ahí tus archivos: así el espectáculo se mueve completo a otra PC.",
            sugerencia="Por ejemplo: Graduación 2026, Concurso de talentos")

    def _abrir(self, ruta):
        esp = self.app.espectaculo
        if esp is None or not esp.ruta or os.path.normcase(esp.ruta) != os.path.normcase(ruta):
            if not self.app.abrir_espectaculo(ruta):
                self.al_mostrar()
                return
        self.app.ir_a("escenario")

    def _renombrar(self):
        esp = self.app.espectaculo

        def guardar(nombre):
            esp.nombre = nombre
            self.app.page.title = f"{nombre} — {config.APP_NOMBRE}"
            self.app.cambio(que="Renombrar el espectáculo")
            actualizar(self.app.page)

        self.app.pedir_texto("Renombrar espectáculo", "Nombre", esp.nombre, guardar)

    def _abrir_carpeta(self):
        if self.app.espectaculo and self.app.espectaculo.carpeta:
            mostrar_en_carpeta(self.app.espectaculo.carpeta)

    async def _importar(self):
        try:
            archivos = await self.app.selector.pick_files(
                dialog_title="Importar paquete", file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[config.EXTENSION_PAQUETE[1:]])
        except Exception as e:
            self.app.aviso(f"No se pudo abrir el selector: {e}")
            return
        ruta = next((a.path for a in archivos or [] if a.path), None)
        if ruta:
            self.app.importar_paquete(ruta)

    def _demo(self):
        abrir_demo(self.app)

    def _quitar_reciente(self, ruta):
        self.app.ajustes.quitar_reciente(ruta)
        self._pintar_grilla()
        actualizar(self.grilla, self.contador)


def abrir_demo(app):
    """Abre (y si hace falta, prepara) el espectáculo de demostración en el Escenario."""
    if not app.puede_editar():  # con el show bloqueado no se cambia de espectáculo
        return
    try:
        ruta = demo.crear()
    except Exception as e:
        app.aviso(f"No se pudo preparar la demostración: {e}")
        return
    if app.abrir_espectaculo(ruta):
        app.ir_a("escenario")
