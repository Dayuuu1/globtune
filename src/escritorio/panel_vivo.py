"""Panel «En vivo» (derecha) y barra de estado (abajo).

El panel siempre está a la vista: lo que suena con su tiempo, la próxima cue con su GO,
el volumen general con vúmetros y el botón de pánico DETENER TODO.
"""

import time
from datetime import datetime

import flet as ft

from globtune.utils import fader_a_db, lineal_a_db, recortar, texto_db, texto_falta, tiempo

from .estilo import (ANCHO_PANEL, DEGRADADO_GO, DEGRADADO_PANICO, accion, actualizar, color_pad, degradado,
                     etiqueta, tecla)

ANCHO_VU = ANCHO_PANEL - 74
COLORES_VU = ["#22C55E", "#22C55E", "#A3E635", "#FACC15", "#F97316", "#EF4444"]


class Vumetro:
    """Barra de nivel con retención de pico. Los colores quedan fijos a lo ancho (verde → rojo)."""

    def __init__(self, nombre):
        self.nivel = 0.0
        self.pico = 0.0
        self.pico_hasta = 0.0
        self.relleno = ft.Container(width=ANCHO_VU, height=8, left=0, top=0, border_radius=4,
                                    gradient=ft.LinearGradient(colors=COLORES_VU))
        self.ventana = ft.Stack([self.relleno], width=0, height=8, clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.marca = ft.Container(width=2, height=8, left=0, top=0, bgcolor=ft.Colors.WHITE, visible=False)
        self.control = ft.Row([
            ft.Text(nombre, size=10, weight=ft.FontWeight.W_800, color=ft.Colors.ON_SURFACE_VARIANT, width=10),
            ft.Stack([
                ft.Container(width=ANCHO_VU, height=8, border_radius=4, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST),
                self.ventana, self.marca,
            ], width=ANCHO_VU, height=8),
        ], spacing=6)

    @staticmethod
    def _fraccion(valor):
        db = lineal_a_db(valor)
        return max(0.0, min(1.0, (db + 60) / 60))

    def poner(self, valor):
        """Devuelve los controles que cambiaron."""
        objetivo = self._fraccion(valor)
        self.nivel = objetivo if objetivo > self.nivel else max(objetivo, self.nivel - 0.035)
        ahora = time.monotonic()
        if objetivo >= self.pico or ahora > self.pico_hasta:
            self.pico = objetivo
            self.pico_hasta = ahora + 1.4
        cambiados = []
        ancho = round(self.nivel * ANCHO_VU)
        if ancho != self.ventana.width:
            self.ventana.width = ancho
            cambiados.append(self.ventana)
        izquierda = round(self.pico * (ANCHO_VU - 2))
        visible = self.pico > 0.02
        if izquierda != self.marca.left or visible != self.marca.visible:
            self.marca.left = izquierda
            self.marca.visible = visible
            self.marca.bgcolor = "#EF4444" if self.pico > 0.985 else ft.Colors.WHITE
            cambiados.append(self.marca)
        return cambiados


class FilaVoz:
    """Un sonido en la lista «Sonando ahora»."""

    def __init__(self, panel, voz):
        self.voz = voz
        self._firma = None
        intenso, claro = color_pad(voz.color)
        self.nombre = ft.Text(voz.nombre, size=13, weight=ft.FontWeight.W_700, max_lines=1,
                              overflow=ft.TextOverflow.ELLIPSIS)
        self.detalle = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT, font_family="Consolas")
        self.barra = ft.ProgressBar(value=0, bar_height=4, border_radius=4, color=claro,
                                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        self.boton_pausa = ft.IconButton(ft.Icons.PAUSE, icon_size=18, tooltip="Pausar",
                                         on_click=accion(self._pausar), visible=not voz.preescucha)
        insignias = []
        if voz.preescucha:
            insignias.append(ft.Text("PRE-ESCUCHA", size=9, weight=ft.FontWeight.W_900, color="#22D3EE"))
        self.control = ft.Container(
            padding=ft.Padding.only(left=10, right=2, top=6, bottom=6), border_radius=12,
            bgcolor=ft.Colors.SURFACE_CONTAINER, border=ft.Border.only(left=ft.BorderSide(4, intenso)),
            content=ft.Row([
                ft.Column([ft.Row([self.nombre, *insignias], spacing=6), self.barra, self.detalle], spacing=3,
                          expand=True),
                self.boton_pausa,
                ft.IconButton(ft.Icons.STOP, icon_size=18, tooltip="Detener (con su fundido)",
                              on_click=accion(self._detener)),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        self.refrescar()

    def _pausar(self):
        if self.voz.estado in ("pausada", "pausando"):
            self.voz.reanudar()
        else:
            self.voz.pausar()

    def _detener(self):
        self.voz.detener()

    def refrescar(self):
        v = self.voz
        if v.bucle:
            texto = f"∞  {tiempo(v.posicion)}"
        else:
            texto = f"{tiempo(v.posicion)} / {tiempo(v.duracion)}   -{tiempo(v.restante, decimas=v.restante < 10)}"
        estados = {"pausada": "  ·  PAUSA", "pausando": "  ·  PAUSA", "deteniendo": "  ·  saliendo"}
        texto += estados.get(v.estado, "")
        if v.atenuada:
            texto += "  ·  atenuada"
        firma = (texto, round(v.progreso * 200), v.estado)
        if firma == self._firma:
            return False
        self._firma = firma
        self.detalle.value = texto
        self.barra.value = (v.posicion / v.duracion if v.duracion else 0) if v.bucle else v.progreso
        pausada = v.estado in ("pausada", "pausando")
        self.boton_pausa.icon = ft.Icons.PLAY_ARROW if pausada else ft.Icons.PAUSE
        self.boton_pausa.tooltip = "Reanudar" if pausada else "Pausar"
        self.control.opacity = 0.55 if v.estado == "deteniendo" else 1.0
        return True


class PanelVivo:
    def __init__(self, app):
        self.app = app
        self.filas = {}
        self.reloj = ft.Text("", size=20, weight=ft.FontWeight.W_800, font_family="Consolas")
        self.punto = ft.Container(width=10, height=10, border_radius=5, bgcolor=ft.Colors.OUTLINE)
        self.cantidad = ft.Text("Silencio", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.lista = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)
        self.vacio = ft.Container(
            expand=True, alignment=ft.Alignment.CENTER,
            content=ft.Column([
                ft.Icon(ft.Icons.GRAPHIC_EQ, size=40, color=ft.Colors.OUTLINE),
                ft.Text("Nada sonando", color=ft.Colors.ON_SURFACE_VARIANT, weight=ft.FontWeight.W_600),
                ft.Text("Dispara un pad con un clic o con su tecla", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4, tight=True),
        )
        # Próxima cue
        self.cue_nombre = ft.Text("—", size=15, weight=ft.FontWeight.W_800, max_lines=2,
                                  overflow=ft.TextOverflow.ELLIPSIS)
        self.cue_detalle = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=2)
        self.go = ft.Container(
            width=74, height=74, border_radius=37, gradient=degradado(DEGRADADO_GO), alignment=ft.Alignment.CENTER,
            ink=True, on_click=accion(app.go), tooltip="GO (barra espaciadora)",
            shadow=ft.BoxShadow(blur_radius=18, spread_radius=-6, color=ft.Colors.with_opacity(0.6, "#22C55E")),
            content=ft.Text("GO", size=22, weight=ft.FontWeight.W_900, color=ft.Colors.WHITE),
        )
        tarjeta_cue = ft.Container(
            padding=12, border_radius=16, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), on_click=accion(app.ir_a, "secuencia"), ink=True,
            content=ft.Row([
                ft.Column([etiqueta("Siguiente cue"), self.cue_nombre, self.cue_detalle], spacing=2, expand=True),
                self.go,
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        # Música de fondo (solo se ve mientras suena una lista)
        self.musica_titulo = ft.Text("", size=13, weight=ft.FontWeight.W_800, max_lines=1,
                                     overflow=ft.TextOverflow.ELLIPSIS)
        self.musica_detalle = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                                      overflow=ft.TextOverflow.ELLIPSIS)
        self.musica_barra = ft.ProgressBar(value=0, bar_height=3, border_radius=3, color="#A78BFA",
                                           bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        self.musica_pausa = ft.IconButton(ft.Icons.PAUSE, icon_size=18, tooltip="Pausar la música",
                                          on_click=accion(app.musica_pausar))
        self._firma_musica = None

        def boton(icono, ayuda, funcion):
            return ft.IconButton(icono, icon_size=18, tooltip=ayuda, on_click=accion(funcion),
                                 style=ft.ButtonStyle(padding=4), width=32, height=32)

        self.tarjeta_musica = ft.Container(
            visible=False, padding=ft.Padding.only(left=12, right=6, top=8, bottom=10), border_radius=16,
            bgcolor=ft.Colors.with_opacity(0.10, "#8B5CF6"), border=ft.Border.all(1, ft.Colors.with_opacity(0.5,
                                                                                                      "#8B5CF6")),
            on_click=accion(app.ir_a, "musica"), ink=True,
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.QUEUE_MUSIC, color="#A78BFA", size=20),
                        ft.Column([self.musica_titulo, self.musica_detalle], spacing=0, expand=True),
                        boton(ft.Icons.SKIP_PREVIOUS, "Anterior", app.musica_anterior),
                        self.musica_pausa,
                        boton(ft.Icons.SKIP_NEXT, "Siguiente canción (con fundido)", app.musica_siguiente),
                        boton(ft.Icons.STOP, "Detener la música (con fundido)", app.musica_detener)],
                       spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Container(self.musica_barra, padding=ft.Padding.only(right=6)),
            ], spacing=6),
        )
        # Volumen general
        fader = float(app.ajustes["fader_master"])
        self.texto_master = ft.Text(texto_db(fader_a_db(fader)), size=12, weight=ft.FontWeight.W_700,
                                    font_family="Consolas")
        self.limitador = ft.Container(
            content=ft.Text("LIM", size=9, weight=ft.FontWeight.W_900, color=ft.Colors.WHITE),
            padding=ft.Padding.symmetric(horizontal=5, vertical=1), border_radius=4,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST, tooltip="Se enciende cuando el limitador evita que sature")
        self.master = ft.Slider(min=0, max=1, value=fader, on_change=self._master, on_change_end=self._master_fin,
                                padding=ft.Padding.symmetric(horizontal=4))
        self.vu_izq = Vumetro("L")
        self.vu_der = Vumetro("R")
        # Faders de banco (se despliegan con el botón de la tarjeta)
        self.faders = ft.Column(spacing=0, visible=bool(app.ajustes["panel_bancos"]))
        self._firma_faders = None
        self.boton_faders = ft.IconButton(
            ft.Icons.TUNE, icon_size=16, width=28, height=28, padding=0, on_click=accion(self._alternar_faders),
            tooltip="Volumen de cada banco", selected=bool(app.ajustes["panel_bancos"]),
            selected_icon=ft.Icons.TUNE, style=ft.ButtonStyle(color={ft.ControlState.SELECTED: "#A78BFA"}))
        volumen = ft.Container(
            padding=ft.Padding.only(left=12, right=12, top=10, bottom=12), border_radius=16,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Column([
                ft.Row([etiqueta("Volumen general"), self.boton_faders, ft.Container(expand=True), self.limitador,
                        self.texto_master], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row([ft.Icon(ft.Icons.VOLUME_UP, size=18, color=ft.Colors.ON_SURFACE_VARIANT),
                        ft.Container(self.master, expand=True)], spacing=0),
                self.vu_izq.control, self.vu_der.control,
                self.faders,
            ], spacing=6),
        )
        self.boton_pausa = ft.OutlinedButton(content="Pausar todo", icon=ft.Icons.PAUSE, expand=True,
                                             on_click=accion(app.pausar_todo), tooltip="Ctrl+P")
        panico = ft.Container(
            height=58, border_radius=16, gradient=degradado(DEGRADADO_PANICO), ink=True,
            on_click=accion(app.detener_todo), tooltip="Detener todo con fundido (Esc). Shift+Esc corta al instante.",
            shadow=ft.BoxShadow(blur_radius=20, spread_radius=-6, color=ft.Colors.with_opacity(0.55, "#DC2626"),
                                offset=ft.Offset(0, 4)),
            content=ft.Row([ft.Icon(ft.Icons.STOP_CIRCLE, color=ft.Colors.WHITE, size=26),
                            ft.Text("DETENER TODO", size=17, weight=ft.FontWeight.W_900, color=ft.Colors.WHITE),
                            tecla("Esc", oscuro=True)],
                           alignment=ft.MainAxisAlignment.CENTER, spacing=10),
        )
        self.control = ft.Container(
            width=ANCHO_PANEL, bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            padding=ft.Padding.only(left=14, right=14, top=16, bottom=14),
            content=ft.Column([
                ft.Row([self.punto, ft.Text("EN VIVO", size=13, weight=ft.FontWeight.W_900),
                        ft.Container(expand=True), self.reloj], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row([etiqueta("Sonando ahora"), ft.Container(expand=True), self.cantidad]),
                ft.Stack([self.vacio, self.lista], expand=True),
                self.tarjeta_musica,
                tarjeta_cue,
                volumen,
                ft.Row([self.boton_pausa]),
                panico,
            ], spacing=10, expand=True),
        )
        app.suscribir("secuencia", self._pintar_cue)
        app.suscribir("espectaculo", self._pintar_cue)
        app.suscribir("cambios", self._pintar_cue)
        app.suscribir("espectaculo", self.pintar_faders)
        app.suscribir("cambios", self.pintar_faders)
        self.refrescar_lento()

    # ── Volumen ──

    async def _master(self, e):
        valor = float(e.control.value)
        self.app.volumen_general(valor)
        self.texto_master.value = texto_db(fader_a_db(valor))
        actualizar(self.texto_master)

    async def _master_fin(self, e):
        self.app.ajustes.actualizar(fader_master=float(e.control.value))

    # ── Faders de banco ──

    def _alternar_faders(self):
        visible = not self.faders.visible
        self.app.ajustes.actualizar(panel_bancos=visible)
        self.faders.visible = visible
        self.boton_faders.selected = visible
        self._firma_faders = None
        self.pintar_faders()
        actualizar(self.faders, self.boton_faders)

    def pintar_faders(self, *_):
        esp = self.app.espectaculo
        if esp is None or not self.faders.visible:
            return
        firma = tuple((b["id"], b["nombre"], b["ganancia_db"]) for b in esp.bancos)
        if firma == self._firma_faders:
            return
        self._firma_faders = firma
        filas = [ft.Divider(height=8, color=ft.Colors.OUTLINE_VARIANT)]
        for i, banco in enumerate(esp.bancos):
            texto = ft.Text(texto_db(banco["ganancia_db"]), size=11, width=52, font_family="Consolas",
                            text_align=ft.TextAlign.RIGHT, weight=ft.FontWeight.W_700)

            async def mover(e, bid=banco["id"], texto=texto):
                db = round(float(e.control.value), 1)
                self.app.reproductor.volumen_banco(bid, db)
                texto.value = texto_db(db)
                actualizar(texto)

            async def soltar(e, indice=i):
                self.app.volumen_banco(indice, float(e.control.value))

            filas.append(ft.Row([
                ft.Text(recortar(banco["nombre"], 12), size=12, width=78, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS, tooltip=banco["nombre"]),
                ft.Container(ft.Slider(min=-40, max=6, divisions=92, value=max(-40.0, min(6.0, banco["ganancia_db"])),
                                       on_change=mover, on_change_end=soltar, padding=ft.Padding.symmetric(horizontal=2)),
                             expand=True, height=28),
                texto,
            ], spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        self.faders.controls = filas
        actualizar(self.faders)

    def mostrar_volumen(self, valor):
        """El volumen general cambió desde afuera (fader MIDI)."""
        self.master.value = valor
        self.texto_master.value = texto_db(fader_a_db(valor))
        actualizar(self.master, self.texto_master)

    # ── Refresco ──

    def refrescar(self):
        """Lista de voces y vúmetros (~15 veces por segundo)."""
        cambiados = []
        voces = self.app.reproductor.voces()
        if self.app.reproductor.monitor is not None and self.app.reproductor.voz_preescucha is not None:
            previa = self.app.reproductor.voz_preescucha
            if previa.estado != "terminada" and previa not in voces:
                voces = [previa] + voces
        vivas = {v.id: v for v in voces}
        estructura = False
        for id_voz in list(self.filas):
            if id_voz not in vivas:
                del self.filas[id_voz]
                estructura = True
        for voz in voces:
            if voz.id not in self.filas:
                self.filas[voz.id] = FilaVoz(self, voz)
                estructura = True
        if estructura:
            self.lista.controls = [self.filas[v.id].control for v in voces]
            self.vacio.visible = not voces
            sonando = sum(1 for v in voces if v.viva and not v.preescucha)
            self.cantidad.value = f"{sonando} sonando" if sonando else "Silencio"
            self.punto.bgcolor = "#EF4444" if sonando else ft.Colors.OUTLINE
            cambiados += [self.lista, self.vacio, self.cantidad, self.punto]
        else:
            for voz in voces:
                fila = self.filas[voz.id]
                if fila.refrescar():
                    cambiados.append(fila.control)
        izquierda, derecha = self.app.reproductor.principal.leer_niveles()
        cambiados += self.vu_izq.poner(izquierda)
        cambiados += self.vu_der.poner(derecha)
        limitando = time.monotonic() < self.app.reproductor.principal.limitando_hasta
        color = "#F97316" if limitando else ft.Colors.SURFACE_CONTAINER_HIGHEST
        if self.limitador.bgcolor != color:
            self.limitador.bgcolor = color
            cambiados.append(self.limitador)
        if self.app.secuencia.espera:
            self._pintar_cue()
        cambiados += self._pintar_musica()
        actualizar(*cambiados)

    def _pintar_musica(self):
        estado = self.app.musica.estado()
        if estado is None:
            if self.tarjeta_musica.visible:
                self.tarjeta_musica.visible = False
                self._firma_musica = None
                return [self.tarjeta_musica]
            return []
        firma = (estado["pista_id"], round(estado["progreso"], 3), estado["pausada"], estado["atenuada"])
        if firma == self._firma_musica:
            return []
        self._firma_musica = firma
        self.tarjeta_musica.visible = True
        self.musica_titulo.value = estado["pista"]
        restante = max(0.0, estado["duracion"] - estado["posicion"])
        detalle = f"{estado['lista']} · {estado['numero']}/{estado['total']} · -{tiempo(restante)}"
        if estado["pausada"]:
            detalle = "EN PAUSA · " + detalle
        elif estado["atenuada"]:
            detalle += " · atenuada"
        self.musica_detalle.value = detalle
        self.musica_barra.value = estado["progreso"]
        self.musica_pausa.icon = ft.Icons.PLAY_ARROW if estado["pausada"] else ft.Icons.PAUSE
        return [self.tarjeta_musica]

    def refrescar_lento(self):
        self.reloj.value = datetime.now().strftime("%H:%M:%S")
        actualizar(self.reloj)
        if self.app.secuencia.falta_hora() is not None:  # cuenta regresiva de una cue «a una hora»
            self._pintar_cue()

    def _pintar_cue(self):
        sec = self.app.secuencia
        cue = sec.cue_actual()
        esp = self.app.espectaculo
        if esp is None or not esp.secuencia:
            self.cue_nombre.value = "Sin secuencia"
            self.cue_detalle.value = "Arma la lista de cues en «Secuencia»"
        elif cue is None:
            self.cue_nombre.value = "Fin de la secuencia"
            self.cue_detalle.value = "Clic aquí para volver al inicio"
        else:
            numero = sec.actual + 1
            nombre = esp.nombre_cue(cue)
            self.cue_nombre.value = f"{numero}. {recortar(nombre, 40)}"
            falta = sec.falta()
            falta_hora = sec.falta_hora()
            if falta_hora is not None:
                self.cue_detalle.value = (f"Sale sola a las {cue['hora']} ({texto_falta(falta_hora)})"
                                          if falta_hora > 0 else f"Saliendo a las {cue['hora']}")
            elif sec.espera and falta is not None:
                self.cue_detalle.value = f"Sigue sola en {falta:0.1f} s"
            elif sec.espera:
                self.cue_detalle.value = "Sigue sola al terminar la anterior"
            else:
                self.cue_detalle.value = cue["nota"] or "Espacio o GO para disparar"
        actualizar(self.cue_nombre, self.cue_detalle)


class BarraEstado:
    """Barra inferior: salida de audio, latencia, memoria, guardado y modo."""

    def __init__(self, app):
        self.app = app
        self.punto = ft.Container(width=8, height=8, border_radius=4, bgcolor=ft.Colors.OUTLINE)
        self.audio = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                             overflow=ft.TextOverflow.ELLIPSIS, expand=True)
        self.carga = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.guardado = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.modo = ft.Container(padding=ft.Padding.symmetric(horizontal=8, vertical=2), border_radius=6,
                                 content=ft.Text("", size=11, weight=ft.FontWeight.W_900, color=ft.Colors.WHITE),
                                 on_click=accion(self._tocar_modo), tooltip="Ctrl+E")
        self.globales = ft.Icon(ft.Icons.KEYBOARD, size=16, color=ft.Colors.ON_SURFACE_VARIANT,
                                tooltip="Atajos globales activos")
        self.control = ft.Container(
            height=32, bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST, padding=ft.Padding.symmetric(horizontal=16),
            border=ft.Border.only(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
            content=ft.Row([self.punto, self.audio, self.carga, self.guardado, self.globales, self.modo], spacing=14,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        app.suscribir("modo", self.refrescar)

    def _tocar_modo(self):
        if self.app.bloqueado:
            self.app.pedir_desbloqueo()
        else:
            self.app.alternar_edicion()

    def refrescar(self):
        estado = self.app.reproductor.estado_audio()
        if estado["recuperando"]:
            self.punto.bgcolor = "#EF4444"
            self.audio.value = "Se perdió la salida de audio: GlobTune la busca cada pocos segundos"
        elif estado["sin_salida"]:
            self.punto.bgcolor = "#F59E0B"
            self.audio.value = "Sin salida de audio (modo silencioso)" + (f" · {estado['error']}"
                                                                           if estado["error"] else "")
        elif not estado["activo"]:
            self.punto.bgcolor = "#EF4444"
            self.audio.value = "La salida de audio se detuvo: Ajustes › Reiniciar audio"
        else:
            d = estado["dispositivo"]
            self.punto.bgcolor = "#F59E0B" if estado["respaldo"] else "#22C55E"
            texto = (("RESPALDO: " if estado["respaldo"] else "") +
                     f"{d['nombre']} · {d['api_corta']} · {estado['frecuencia'] / 1000:g} kHz · "
                     f"{estado['latencia'] * 1000:.0f} ms")
            if estado["monitor"]:
                texto += f"   ·   Pre-escucha: {estado['monitor']['nombre']}"
            if estado["subcargas"]:
                texto += f"   ·   {estado['subcargas']} cortes"
            self.audio.value = texto
        listos, total = self.app.reproductor.precarga
        self.carga.value = f"Cargando sonidos {listos}/{total}" if total and listos < total else ""
        self.guardado.value = {"guardado": "Guardado", "pendiente": "Guardando…", "error": "Sin guardar"}.get(
            self.app.estado_guardado, "")
        edicion = self.app.modo_edicion
        if self.app.bloqueado:
            self.modo.content.value = "BLOQUEADO"
            self.modo.bgcolor = "#DC2626"
            self.modo.tooltip = "Ctrl+L para desbloquear"
        else:
            self.modo.content.value = "EDICIÓN" if edicion else "EN VIVO"
            self.modo.bgcolor = "#D97706" if edicion else "#16A34A"
            self.modo.tooltip = "Ctrl+E"
        self.globales.visible = self.app.globales.activo
        actualizar(self.control)
