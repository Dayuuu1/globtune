"""Sonidos: todos los pads del espectáculo en una lista con buscador, filtros y archivos que faltan."""

import os

import flet as ft

from globtune import atajos
from globtune.espectaculo import MODOS
from globtune.utils import mostrar_en_carpeta, plural, tiempo

from .estilo import (accion, actualizar, chip_opcion, color_pad, editable, estado_vacio, etiqueta, insignia,
                     insignia_color, tarea, tecla, texto_titulo)

FILTROS = [("Todos", None), ("Con tecla", ft.Icons.KEYBOARD), ("Música", ft.Icons.MUSIC_NOTE),
           ("Anuncios", ft.Icons.CAMPAIGN), ("En bucle", ft.Icons.REPEAT), ("Faltan", ft.Icons.WARNING_ROUNDED)]
ORDENES = {"Banco": ft.Icons.GRID_VIEW, "Nombre": ft.Icons.SORT_BY_ALPHA, "Duración": ft.Icons.TIMER,
           "Tecla": ft.Icons.KEYBOARD}


class PaginaSonidos:
    def __init__(self, app):
        self.app = app
        self.filtro = "Todos"
        self.orden = "Banco"
        self.filas = {}
        self.resumen = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.busqueda = app.campo(hint_text="Buscar por nombre, archivo, banco o tecla", prefix_icon=ft.Icons.SEARCH,
                                  border_radius=24, filled=True, dense=True, border_color=ft.Colors.TRANSPARENT,
                                  expand=True)

        async def buscar(_=None):
            self._pintar()

        self.busqueda.on_change = buscar
        self.chips = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO)
        self.menu_orden = ft.PopupMenuButton(icon=ft.Icons.SORT, tooltip="Ordenar", items=[
            ft.PopupMenuItem(content=nombre, icon=icono, on_click=accion(self._ordenar, nombre))
            for nombre, icono in ORDENES.items()])
        cabecera = ft.Row([
            ft.Column([etiqueta("Biblioteca del espectáculo"), texto_titulo("Sonidos", 22), self.resumen], spacing=0,
                      expand=True),
            ft.OutlinedButton(content="Igualar volúmenes…", icon=ft.Icons.EQUALIZER, on_click=accion(self._igualar),
                              tooltip="Mide la sonoridad (LUFS) y ajusta los pads para que suenen parejos"),
            ft.OutlinedButton(content="Buscar faltantes…", icon=ft.Icons.TRAVEL_EXPLORE,
                              on_click=tarea(app.buscar_faltantes)),
            ft.OutlinedButton(content="Carpeta…", icon=ft.Icons.CREATE_NEW_FOLDER,
                              on_click=tarea(app.agregar_desde_carpeta)),
            ft.FilledButton(content="Agregar audios", icon=ft.Icons.AUDIO_FILE,
                            on_click=tarea(app.agregar_desde_selector)),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        encabezado = ft.Container(
            padding=ft.Padding.only(left=16, right=16, bottom=4),
            content=ft.Row([
                ft.Text("SONIDO", size=11, weight=ft.FontWeight.W_700, color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
                ft.Text("TECLA", size=11, weight=ft.FontWeight.W_700, color=ft.Colors.ON_SURFACE_VARIANT, width=70),
                ft.Text("MODO", size=11, weight=ft.FontWeight.W_700, color=ft.Colors.ON_SURFACE_VARIANT, width=110),
                ft.Text("DURACIÓN", size=11, weight=ft.FontWeight.W_700, color=ft.Colors.ON_SURFACE_VARIANT, width=80),
                ft.Container(width=176),
            ], spacing=10))
        self.lista = ft.ListView(expand=True, spacing=6, padding=ft.Padding.only(bottom=10))
        self.vacio = estado_vacio(ft.Icons.LIBRARY_MUSIC, "Sin sonidos", "Agrega audios para crear pads.")
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=22, top=16, bottom=10), expand=True,
            content=ft.Column([cabecera, ft.Row([self.busqueda, self.menu_orden]), self.chips, encabezado,
                               ft.Stack([self.lista, self.vacio], expand=True)], spacing=12, expand=True),
        )
        app.suscribir("espectaculo", self._si_visible)
        app.suscribir("cambios", self._si_visible)
        app.suscribir("duraciones", self._si_visible)

    @editable
    def _igualar(self):
        from .igualar import Igualar
        if not any(True for _ in self.app.espectaculo.sonidos()):
            self.app.aviso("Agrega sonidos primero")
            return
        Igualar(self.app)

    def _si_visible(self, *_):
        if self.app.visible("sonidos"):
            self.al_mostrar()

    def al_mostrar(self):
        self._pintar()

    # ── Pintado ──

    def _visibles(self):
        esp = self.app.espectaculo
        texto = (self.busqueda.value or "").strip().lower()
        resultado = []
        for i, sonido in esp.sonidos():
            falta = not sonido["archivo"] or not os.path.isfile(sonido["archivo"])
            if self.filtro == "Con tecla" and not sonido["atajo"]:
                continue
            if self.filtro == "Música" and not sonido["musica"]:
                continue
            if self.filtro == "Anuncios" and not sonido["atenua"]:
                continue
            if self.filtro == "En bucle" and not sonido["bucle"]:
                continue
            if self.filtro == "Faltan" and not falta:
                continue
            pajar = f"{sonido['nombre']} {os.path.basename(sonido['archivo'])} {esp.bancos[i]['nombre']} " \
                    f"{sonido['atajo']}".lower()
            if texto and not all(p in pajar for p in texto.split()):
                continue
            resultado.append((i, sonido, falta))
        if self.orden == "Nombre":
            resultado.sort(key=lambda x: x[1]["nombre"].lower())
        elif self.orden == "Duración":
            resultado.sort(key=lambda x: -(self.app.duraciones.get(x[1]["id"]) or 0))
        elif self.orden == "Tecla":
            resultado.sort(key=lambda x: (not x[1]["atajo"], x[1]["atajo"]))
        else:
            resultado.sort(key=lambda x: (x[0], x[1]["pos"]))
        return resultado

    def _pintar(self):
        esp = self.app.espectaculo
        if esp is None:
            return
        todos = [s for _, s in esp.sonidos()]
        total = sum(d for d in (self.app.duraciones.get(s["id"]) for s in todos) if d)
        faltan = len(esp.faltantes())
        self.resumen.value = " · ".join(x for x in (
            plural(len(todos), "sonido"), f"{tiempo(total)} en total" if total else "",
            f"faltan {faltan}" if faltan else "", f"orden: {self.orden.lower()}") if x)
        self.chips.controls = [chip_opcion(nombre, self.filtro == nombre, accion(self._filtrar, nombre), icono)
                               for nombre, icono in FILTROS]
        visibles = self._visibles()
        self.filas = {}
        self.lista.controls = [self._fila(i, s, falta) for i, s, falta in visibles[:500]]
        self.vacio.visible = not visibles
        textos = self.vacio.content.controls
        textos[1].value = "Sin resultados" if todos else "Sin sonidos"
        textos[2].value = "Prueba con otra búsqueda o cambia el filtro." if todos else "Agrega audios para crear pads."
        actualizar(self.control)

    def _fila(self, banco, sonido, falta):
        esp = self.app.espectaculo
        intenso, claro = color_pad(sonido["color"])
        sid = sonido["id"]
        duracion = self.app.duraciones.get(sid)
        detalles = [insignia(esp.bancos[banco]["nombre"], icono=ft.Icons.GRID_VIEW)]
        if sonido["musica"]:
            detalles.append(insignia_color("Música", "#A78BFA", ft.Icons.MUSIC_NOTE))
        if sonido["atenua"]:
            detalles.append(insignia_color("Anuncio", "#22D3EE", ft.Icons.CAMPAIGN))
        if sonido["bucle"]:
            detalles.append(insignia_color("Bucle", "#34D399", ft.Icons.REPEAT))
        if sonido["grupo"]:
            detalles.append(insignia_color(f"Grupo {sonido['grupo']}", "#FBBF24"))
        if falta:
            detalles.append(insignia_color("Falta el archivo", "#F87171", ft.Icons.WARNING_ROUNDED))
        boton_disparar = ft.IconButton(ft.Icons.PLAY_ARROW, tooltip="Disparar (salida principal)",
                                       on_click=accion(lambda: self.app.disparar(esp.sonido(sid))), disabled=falta)
        caja = ft.Container(
            padding=ft.Padding.only(left=12, right=8, top=8, bottom=8), border_radius=14,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            on_click=accion(self.app.escenario.editar, sid), ink=True,
            content=ft.Row([
                ft.Container(width=6, height=44, border_radius=3, bgcolor=intenso),
                ft.Column([
                    ft.Text(sonido["nombre"], weight=ft.FontWeight.W_700, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(os.path.basename(sonido["archivo"]) or "(sin archivo)", size=12,
                            color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Row(detalles, spacing=6, wrap=True),
                ], spacing=3, expand=True),
                ft.Container(tecla(atajos.visible(sonido["atajo"])) if sonido["atajo"] else None, width=70,
                             alignment=ft.Alignment.CENTER_LEFT),
                ft.Text(MODOS[sonido["modo"]], size=12, width=110, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Text(tiempo(duracion) if duracion else "—", size=13, width=80, font_family="Consolas"),
                boton_disparar,
                ft.IconButton(ft.Icons.HEADPHONES, tooltip="Pre-escuchar", disabled=falta,
                              on_click=accion(lambda: self.app.preescuchar(esp.sonido(sid)))),
                ft.IconButton(ft.Icons.PLAYLIST_ADD, tooltip="Agregar a la secuencia",
                              on_click=accion(self.app.escenario._a_secuencia, sid)),
                ft.IconButton(ft.Icons.FOLDER_OPEN, tooltip="Mostrar el archivo", disabled=falta,
                              on_click=accion(lambda: mostrar_en_carpeta(esp.sonido(sid)["archivo"]))),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        self.filas[sid] = {"caja": caja, "boton": boton_disparar, "sonando": False, "color": claro}
        return caja

    def refrescar_vivo(self, estados):
        cambiados = []
        for sid, fila in self.filas.items():
            sonando = sid in estados
            if sonando != fila["sonando"]:
                fila["sonando"] = sonando
                fila["caja"].border = ft.Border.all(2 if sonando else 1, fila["color"] if sonando else
                                                    ft.Colors.OUTLINE_VARIANT)
                fila["boton"].icon = ft.Icons.GRAPHIC_EQ if sonando else ft.Icons.PLAY_ARROW
                cambiados.append(fila["caja"])
        actualizar(*cambiados)

    # ── Acciones ──

    def _filtrar(self, nombre):
        self.filtro = nombre
        self._pintar()

    def _ordenar(self, nombre):
        self.orden = nombre
        self._pintar()
