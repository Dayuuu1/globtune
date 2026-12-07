"""Espectáculos: el que está abierto, crear, abrir, guardar como, paquetes y recientes."""

import os
from datetime import datetime

import flet as ft

from globtune import config, demo
from globtune.utils import hace_cuanto, leer_json, mostrar_en_carpeta, plural, recortar

from .estilo import (COLORES, DEGRADADO_MARCA, accion, actualizar, etiqueta, icono_degradado, insignia, tarea, tarjeta,
                     texto_titulo)


class PaginaEspectaculos:
    def __init__(self, app):
        self.app = app
        self.nombre = ft.Text("", size=26, weight=ft.FontWeight.W_900, max_lines=2)
        self.ruta = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, selectable=True)
        self.insignias = ft.Row(spacing=6, wrap=True)
        self.notas = app.campo(label="Notas del evento", multiline=True, min_lines=3, max_lines=6, border_radius=12,
                               hint_text="Cliente, lugar, horario, contacto del técnico, pies de entrada…")

        async def guardar_notas(e):
            app.enfocar(self.notas, False)
            if app.espectaculo and (self.notas.value or "") != app.espectaculo.notas:
                app.espectaculo.notas = self.notas.value or ""
                app.cambio(que="Editar las notas del evento")

        self.notas.on_blur = guardar_notas
        actual = ft.Container(
            padding=1.5, border_radius=24, gradient=ft.LinearGradient(colors=DEGRADADO_MARCA + ["#EC4899"]),
            content=ft.Container(padding=20, border_radius=23, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW, content=ft.Column([
                ft.Row([
                    icono_degradado(ft.Icons.THEATER_COMEDY, DEGRADADO_MARCA, tam=60, radio=18),
                    ft.Column([etiqueta("Abierto ahora"), self.nombre, self.ruta], spacing=2, expand=True),
                ], spacing=16),
                self.insignias,
                ft.Row([
                    ft.OutlinedButton(content="Renombrar", icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
                                      on_click=accion(self._renombrar)),
                    ft.OutlinedButton(content="Guardar como…", icon=ft.Icons.SAVE_AS, on_click=tarea(app.guardar_como)),
                    ft.OutlinedButton(content="Exportar paquete…", icon=ft.Icons.ARCHIVE,
                                      on_click=tarea(app.exportar_paquete),
                                      tooltip="Un solo archivo .gtpack con el espectáculo y todos sus audios"),
                    ft.OutlinedButton(content="Abrir carpeta", icon=ft.Icons.FOLDER_OPEN,
                                      on_click=accion(self._abrir_carpeta)),
                ], spacing=8, wrap=True),
                self.notas,
            ], spacing=14)))

        def mosaico(icono, colores, titulo, texto, al_tocar):
            caja = tarjeta(ft.Column([
                icono_degradado(icono, colores, tam=42, radio=13),
                ft.Text(titulo, weight=ft.FontWeight.W_800, size=15),
                ft.Text(texto, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=6), on_click=al_tocar, padding=16, expand=True)
            caja.height = 142  # mismo alto para los cuatro aunque el texto ocupe una o dos líneas
            return caja

        acciones = ft.Row([
            mosaico(ft.Icons.ADD_CIRCLE, COLORES["violeta"], "Nuevo", "Un espectáculo vacío con su carpeta",
                    accion(self._nuevo)),
            mosaico(ft.Icons.FOLDER_OPEN, COLORES["azul"], "Abrir…", f"Un archivo {config.EXTENSION} o "
                    f"{config.EXTENSION_PAQUETE}", tarea(app.elegir_espectaculo)),
            mosaico(ft.Icons.UNARCHIVE, COLORES["turquesa"], "Importar paquete…",
                    "Trae un espectáculo armado en otra PC", tarea(self._importar)),
            mosaico(ft.Icons.AUTO_AWESOME, COLORES["naranja"], "Demostración",
                    "Efectos de ejemplo para probar todo", accion(self._demo)),
        ], spacing=12)
        self.recientes = ft.Column(spacing=8)
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=22, top=16, bottom=10), expand=True,
            content=ft.ListView(controls=[
                ft.Column([etiqueta("Tus shows"), texto_titulo("Espectáculos", 22)], spacing=0),
                actual,
                acciones,
                ft.Container(etiqueta("Recientes"), padding=ft.Padding.only(top=6, left=4)),
                self.recientes,
                ft.Text(f"Los espectáculos nuevos se guardan en {config.ESPECTACULOS_DIR}. Los cambios se guardan "
                        "solos.", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=14, expand=True, padding=ft.Padding.only(right=8, bottom=20)),
        )
        app.suscribir("espectaculo", self._si_visible)
        app.suscribir("cambios", self._si_visible)

    def _si_visible(self, *_):
        if self.app.visible("espectaculos"):
            self.al_mostrar()

    def al_mostrar(self):
        esp = self.app.espectaculo
        if esp is None:
            return
        self.nombre.value = esp.nombre
        self.ruta.value = esp.ruta
        r = esp.resumen()
        self.insignias.controls = [
            insignia(plural(r["sonidos"], "sonido"), icono=ft.Icons.GRAPHIC_EQ),
            insignia(plural(r["bancos"], "banco"), icono=ft.Icons.GRID_VIEW),
            insignia(plural(r["cues"], "cue"), icono=ft.Icons.PLAYLIST_PLAY),
            insignia(plural(r["atajos"], "tecla asignada", "teclas asignadas"), icono=ft.Icons.KEYBOARD),
        ] + ([insignia(f"Faltan {r['faltantes']}", "#7F1D1D", "#FECACA", ft.Icons.WARNING_ROUNDED)]
             if r["faltantes"] else [])
        if not self.app.escribiendo:
            self.notas.value = esp.notas
        self._pintar_recientes()
        actualizar(self.control)

    def _pintar_recientes(self):
        filas = []
        actual = os.path.normcase(self.app.espectaculo.ruta or "")
        for ruta in self.app.ajustes["recientes"]:
            existe = os.path.isfile(ruta)
            datos = leer_json(ruta, {}) if existe else {}
            nombre = datos.get("nombre") or os.path.splitext(os.path.basename(ruta))[0]
            sonidos = sum(len(b.get("sonidos", [])) for b in datos.get("bancos", []))
            try:
                cuando = hace_cuanto(datetime.fromtimestamp(os.path.getmtime(ruta)).isoformat()) if existe else ""
            except OSError:
                cuando = ""
            es_actual = os.path.normcase(ruta) == actual
            detalle = " · ".join(x for x in (plural(sonidos, "sonido") if existe else "No se encuentra el archivo",
                                             cuando, recortar(os.path.dirname(ruta), 70)) if x)
            filas.append(tarjeta(ft.Row([
                ft.Icon(ft.Icons.THEATER_COMEDY if existe else ft.Icons.ERROR_OUTLINE,
                        color=ft.Colors.PRIMARY if existe else "#F87171"),
                ft.Column([ft.Text(nombre, weight=ft.FontWeight.W_700),
                           ft.Text(detalle, size=12, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                                   overflow=ft.TextOverflow.ELLIPSIS)], spacing=1, expand=True),
                insignia("ABIERTO", ft.Colors.PRIMARY_CONTAINER, ft.Colors.ON_PRIMARY_CONTAINER) if es_actual else
                ft.Container(),
                ft.IconButton(ft.Icons.CLOSE, tooltip="Quitar de la lista", icon_size=18,
                              on_click=accion(self._quitar_reciente, ruta)),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=12,
                on_click=accion(self._abrir, ruta) if existe and not es_actual else None))
        self.recientes.controls = filas or [ft.Text("Todavía no abriste ningún espectáculo",
                                                    color=ft.Colors.ON_SURFACE_VARIANT)]

    # ── Acciones ──

    def _nuevo(self):
        self.app.pedir_texto("Nuevo espectáculo", "Nombre del evento", "", self.app.nuevo_espectaculo, "Crear",
                             ayuda="Se crea una carpeta en Documentos › GlobTune › Espectáculos. Te conviene copiar "
                                   "ahí los audios: así el espectáculo se mueve completo a otra PC.")

    def _renombrar(self):
        esp = self.app.espectaculo

        def guardar(nombre):
            esp.nombre = nombre
            self.app.page.title = f"{nombre} — {config.APP_NOMBRE}"
            self.app.cambio(que="Renombrar el espectáculo")
            actualizar(self.app.page)

        self.app.pedir_texto("Renombrar espectáculo", "Nombre", esp.nombre, guardar)

    def _abrir(self, ruta):
        if self.app.abrir_espectaculo(ruta):
            self.app.ir_a("escenario")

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
        try:
            ruta = demo.crear()
        except Exception as e:
            self.app.aviso(f"No se pudo crear la demostración: {e}")
            return
        if self.app.abrir_espectaculo(ruta):
            self.app.ir_a("escenario")

    def _quitar_reciente(self, ruta):
        self.app.ajustes.quitar_reciente(ruta)
        self._pintar_recientes()
        actualizar(self.recientes)
