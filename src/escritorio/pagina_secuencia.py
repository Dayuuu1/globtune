"""Secuencia (modo teatro): la lista ordenada de cues del evento y un gran botón GO.

GO (o la barra espaciadora) dispara la cue en espera; las siguientes pueden arrancar solas
junto con la anterior o al terminar, con una espera en segundos. Las cues se reordenan
arrastrándolas por el asa de la derecha.
"""

import flet as ft

from globtune.espectaculo import CONTINUAR, TIPOS_CUE, hora_valida
from globtune.utils import plural, recortar, texto_falta, tiempo

from .estilo import (DEGRADADO_GO, DEGRADADO_MARCA, DEGRADADO_PANICO, accion, actualizar, color_pad, degradado,
                     editable, estado_vacio, etiqueta, insignia, tecla, texto_titulo)

ICONOS_CONTINUAR = {"manual": ft.Icons.TOUCH_APP, "con_anterior": ft.Icons.CALL_MERGE,
                    "al_terminar": ft.Icons.KEYBOARD_TAB, "hora": ft.Icons.SCHEDULE}


def texto_continuar(cue):
    if cue["continuar"] == "hora":
        return f"A las {cue['hora']}"
    return CONTINUAR[cue["continuar"]] + (f" +{cue['espera']:g} s" if cue["espera"] else "")


class PaginaSecuencia:
    def __init__(self, app):
        self.app = app
        self.filas = {}
        self.resumen = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        menu = ft.PopupMenuButton(
            content=ft.Container(
                content=ft.Row([ft.Icon(ft.Icons.ADD, color=ft.Colors.WHITE, size=18),
                                ft.Text("Agregar cue", color=ft.Colors.WHITE, weight=ft.FontWeight.W_700)],
                               spacing=6, tight=True),
                gradient=degradado(DEGRADADO_MARCA), border_radius=20,
                padding=ft.Padding.symmetric(horizontal=14, vertical=9)),
            items=[
                ft.PopupMenuItem(content="Reproducir un sonido…", icon=ft.Icons.PLAY_ARROW,
                                 on_click=accion(self._elegir_sonido, "sonido")),
                ft.PopupMenuItem(content="Detener un sonido…", icon=ft.Icons.STOP,
                                 on_click=accion(self._elegir_sonido, "detener")),
                ft.PopupMenuItem(content="Reproducir una lista de música…", icon=ft.Icons.QUEUE_MUSIC,
                                 on_click=accion(self._elegir_lista)),
                ft.PopupMenuItem(content="Detener la música", icon=ft.Icons.MUSIC_OFF,
                                 on_click=accion(self._agregar, "detener_lista", None)),
                ft.PopupMenuItem(content="Detener todo", icon=ft.Icons.STOP_CIRCLE,
                                 on_click=accion(self._agregar, "detener_todo", None)),
            ])
        cabecera = ft.Row([
            ft.Column([etiqueta("Secuencia"), texto_titulo("Lista de cues", 22), self.resumen], spacing=0,
                      expand=True),
            ft.OutlinedButton(content="Volver al inicio", icon=ft.Icons.FIRST_PAGE,
                              on_click=accion(app.reiniciar_secuencia)),
            menu,
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # Panel GO
        self.en_espera = ft.Text("", size=26, weight=ft.FontWeight.W_900, max_lines=2,
                                 overflow=ft.TextOverflow.ELLIPSIS)
        self.nota = ft.Text("", size=14, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=2)
        self.despues = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.cuenta = ft.Text("", size=13, weight=ft.FontWeight.W_800, color="#22C55E")
        boton_go = ft.Container(
            width=124, height=124, border_radius=62, gradient=degradado(DEGRADADO_GO), ink=True,
            on_click=accion(app.go), alignment=ft.Alignment.CENTER, tooltip="Disparar la cue en espera",
            shadow=ft.BoxShadow(blur_radius=28, spread_radius=-6, color=ft.Colors.with_opacity(0.55, "#22C55E")),
            content=ft.Column([ft.Text("GO", size=40, weight=ft.FontWeight.W_900, color=ft.Colors.WHITE),
                               tecla("Espacio", oscuro=True)], tight=True, spacing=2,
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        )
        panel_go = ft.Container(
            padding=1.5, border_radius=24, gradient=degradado(["#059669", "#06B6D4", "#7C3AED"]),
            content=ft.Container(
                padding=18, border_radius=23, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                content=ft.Row([
                    boton_go,
                    ft.Column([etiqueta("En espera", "#22C55E"), self.en_espera, self.nota, self.cuenta, self.despues],
                              spacing=3, expand=True),
                    ft.Column([
                        ft.Row([ft.IconButton(ft.Icons.SKIP_PREVIOUS, tooltip="Cue anterior",
                                              on_click=accion(self._mover_espera, -1)),
                                ft.IconButton(ft.Icons.SKIP_NEXT, tooltip="Saltar a la siguiente",
                                              on_click=accion(self._mover_espera, 1))], spacing=0),
                        ft.Container(
                            content=ft.Row([ft.Icon(ft.Icons.STOP_CIRCLE, color=ft.Colors.WHITE, size=18),
                                            ft.Text("Detener", color=ft.Colors.WHITE, weight=ft.FontWeight.W_800)],
                                           spacing=6, tight=True),
                            gradient=degradado(DEGRADADO_PANICO), border_radius=18, ink=True,
                            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                            on_click=accion(app.detener_todo), tooltip="Detener todo (Esc)"),
                    ], horizontal_alignment=ft.CrossAxisAlignment.END, spacing=8),
                ], spacing=22, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ),
        )
        self.lista = ft.ReorderableListView(expand=True, on_reorder=self._reordenar, spacing=6,
                                            padding=ft.Padding.only(right=8, bottom=10))
        self.vacio = estado_vacio(
            ft.Icons.PLAYLIST_PLAY, "Arma el orden del evento",
            "Agrega cues en el orden en que van a sonar: música de ingreso, anuncio, redoble, aplausos… "
            "Durante el evento solo aprietas Espacio. También puedes agregar un pad desde su menú (clic derecho).",
            ft.FilledButton(content="Agregar el primer sonido", icon=ft.Icons.ADD,
                            on_click=accion(self._elegir_sonido, "sonido")))
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=22, top=16, bottom=10), expand=True,
            content=ft.Column([cabecera, panel_go, ft.Stack([self.lista, self.vacio], expand=True)], spacing=14,
                              expand=True),
        )
        app.suscribir("espectaculo", self._si_visible)
        app.suscribir("cambios", self._si_visible)
        app.suscribir("secuencia", self._si_visible)

    # ── Pintado ──

    def _si_visible(self, *_):
        if self.app.visible("secuencia"):
            self.al_mostrar()

    def al_mostrar(self):
        esp = self.app.espectaculo
        if esp is None:
            return
        cues = esp.secuencia
        self.resumen.value = (f"{plural(len(cues), 'cue')} · Espacio = GO · Esc = detener todo"
                              if cues else "Todavía no hay cues")
        self.filas = {}
        self.lista.controls = [self._fila(i, cue) for i, cue in enumerate(cues)]
        self.vacio.visible = not cues
        self._pintar_go()
        actualizar(self.control)

    def _descripcion(self, cue):
        esp = self.app.espectaculo
        if cue["tipo"] in ("detener_todo", "detener_lista"):
            fade = cue.get("fade")
            por_defecto = "Con el fundido de Ajustes" if cue["tipo"] == "detener_todo" else                 "Con el fundido de la lista"
            return esp.nombre_cue(cue), "gris", (f"Fundido de {fade:.1f} s" if fade is not None else por_defecto)
        if cue["tipo"] == "lista":
            lista = esp.lista(cue["lista"])
            if lista is None:
                return "(lista quitada)", "gris", ""
            return esp.nombre_cue(cue), "violeta", (f"{plural(len(lista['pistas']), 'canción', 'canciones')} · "
                                                    f"fundido de {lista['fundido']:g} s")
        sonido = esp.sonido(cue["sonido"])
        if sonido is None:
            return "(sonido quitado)", "gris", ""
        banco, _ = esp.ubicacion(sonido["id"])
        lugar = f"{esp.bancos[banco]['nombre']}"
        if cue["tipo"] == "detener":
            return f"Detener «{sonido['nombre']}»", sonido["color"], lugar
        duracion = self.app.duraciones.get(sonido["id"])
        return sonido["nombre"], sonido["color"], lugar + (f" · {tiempo(duracion)}" if duracion else "")

    def _fila(self, indice, cue):
        nombre, color, detalle = self._descripcion(cue)
        intenso, claro = color_pad(color)
        numero = ft.Container(width=34, height=34, border_radius=17, alignment=ft.Alignment.CENTER,
                              bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                              content=ft.Text(str(indice + 1), weight=ft.FontWeight.W_900, size=13))
        estado = ft.Text("", size=11, weight=ft.FontWeight.W_800)
        barra = ft.ProgressBar(value=0, width=120, bar_height=4, border_radius=4, color=claro, visible=False,
                               bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        textos = [ft.Text(nombre, weight=ft.FontWeight.W_700, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
        linea = " · ".join(x for x in (detalle, cue["nota"]) if x)
        if linea:
            textos.append(ft.Text(linea, size=12, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                                  overflow=ft.TextOverflow.ELLIPSIS))
        continuar = texto_continuar(cue)
        tipo = cue["tipo"]
        icono_tipo = {"sonido": ft.Icons.PLAY_ARROW, "detener": ft.Icons.STOP, "lista": ft.Icons.QUEUE_MUSIC,
                      "detener_lista": ft.Icons.MUSIC_OFF, "detener_todo": ft.Icons.STOP_CIRCLE}[tipo]
        caja = ft.Container(
            # Sin `key`: Flet congela los controles nuevos que comparten clave con los viejos, y la
            # fila se vuelve a construir en cada repintado mientras su barra de progreso cambia en vivo.
            border_radius=14, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), padding=ft.Padding.only(left=10, right=40, top=8,
                                                                                         bottom=8),
            on_click=accion(self._poner_en_espera, indice), ink=True,
            content=ft.Row([
                numero,
                ft.Container(width=4, height=36, border_radius=2, bgcolor=intenso),
                ft.Icon(icono_tipo, size=18, color=claro),
                ft.Column(textos, spacing=1, expand=True),
                ft.Column([estado, barra], spacing=3, horizontal_alignment=ft.CrossAxisAlignment.END),
                insignia(continuar, icono=ICONOS_CONTINUAR[cue["continuar"]],
                         fondo=ft.Colors.SURFACE_CONTAINER_HIGHEST if cue["continuar"] == "manual" else
                         ft.Colors.with_opacity(0.18, "#22D3EE"),
                         color=ft.Colors.ON_SURFACE if cue["continuar"] == "manual" else "#22D3EE"),
                ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Editar cue", icon_size=18,
                              on_click=accion(self._editar, cue["id"])),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Quitar cue", icon_size=18,
                              on_click=accion(self._quitar, cue["id"])),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        self.filas[cue["id"]] = {"caja": caja, "numero": numero, "estado": estado, "barra": barra, "firma": None,
                                 "indice": indice}
        self._pintar_fila(cue, self.filas[cue["id"]])
        return caja

    def _pintar_fila(self, cue, fila):
        sec = self.app.secuencia
        estado = sec.estado_cue(cue)
        voz = sec.disparos.get(cue["id"])
        progreso = round(voz.progreso * 100) if estado == "sonando" and voz is not None else None
        firma = (estado, progreso)
        if firma == fila["firma"]:
            return False
        fila["firma"] = firma
        caja, numero, texto, barra = fila["caja"], fila["numero"], fila["estado"], fila["barra"]
        if estado == "espera":
            caja.border = ft.Border.all(2, "#22C55E")
            caja.bgcolor = ft.Colors.with_opacity(0.10, "#22C55E")
            numero.gradient = degradado(DEGRADADO_GO)
            texto.value, texto.color = "EN ESPERA", "#22C55E"
        elif estado == "sonando":
            caja.border = ft.Border.all(1, "#22D3EE")
            caja.bgcolor = ft.Colors.with_opacity(0.08, "#22D3EE")
            numero.gradient = degradado(DEGRADADO_MARCA)
            texto.value, texto.color = "SONANDO", "#22D3EE"
        elif estado == "hecha":
            caja.border = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)
            caja.bgcolor = ft.Colors.SURFACE_CONTAINER_LOWEST
            numero.gradient = None
            texto.value, texto.color = "HECHA", ft.Colors.ON_SURFACE_VARIANT
        else:
            caja.border = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)
            caja.bgcolor = ft.Colors.SURFACE_CONTAINER_LOW
            numero.gradient = None
            texto.value = ""
        caja.opacity = 0.6 if estado == "hecha" else 1.0
        barra.visible = progreso is not None
        if progreso is not None:
            barra.value = progreso / 100
        return True

    def _pintar_go(self):
        sec = self.app.secuencia
        esp = self.app.espectaculo
        cue = sec.cue_actual()
        if not esp or not esp.secuencia:
            self.en_espera.value = "Sin cues"
            self.nota.value = "Agrega cues para usar GO"
            self.despues.value = ""
        elif cue is None:
            self.en_espera.value = "Fin de la secuencia"
            self.nota.value = "«Volver al inicio» para empezar otra vez"
            self.despues.value = ""
        else:
            nombre, _, detalle = self._descripcion(cue)
            self.en_espera.value = f"{sec.actual + 1}. {nombre}"
            self.nota.value = cue["nota"] or detalle
            siguiente = esp.secuencia[sec.actual + 1] if sec.actual + 1 < len(esp.secuencia) else None
            if siguiente is not None:
                nombre_sig, _, _ = self._descripcion(siguiente)
                self.despues.value = (f"Después: {sec.actual + 2}. {recortar(nombre_sig, 50)} · "
                                      f"{texto_continuar(siguiente).lower()}")
            else:
                self.despues.value = "Es la última cue"
        falta = sec.falta()
        falta_hora = sec.falta_hora()
        if falta_hora is not None and cue is not None:
            self.cuenta.value = (f"Sale sola a las {cue['hora']} ({texto_falta(falta_hora)})" if falta_hora > 0
                                 else f"Saliendo a las {cue['hora']}")
        elif sec.espera and falta is not None:
            self.cuenta.value = f"Sigue sola en {falta:0.1f} s"
        elif sec.espera:
            self.cuenta.value = "Sigue sola al terminar la anterior"
        else:
            self.cuenta.value = ""
        self.cuenta.visible = bool(self.cuenta.value)

    def refrescar_vivo(self):
        esp = self.app.espectaculo
        if esp is None:
            return
        cambiados = []
        for cue in esp.secuencia:
            fila = self.filas.get(cue["id"])
            if fila is not None and self._pintar_fila(cue, fila):
                cambiados.append(fila["caja"])
        anterior = (self.en_espera.value, self.cuenta.value)
        self._pintar_go()
        if anterior != (self.en_espera.value, self.cuenta.value):
            cambiados += [self.en_espera, self.nota, self.cuenta, self.despues]
        actualizar(*cambiados)

    # ── Acciones ──

    def _poner_en_espera(self, indice):
        self.app.secuencia.seleccionar(indice)
        self.app._avisar("secuencia")

    def _mover_espera(self, paso):
        self.app.secuencia.seleccionar(self.app.secuencia.actual + paso)
        self.app._avisar("secuencia")

    async def _reordenar(self, e):
        if e.old_index is None or e.new_index is None or e.old_index == e.new_index:
            return
        if not self.app.puede_editar():
            self.al_mostrar()  # la fila vuelve a su lugar
            return
        esp = self.app.espectaculo
        en_espera = self.app.secuencia.cue_actual()
        esp.mover_cue(e.old_index, e.new_index)
        if en_espera is not None:
            self.app.secuencia.actual = next(i for i, c in enumerate(esp.secuencia) if c["id"] == en_espera["id"])
        self.app.secuencia.espera = None
        self.app.cambio(que="Mover cue")

    @editable
    def _agregar(self, tipo, sonido, lista=None):
        self.app.espectaculo.agregar_cue(tipo=tipo, sonido=sonido["id"] if sonido else None,
                                         lista=lista["id"] if lista else None)
        self.app.cambio(que="Agregar cue")

    @editable
    def _quitar(self, cid):
        self.app.espectaculo.quitar_cue(cid)
        sec = self.app.secuencia
        sec.actual = min(sec.actual, len(self.app.espectaculo.secuencia))
        sec.espera = None
        self.app.cambio(que="Quitar cue")

    @editable
    def _elegir_sonido(self, tipo):
        elegir_sonido(self.app, "Elige el sonido" if tipo == "sonido" else "¿Qué sonido se detiene?",
                      lambda sonido: self._agregar(tipo, sonido))

    @editable
    def _elegir_lista(self):
        listas = self.app.espectaculo.listas
        if not listas:
            self.app.aviso("Todavía no hay listas de música: créalas en «Música»", "Ir",
                           lambda: self.app.ir_a("musica"))
            return
        if len(listas) == 1:
            self._agregar("lista", None, listas[0])
            return

        async def elegir(e):
            self.app.cerrar_dialogo()
            self._agregar("lista", None, self.app.espectaculo.lista(e.control.data))

        self.app.mostrar_dialogo(ft.AlertDialog(
            title=ft.Text("¿Qué lista suena?"),
            content=ft.Column([ft.ListTile(leading=ft.Icon(ft.Icons.QUEUE_MUSIC), title=ft.Text(lista["nombre"]),
                                           subtitle=ft.Text(plural(len(lista["pistas"]), "canción", "canciones")),
                                           data=lista["id"], on_click=elegir) for lista in listas],
                              tight=True, width=420, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(content="Cancelar", on_click=accion(self.app.cerrar_dialogo))],
        ))

    @editable
    def _editar(self, cid):
        esp = self.app.espectaculo
        cue = next((c for c in esp.secuencia if c["id"] == cid), None)
        if cue is None:
            return
        opciones = []
        for i, banco in enumerate(esp.bancos):
            for s in sorted(banco["sonidos"], key=lambda s: s["pos"]):
                opciones.append(ft.DropdownOption(key=s["id"], text=f"{banco['nombre']} · {s['nombre']}"))
        tipo = ft.Dropdown(label="Acción", value=cue["tipo"], width=440, border_radius=10,
                           options=[ft.DropdownOption(key=k, text=v) for k, v in TIPOS_CUE.items()])
        sonido = ft.Dropdown(label="Sonido", value=cue["sonido"], width=440, border_radius=10, options=opciones,
                             enable_filter=True, editable=True, menu_height=320)
        lista = ft.Dropdown(label="Lista de música", value=cue["lista"], width=440, border_radius=10,
                            options=[ft.DropdownOption(key=x["id"], text=x["nombre"]) for x in esp.listas])
        nota = self.app.campo(label="Nota (qué pasa en el evento)", value=cue["nota"], width=440, border_radius=10)
        continuar = ft.Dropdown(label="Cuándo arranca", value=cue["continuar"], width=440, border_radius=10,
                                options=[ft.DropdownOption(key=k, text=v) for k, v in CONTINUAR.items()])
        texto_espera = ft.Text("", size=12, weight=ft.FontWeight.W_700)
        espera = ft.Slider(min=0, max=30, divisions=60, value=min(30, cue["espera"]), width=440)
        hora = self.app.campo(label="Hora (24 h)", value=cue["hora"], hint_text="20:30", width=440,
                              border_radius=10, prefix_icon=ft.Icons.SCHEDULE,
                              helper="Arranca sola a esa hora si es la cue en espera")
        texto_fade = ft.Text("", size=12, weight=ft.FontWeight.W_700)
        fade = ft.Slider(min=0, max=10, divisions=100, value=cue["fade"] if cue["fade"] is not None else
                         float(self.app.ajustes["fade_detener_todo"]), width=440)

        def describir(_=None):
            texto_espera.value = f"Espera antes de arrancar: {espera.value:g} s"
            hora.visible = continuar.value == "hora"
            texto_espera.visible = espera.visible = continuar.value != "hora"
            texto_fade.value = f"Fundido al detener: {fade.value:.1f} s"
            sonido.visible = tipo.value in ("sonido", "detener")
            lista.visible = tipo.value == "lista"
            texto_fade.visible = fade.visible = tipo.value not in ("sonido", "lista")
            actualizar(texto_espera, texto_fade, sonido, lista, fade, hora, espera)

        async def cambio(_=None):
            describir()

        tipo.on_select = cambio
        continuar.on_select = cambio
        espera.on_change = cambio
        fade.on_change = cambio
        describir()

        async def guardar(_=None):
            if tipo.value in ("sonido", "detener") and not sonido.value:
                sonido.error_text = "Elige un sonido"
                actualizar(sonido)
                return
            if tipo.value == "lista" and not lista.value:
                lista.error_text = "Elige una lista"
                actualizar(lista)
                return
            if continuar.value == "hora" and not hora_valida(hora.value):
                hora.error = "Escribe la hora como 20:30"
                actualizar(hora)
                return
            self.app.enfocar(nota, False)
            self.app.enfocar(hora, False)
            self.app.cerrar_dialogo()
            esp.actualizar_cue(cid, tipo=tipo.value,
                               sonido=sonido.value if tipo.value in ("sonido", "detener") else None,
                               lista=lista.value if tipo.value == "lista" else None,
                               nota=nota.value or "", continuar=continuar.value, espera=float(espera.value),
                               hora=hora_valida(hora.value) if continuar.value == "hora" else "",
                               fade=float(fade.value) if tipo.value not in ("sonido", "lista") else None)
            self.app.secuencia.espera = None
            self.app.cambio(que="Editar cue")

        async def cancelar(_=None):
            self.app.enfocar(nota, False)
            self.app.enfocar(hora, False)
            self.app.cerrar_dialogo()

        indice = esp.secuencia.index(cue) + 1
        self.app.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text(f"Cue {indice}"),
            content=ft.Column([tipo, sonido, lista, nota, continuar, hora, texto_espera, espera, texto_fade, fade,
                               ft.Text("«Junto con la anterior» arranca cuando arranca la cue de arriba; «Al terminar» "
                                       "espera a que deje de sonar (la espera se suma en ambos casos). «A una hora» "
                                       "arranca sola a esa hora del reloj si es la cue en espera.", size=12,
                                       color=ft.Colors.ON_SURFACE_VARIANT, width=440)],
                              tight=True, spacing=8),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar),
                     ft.FilledButton(content="Guardar", on_click=guardar)],
        ))


def elegir_sonido(app, titulo, al_elegir):
    """Diálogo con buscador para elegir un sonido del espectáculo."""
    esp = app.espectaculo
    sonidos = [(i, s) for i, s in esp.sonidos()]
    lista = ft.ListView(height=360, width=460, spacing=2)
    busqueda = app.campo(hint_text="Buscar…", prefix_icon=ft.Icons.SEARCH, autofocus=True, border_radius=24,
                         dense=True, filled=True, width=460)

    def elegido(sonido):
        app.enfocar(busqueda, False)
        app.cerrar_dialogo()
        al_elegir(sonido)

    def pintar(_=None):
        texto = (busqueda.value or "").strip().lower()
        filas = []
        for i, sonido in sonidos:
            if texto and texto not in f"{sonido['nombre']} {esp.bancos[i]['nombre']}".lower():
                continue
            intenso, _ = color_pad(sonido["color"])
            filas.append(ft.ListTile(
                leading=ft.Container(width=14, height=14, border_radius=7, bgcolor=intenso),
                title=ft.Text(sonido["nombre"]), dense=True,
                subtitle=ft.Text(esp.bancos[i]["nombre"] + (f" · tecla {sonido['atajo']}" if sonido["atajo"] else "")),
                on_click=accion(elegido, sonido)))
        lista.controls = filas or [ft.Text("Sin resultados", color=ft.Colors.ON_SURFACE_VARIANT)]
        actualizar(lista)

    async def cambio(_=None):
        pintar()

    async def cancelar(_=None):
        app.enfocar(busqueda, False)
        app.cerrar_dialogo()

    busqueda.on_change = cambio
    pintar()
    app.mostrar_dialogo(ft.AlertDialog(
        modal=True, title=ft.Text(titulo), content=ft.Column([busqueda, lista], tight=True, spacing=10),
        actions=[ft.TextButton(content="Cancelar", on_click=cancelar)],
    ))

