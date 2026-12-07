"""Editor de un pad: nombre, color, archivo, forma de onda con recorte, volumen, balance, fundidos,
modo de disparo, bucle, grupo exclusivo, música/anuncio (ducking), atajo y notas.

Todo se prueba antes de guardar con la pre-escucha (por la salida de auriculares si está configurada).
"""

import asyncio
import copy
import os
import threading

import flet as ft
import flet.canvas as cv

from globtune import analisis, atajos, config, midi
from globtune.analisis import ArchivoNoValido
from globtune.espectaculo import COLORES, DESCRIPCION_MODOS, MODOS
from globtune.utils import db_a_lineal, formatear_bytes, mostrar_en_carpeta, texto_db, tiempo

from .estilo import RADIO_CHICO, accion, actualizar, color_pad, degradado, etiqueta, tarea, tecla

ANCHO_ONDA = 540
ALTO_ONDA = 128


def _slider(minimo, maximo, valor, divisiones, al_cambiar):
    return ft.Slider(min=minimo, max=maximo, value=max(minimo, min(maximo, valor)), divisions=divisiones,
                     on_change=al_cambiar, padding=ft.Padding.symmetric(horizontal=6))


class EditorSonido:
    def __init__(self, app, sonido):
        self.app = app
        self.original = sonido
        self.d = copy.deepcopy(sonido)
        self.datos = None          # datos técnicos del archivo
        self.onda = None           # análisis (forma de onda y pico)
        self.total = 0.0
        self.voz = None
        self._desde = 0.0
        self.abierto = True
        self._construir()
        self._leer_archivo()
        app.mostrar_dialogo(self.dialogo)
        app.page.run_task(self._seguir)

    # ── Construcción ──

    def _construir(self):
        app = self.app
        d = self.d
        intenso, claro = color_pad(d["color"])
        self.muestra = ft.Container(width=46, height=46, border_radius=14, gradient=degradado([intenso, claro]),
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(ft.Icons.GRAPHIC_EQ, color=ft.Colors.WHITE))
        self.campo_nombre = app.campo(value=d["nombre"], label="Nombre del pad", text_size=17, border_radius=12,
                                      expand=True, dense=True)
        self.paleta = ft.Row(spacing=6, wrap=True)
        self._pintar_paleta()

        # Archivo
        self.archivo_nombre = ft.Text("", weight=ft.FontWeight.W_700, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self.archivo_info = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        fila_archivo = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=8), border_radius=RADIO_CHICO,
            bgcolor=ft.Colors.SURFACE_CONTAINER, content=ft.Row([
                ft.Icon(ft.Icons.AUDIO_FILE, color=claro),
                ft.Column([self.archivo_nombre, self.archivo_info], spacing=1, expand=True),
                ft.TextButton(content="Cambiar…", icon=ft.Icons.SWAP_HORIZ, on_click=tarea(self._cambiar_archivo)),
                ft.IconButton(ft.Icons.FOLDER_OPEN, tooltip="Mostrar en el Explorador",
                              on_click=accion(lambda: mostrar_en_carpeta(self.d["archivo"]))),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        # Forma de onda
        self.canvas = cv.Canvas(width=ANCHO_ONDA, height=ALTO_ONDA, shapes=[])
        self.sombra_izq = ft.Container(left=0, top=0, width=0, height=ALTO_ONDA,
                                       bgcolor=ft.Colors.with_opacity(0.62, ft.Colors.BLACK))
        self.sombra_der = ft.Container(left=ANCHO_ONDA, top=0, width=0, height=ALTO_ONDA,
                                       bgcolor=ft.Colors.with_opacity(0.62, ft.Colors.BLACK))
        self.cabezal = ft.Container(left=0, top=0, width=2, height=ALTO_ONDA, bgcolor=ft.Colors.WHITE, visible=False)
        self.mensaje_onda = ft.Container(
            left=0, top=0, width=ANCHO_ONDA, height=ALTO_ONDA, alignment=ft.Alignment.CENTER,
            content=ft.Row([ft.ProgressRing(width=18, height=18, stroke_width=2),
                            ft.Text("Leyendo la forma de onda…", size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                           tight=True, spacing=10))
        self.onda_ctrl = ft.Container(
            width=ANCHO_ONDA, height=ALTO_ONDA, border_radius=RADIO_CHICO, bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.GestureDetector(
                on_tap_down=self._tocar_onda, mouse_cursor=ft.MouseCursor.PRECISE,
                content=ft.Stack([self.canvas, self.sombra_izq, self.sombra_der, self.cabezal, self.mensaje_onda],
                                 width=ANCHO_ONDA, height=ALTO_ONDA)),
            tooltip="Clic para escuchar desde ese punto")
        self.recorte = ft.RangeSlider(min=0, max=1, start_value=0, end_value=1, on_change=self._cambio_recorte,
                                      width=ANCHO_ONDA + 12, disabled=True)
        self.texto_recorte = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, font_family="Consolas")
        self.boton_escuchar = ft.FilledTonalButton(content="Escuchar", icon=ft.Icons.HEADPHONES,
                                                   on_click=accion(self._escuchar))
        separada = app.reproductor.preescucha_separada
        self.salida = ft.Text(
            "Sale por la pre-escucha" if separada else "Sin salida de pre-escucha: se oye por la salida principal",
            size=12, color="#22D3EE" if separada else "#FBBF24")

        # Atajo
        self.zona_tecla = ft.Container()
        self.boton_asignar = ft.OutlinedButton(content="Asignar", icon=ft.Icons.KEYBOARD,
                                               on_click=accion(self._asignar))
        self.aviso_tecla = ft.Text("", size=12, color="#FBBF24")
        self._pintar_tecla()
        # MIDI
        self.zona_midi = ft.Container()
        self.boton_midi = ft.OutlinedButton(content="Aprender", icon=ft.Icons.PIANO, on_click=accion(self._aprender_midi),
                                            tooltip="Toca un pad, una tecla o un botón del controlador MIDI")
        self.aviso_midi = ft.Text("", size=12, color="#FBBF24")
        self._pintar_midi()

        izquierda = ft.Column([
            ft.Row([self.muestra, self.campo_nombre], spacing=12),
            self.paleta,
            fila_archivo,
            ft.Row([etiqueta("Forma de onda y recorte"), ft.Container(expand=True), self.texto_recorte]),
            self.onda_ctrl,
            self.recorte,
            ft.Row([self.boton_escuchar,
                    ft.TextButton(content="Detener", icon=ft.Icons.STOP, on_click=accion(self._detener_escucha)),
                    ft.TextButton(content="Sin recorte", icon=ft.Icons.RESTART_ALT, on_click=accion(self._sin_recorte)),
                    ], spacing=6),
            self.salida,
            ft.Container(height=2),
            ft.Row([
                ft.Column([
                    etiqueta("Atajo de teclado"),
                    ft.Row([self.zona_tecla, ft.Container(expand=True), self.boton_asignar,
                            ft.IconButton(ft.Icons.BACKSPACE_OUTLINED, tooltip="Quitar la tecla",
                                          on_click=accion(self._sin_tecla))],
                           spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    self.aviso_tecla,
                    etiqueta("Controlador MIDI"),
                    ft.Row([self.zona_midi, ft.Container(expand=True), self.boton_midi,
                            ft.IconButton(ft.Icons.BACKSPACE_OUTLINED, tooltip="Quitar el MIDI",
                                          on_click=accion(self._sin_midi))],
                           spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    self.aviso_midi,
                ], spacing=8, width=250),
                ft.Column([etiqueta("Notas"), self._campo_notas()], spacing=8, expand=True),
            ], spacing=18, vertical_alignment=ft.CrossAxisAlignment.START),
        ], spacing=10, width=ANCHO_ONDA + 12, scroll=ft.ScrollMode.AUTO)

        # Volumen y balance
        self.texto_volumen = ft.Text(texto_db(d["ganancia_db"]), size=12, weight=ft.FontWeight.W_700,
                                     font_family="Consolas")
        self.volumen = _slider(-40, 12, d["ganancia_db"], 104, self._cambio_volumen)
        self.texto_pico = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT, expand=True)
        objetivo = app.ajustes["objetivo_lufs"]
        self.boton_normalizar = ft.TextButton(
            content="Igualar", icon=ft.Icons.AUTO_FIX_HIGH, disabled=True, on_click=accion(self._normalizar),
            tooltip=f"Ajusta el volumen a la sonoridad de referencia ({objetivo:g} LUFS) sin que el pico pase "
                    "de -1 dBFS")
        self.texto_pan = ft.Text("", size=12, weight=ft.FontWeight.W_700, font_family="Consolas")
        self.pan = _slider(-1, 1, d["pan"], 40, self._cambio_pan)
        self._texto_pan()
        # Fundidos
        self.texto_fin = ft.Text(f"{d['fade_entrada']:.1f} s", size=12, weight=ft.FontWeight.W_700,
                                 font_family="Consolas")
        self.texto_fout = ft.Text(f"{d['fade_salida']:.1f} s", size=12, weight=ft.FontWeight.W_700,
                                  font_family="Consolas")
        self.fade_in = _slider(0, 10, d["fade_entrada"], 100, self._cambio_fade_in)
        self.fade_out = _slider(0, 10, d["fade_salida"], 100, self._cambio_fade_out)
        # Modo
        self.modo = ft.Dropdown(value=d["modo"], dense=True, border_radius=10, expand=True,
                                options=[ft.DropdownOption(key=k, text=v) for k, v in MODOS.items()],
                                on_select=self._cambio_modo)
        self.texto_modo = ft.Text(DESCRIPCION_MODOS[d["modo"]], size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.grupo = ft.Dropdown(value=str(d["grupo"]), dense=True, border_radius=10, width=150,
                                 options=[ft.DropdownOption(key="0", text="Ninguno")] +
                                 [ft.DropdownOption(key=str(n), text=f"Grupo {n}") for n in range(1, 9)],
                                 on_select=self._cambio_grupo)
        self.bucle = ft.Switch(value=d["bucle"], on_change=self._cambio_bucle)
        pares = max(1, int(app.ajustes["pares_salida"] or 1), d["salida"] + 1)
        nombres = app.ajustes["nombres_salidas"]
        self.salida_pad = ft.Dropdown(
            value=str(d["salida"]), dense=True, border_radius=10, width=190, on_select=self._cambio_salida,
            options=[ft.DropdownOption(key=str(p), text=config.nombre_par(p, nombres)) for p in range(pares)])
        fila_salida = ft.Row([ft.Column([ft.Text("Sale por", weight=ft.FontWeight.W_600),
                                         ft.Text("Par de canales de la interfaz", size=11,
                                                 color=ft.Colors.ON_SURFACE_VARIANT)], spacing=0, expand=True),
                              self.salida_pad], spacing=8, visible=pares > 1)
        self.musica = ft.Switch(value=d["musica"], on_change=self._cambio_musica)
        self.atenua = ft.Switch(value=d["atenua"], on_change=self._cambio_atenua)

        def fila(titulo, valor, control):
            return ft.Column([ft.Row([ft.Text(titulo, weight=ft.FontWeight.W_600, expand=True), valor]), control],
                             spacing=0)

        def interruptor(titulo, descripcion, control):
            return ft.Row([ft.Column([ft.Text(titulo, weight=ft.FontWeight.W_600),
                                      ft.Text(descripcion, size=11, color=ft.Colors.ON_SURFACE_VARIANT)],
                                     spacing=0, expand=True), control], spacing=8)

        derecha = ft.Column([
            etiqueta("Nivel"),
            fila("Volumen", self.texto_volumen, self.volumen),
            ft.Row([self.texto_pico, self.boton_normalizar], spacing=4),
            fila("Balance", self.texto_pan, self.pan),
            fila_salida,
            ft.Divider(height=10),
            etiqueta("Fundidos"),
            fila("Entrada", self.texto_fin, self.fade_in),
            fila("Salida", self.texto_fout, self.fade_out),
            ft.Divider(height=10),
            etiqueta("Al disparar"),
            ft.Row([self.modo]),
            self.texto_modo,
            interruptor("Repetir en bucle", "Vuelve a empezar al terminar el recorte", self.bucle),
            ft.Row([ft.Column([ft.Text("Grupo exclusivo", weight=ft.FontWeight.W_600),
                               ft.Text("Al sonar, detiene a los otros del grupo", size=11,
                                       color=ft.Colors.ON_SURFACE_VARIANT)], spacing=0, expand=True),
                    self.grupo], spacing=8),
            interruptor("Música de fondo", "Baja sola mientras suena un anuncio", self.musica),
            interruptor("Anuncio", "Baja la música de fondo mientras suena", self.atenua),
        ], spacing=8, expand=True, scroll=ft.ScrollMode.AUTO)

        alto = max(460, min(660, int((getattr(app.page, "height", None) or 900) - 210)))
        contenido = ft.Container(width=ANCHO_ONDA + 12 + 24 + 330, height=alto, content=ft.Row([
            izquierda,
            ft.VerticalDivider(width=24, color=ft.Colors.OUTLINE_VARIANT),
            ft.Container(derecha, width=330),
        ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.START))
        self.dialogo = ft.AlertDialog(
            modal=True, content=contenido, on_dismiss=self._al_cerrar,
            title=ft.Row([ft.Icon(ft.Icons.TUNE), ft.Text("Editar pad", weight=ft.FontWeight.W_800)], spacing=10),
            content_padding=ft.Padding.only(left=24, right=24, top=12, bottom=4),
            actions=[
                ft.TextButton(content="Quitar pad", icon=ft.Icons.DELETE_OUTLINE, on_click=accion(self._quitar),
                              style=ft.ButtonStyle(color="#F87171")),
                ft.TextButton(content="Cancelar", on_click=accion(self._cerrar)),
                ft.FilledButton(content="Guardar", icon=ft.Icons.CHECK, on_click=accion(self._guardar)),
            ],
        )

    def _campo_notas(self):
        self.campo_notas = self.app.campo(value=self.d["notas"], multiline=True, min_lines=2, max_lines=4,
                                          border_radius=12, dense=True, hint_text="Pie para entrar, volumen de la "
                                          "consola, quién da la señal…")
        return self.campo_notas

    def _pintar_paleta(self):
        circulos = []
        for nombre in COLORES:
            intenso, claro = color_pad(nombre)
            elegido = nombre == self.d["color"]
            circulos.append(ft.Container(
                width=26, height=26, border_radius=13, gradient=degradado([intenso, claro]), tooltip=nombre.title(),
                border=ft.Border.all(3, ft.Colors.WHITE) if elegido else None, on_click=accion(self._color, nombre),
                content=ft.Icon(ft.Icons.CHECK, size=14, color=ft.Colors.WHITE) if elegido else None,
                alignment=ft.Alignment.CENTER))
        self.paleta.controls = circulos

    def _pintar_tecla(self):
        atajo = self.d["atajo"]
        self.zona_tecla.content = tecla(atajos.visible(atajo), tam=14) if atajo else ft.Text(
            "Sin tecla", color=ft.Colors.ON_SURFACE_VARIANT)
        actualizar(self.zona_tecla)

    def _pintar_midi(self):
        clave = self.d["midi"]
        self.zona_midi.content = ft.Container(tecla(midi.corto(clave), tam=14), tooltip=midi.visible(clave))             if clave else ft.Text("Sin MIDI", color=ft.Colors.ON_SURFACE_VARIANT)
        actualizar(self.zona_midi)

    # ── Archivo y forma de onda ──

    def _leer_archivo(self):
        ruta = self.d["archivo"]
        self.archivo_nombre.value = os.path.basename(ruta) or "(sin archivo)"
        try:
            self.datos = self.app.reproductor.info(ruta)
        except ArchivoNoValido as e:
            self.datos = None
            self.total = 0.0
            self.archivo_info.value = f"No se puede leer: {e}"
            self.archivo_info.color = "#F87171"
            self.mensaje_onda.content = ft.Text("No se puede leer el archivo: elige otro con «Cambiar…»", size=12,
                                                color="#F87171")
            self.recorte.disabled = True
            self.boton_escuchar.disabled = True
            actualizar(self.archivo_nombre, self.archivo_info, self.mensaje_onda, self.recorte, self.boton_escuchar)
            return
        d = self.datos
        canales = {1: "mono", 2: "estéreo"}.get(d["canales"], f"{d['canales']} canales")
        self.archivo_info.value = (f"{d['formato']} · {d['frecuencia'] / 1000:g} kHz · {canales} · "
                                   f"{tiempo(d['duracion'], decimas=d['duracion'] < 60)} · "
                                   f"{formatear_bytes(d['tamano'])}"
                                   + (" · en memoria" if self.app.reproductor.en_memoria(ruta) else " · desde disco"))
        self.archivo_info.color = ft.Colors.ON_SURFACE_VARIANT
        self.total = max(0.01, d["duracion"])
        inicio = max(0.0, min(self.d["inicio"], self.total))
        fin = self.total if self.d["fin"] is None else max(inicio, min(self.d["fin"], self.total))
        self.recorte.min = 0
        self.recorte.max = self.total
        self.recorte.start_value = inicio
        self.recorte.end_value = fin
        self.recorte.disabled = False
        self.boton_escuchar.disabled = False
        self._pintar_recorte()
        actualizar(self.archivo_nombre, self.archivo_info, self.recorte, self.boton_escuchar)
        guardado = analisis.analisis_guardado(ruta)
        if guardado:
            self._onda_lista(ruta, guardado)
        else:
            self.mensaje_onda.visible = True
            actualizar(self.mensaje_onda)

            def trabajo():
                try:
                    datos = analisis.analizar(ruta)
                except Exception:
                    datos = None
                self.app.despachar(self._onda_lista, ruta, datos)

            threading.Thread(target=trabajo, daemon=True).start()

    def _onda_lista(self, ruta, datos):
        if not self.abierto or ruta != self.d["archivo"]:
            return
        if not datos:
            self.mensaje_onda.content = ft.Text("No se pudo dibujar la forma de onda", size=12, color="#F87171")
            actualizar(self.mensaje_onda)
            return
        self.onda = datos
        self.mensaje_onda.visible = False
        self._dibujar_onda()
        lufs = datos.get("lufs")
        self.texto_pico.value = (f"{lufs:.1f} LUFS · pico {datos['pico_db']:.1f} dBFS" if lufs is not None else
                                 f"Pico {datos['pico_db']:.1f} dBFS · casi silencio")
        self.boton_normalizar.disabled = False
        actualizar(self.mensaje_onda, self.canvas, self.texto_pico, self.boton_normalizar)

    def _dibujar_onda(self):
        if not self.onda:
            return
        valores = self.onda["onda"] or [0.0]
        n = len(valores)
        columnas = ANCHO_ONDA // 2
        mitad = ALTO_ONDA / 2
        puntos = []
        for i in range(columnas):
            a = int(i * n / columnas)
            b = max(a + 1, int((i + 1) * n / columnas))
            valor = max(valores[a:b])
            alto = max(0.6, valor * (mitad - 6))
            x = i * 2 + 1
            puntos += [ft.Offset(x, mitad - alto), ft.Offset(x, mitad + alto)]
        _, claro = color_pad(self.d["color"])
        self.canvas.shapes = [
            cv.Line(0, mitad, ANCHO_ONDA, mitad, paint=ft.Paint(color=ft.Colors.with_opacity(0.25, claro),
                                                                stroke_width=1)),
            cv.Points(points=puntos, point_mode=cv.PointMode.LINES,
                      paint=ft.Paint(color=claro, stroke_width=1.5, stroke_cap=ft.StrokeCap.ROUND)),
        ]

    def _pintar_recorte(self):
        if self.total <= 0:
            return
        x1 = round(self.recorte.start_value / self.total * ANCHO_ONDA)
        x2 = round(self.recorte.end_value / self.total * ANCHO_ONDA)
        self.sombra_izq.width = x1
        self.sombra_der.left = x2
        self.sombra_der.width = ANCHO_ONDA - x2
        duracion = self.recorte.end_value - self.recorte.start_value
        self.texto_recorte.value = (f"{tiempo(self.recorte.start_value, True)} a {tiempo(self.recorte.end_value, True)}"
                                    f"   ({tiempo(duracion, True)})")
        actualizar(self.sombra_izq, self.sombra_der, self.texto_recorte)

    async def _cambiar_archivo(self):
        rutas = await self.app.elegir_audios(multiple=False)
        if not rutas:
            return
        self._detener_escucha()
        self.d["archivo"] = os.path.abspath(rutas[0])
        self.d["inicio"] = 0.0
        self.d["fin"] = None
        self.onda = None
        self.canvas.shapes = []
        self.mensaje_onda.content = ft.Row([ft.ProgressRing(width=18, height=18, stroke_width=2),
                                            ft.Text("Leyendo la forma de onda…", size=12)], tight=True, spacing=10)
        self.mensaje_onda.visible = True
        actualizar(self.canvas, self.mensaje_onda)
        self._leer_archivo()

    # ── Cambios ──

    def _color(self, nombre):
        self.d["color"] = nombre
        intenso, claro = color_pad(nombre)
        self.muestra.gradient = degradado([intenso, claro])
        self._pintar_paleta()
        self._dibujar_onda()
        actualizar(self.muestra, self.paleta, self.canvas)

    async def _cambio_recorte(self, e):
        self.d["inicio"] = round(float(self.recorte.start_value), 3)
        fin = float(self.recorte.end_value)
        self.d["fin"] = None if fin >= self.total - 0.005 else round(fin, 3)
        self._pintar_recorte()

    def _sin_recorte(self):
        if self.total <= 0:
            return
        self.recorte.start_value = 0
        self.recorte.end_value = self.total
        self.d["inicio"] = 0.0
        self.d["fin"] = None
        self._pintar_recorte()
        actualizar(self.recorte)

    async def _cambio_volumen(self, e):
        self.d["ganancia_db"] = round(float(e.control.value), 1)
        self.texto_volumen.value = texto_db(self.d["ganancia_db"])
        if self.voz is not None:
            self.voz.ganancia = db_a_lineal(self.d["ganancia_db"])
        actualizar(self.texto_volumen)

    def _normalizar(self):
        if not self.onda:
            return
        ganancia, limitada = analisis.ganancia_igualada(self.onda, self.app.ajustes["objetivo_lufs"])
        if limitada:
            self.app.aviso("El pico no deja subirlo más sin saturar: quedó un poco por debajo de la referencia",
                           duracion=3500)
        self.d["ganancia_db"] = ganancia
        self.volumen.value = ganancia
        self.texto_volumen.value = texto_db(ganancia)
        if self.voz is not None:
            self.voz.ganancia = db_a_lineal(ganancia)
        actualizar(self.volumen, self.texto_volumen)

    def _texto_pan(self):
        pan = self.d["pan"]
        self.texto_pan.value = "Centro" if abs(pan) < 0.01 else (f"I {abs(pan) * 100:.0f}%" if pan < 0 else
                                                                 f"D {pan * 100:.0f}%")

    async def _cambio_pan(self, e):
        self.d["pan"] = round(float(e.control.value), 2)
        self._texto_pan()
        if self.voz is not None:
            self.voz.pan = self.d["pan"]
        actualizar(self.texto_pan)

    async def _cambio_fade_in(self, e):
        self.d["fade_entrada"] = round(float(e.control.value), 1)
        self.texto_fin.value = f"{self.d['fade_entrada']:.1f} s"
        actualizar(self.texto_fin)

    async def _cambio_fade_out(self, e):
        self.d["fade_salida"] = round(float(e.control.value), 1)
        self.texto_fout.value = f"{self.d['fade_salida']:.1f} s"
        actualizar(self.texto_fout)

    async def _cambio_modo(self, e):
        self.d["modo"] = e.control.value or "reiniciar"
        self.texto_modo.value = DESCRIPCION_MODOS[self.d["modo"]]
        actualizar(self.texto_modo)

    async def _cambio_salida(self, e):
        self.d["salida"] = int(e.control.value or 0)

    async def _cambio_grupo(self, e):
        self.d["grupo"] = int(e.control.value or 0)

    async def _cambio_bucle(self, e):
        self.d["bucle"] = bool(e.control.value)

    async def _cambio_musica(self, e):
        self.d["musica"] = bool(e.control.value)
        if self.d["musica"] and self.d["atenua"]:
            self.d["atenua"] = False
            self.atenua.value = False
            actualizar(self.atenua)

    async def _cambio_atenua(self, e):
        self.d["atenua"] = bool(e.control.value)
        if self.d["atenua"] and self.d["musica"]:
            self.d["musica"] = False
            self.musica.value = False
            actualizar(self.musica)

    # ── Atajo ──

    def _asignar(self):
        self.app.captura = self._tecla_recibida
        self.zona_tecla.content = ft.Text("Presiona una tecla…", color=ft.Colors.PRIMARY, weight=ft.FontWeight.W_700)
        self.aviso_tecla.value = "Letras, números, F1–F12, teclado numérico; con Ctrl, Alt o Shift si quieres."
        self.aviso_tecla.color = ft.Colors.ON_SURFACE_VARIANT
        actualizar(self.zona_tecla, self.aviso_tecla)

    def _tecla_recibida(self, atajo):
        if not self.abierto:
            return
        self.aviso_tecla.color = "#FBBF24"
        if atajo == "Escape":
            self.aviso_tecla.value = ""
        elif atajos.es_reservado(atajo):
            self.aviso_tecla.value = f"«{atajos.visible(atajo)}» está reservada: {atajos.RESERVADOS[atajo]}."
        else:
            self.d["atajo"] = atajo
            otro = self.app.espectaculo.por_atajo(atajo)
            if otro is not None and otro["id"] != self.d["id"]:
                self.aviso_tecla.value = f"«{otro['nombre']}» también usa esta tecla: se la quitaremos al guardar."
            else:
                self.aviso_tecla.value = ""
        self._pintar_tecla()
        actualizar(self.aviso_tecla)

    def _aprender_midi(self):
        if not midi.DISPONIBLE:
            self.aviso_midi.value = "MIDI no está disponible en este equipo."
            actualizar(self.aviso_midi)
            return
        self.app.captura_midi = self._midi_recibido
        self.zona_midi.content = ft.Text("Toca el controlador…", color=ft.Colors.PRIMARY, weight=ft.FontWeight.W_700)
        if self.app.midi.conectado:
            self.aviso_midi.value = "Pulsa un pad, una tecla o un botón del controlador."
            self.aviso_midi.color = ft.Colors.ON_SURFACE_VARIANT
        else:
            self.aviso_midi.value = "No hay un controlador MIDI conectado: elígelo en Ajustes › Control MIDI."
            self.aviso_midi.color = "#FBBF24"
        actualizar(self.zona_midi, self.aviso_midi)

    def _midi_recibido(self, clave):
        if not self.abierto:
            return
        self.aviso_midi.color = "#FBBF24"
        acciones = self.app.ajustes["midi_acciones"] or {}
        reservada = next((a for a, c in acciones.items() if c == clave), None)
        if reservada:
            self.aviso_midi.value = f"«{midi.visible(clave)}» ya es «{midi.ACCIONES[reservada]}» (Ajustes)."
        else:
            self.d["midi"] = clave
            otro = self.app.espectaculo.por_midi(clave)
            if otro is not None and otro["id"] != self.d["id"]:
                self.aviso_midi.value = f"«{otro['nombre']}» también usa {midi.visible(clave)}: se lo quitaremos al guardar."
            else:
                self.aviso_midi.value = midi.visible(clave)
                self.aviso_midi.color = ft.Colors.ON_SURFACE_VARIANT
        self._pintar_midi()
        actualizar(self.aviso_midi)

    def _sin_midi(self):
        self.app.captura_midi = None
        self.d["midi"] = ""
        self.aviso_midi.value = ""
        self._pintar_midi()
        actualizar(self.aviso_midi)

    def _sin_tecla(self):
        self.app.captura = None
        self.d["atajo"] = ""
        self.aviso_tecla.value = ""
        self._pintar_tecla()
        actualizar(self.aviso_tecla)

    # ── Pre-escucha ──

    def _borrador(self):
        borrador = dict(self.d)
        borrador["nombre"] = (self.campo_nombre.value or "").strip() or self.original["nombre"]
        borrador["notas"] = self.campo_notas.value or ""
        return borrador

    def _escuchar(self, desde=None):
        if self.total <= 0:
            return
        self.voz = self.app.preescuchar(self._borrador(), desde)
        self._desde = self.d["inicio"] if desde is None else desde
        if self.voz is not None:
            self.boton_escuchar.content = "Desde el inicio"
            actualizar(self.boton_escuchar)

    async def _tocar_onda(self, e):
        if self.total <= 0 or e.local_position is None:
            return
        segundo = max(0.0, min(self.total - 0.05, e.local_position.x / ANCHO_ONDA * self.total))
        self._escuchar(segundo)

    def _detener_escucha(self):
        self.app.reproductor.detener_preescucha()
        self.voz = None
        self.cabezal.visible = False
        self.boton_escuchar.content = "Escuchar"
        actualizar(self.cabezal, self.boton_escuchar)

    async def _seguir(self):
        """Mueve el cabezal sobre la forma de onda mientras suena la pre-escucha."""
        while self.abierto:
            voz = self.voz
            if voz is not None and self.total > 0:
                if voz.estado == "terminada":
                    self._detener_escucha()
                else:
                    x = max(0, min(ANCHO_ONDA - 2, round((self._desde + voz.posicion) / self.total * ANCHO_ONDA)))
                    if x != self.cabezal.left or not self.cabezal.visible:
                        self.cabezal.left = x
                        self.cabezal.visible = True
                        actualizar(self.cabezal)
            await asyncio.sleep(0.04)

    # ── Guardar y cerrar ──

    def _guardar(self):
        esp = self.app.espectaculo
        cambios = self._borrador()
        cambios.pop("id", None)
        cambios.pop("pos", None)
        if cambios["atajo"]:
            otro = esp.por_atajo(cambios["atajo"])
            if otro is not None and otro["id"] != self.original["id"]:
                esp.actualizar_sonido(otro["id"], atajo="")
        if cambios["midi"]:
            otro = esp.por_midi(cambios["midi"])
            if otro is not None and otro["id"] != self.original["id"]:
                esp.actualizar_sonido(otro["id"], midi="")
        sonido = esp.actualizar_sonido(self.original["id"], **cambios)
        if sonido is not None:
            self.app.reproductor.aplicar_en_vivo(sonido)
            self.app.reproductor.precargar([sonido["archivo"]])
        self._cerrar()
        self.app.cambio([sonido] if sonido else None, f"Editar «{sonido['nombre']}»" if sonido else None)

    def _quitar(self):
        sid = self.original["id"]
        self._cerrar()
        self.app.escenario.quitar(sid)

    def _cerrar(self):
        self.app.cerrar_dialogo()
        self._limpiar()

    async def _al_cerrar(self, _=None):
        self._limpiar()

    def _limpiar(self):
        if not self.abierto:
            return
        self.abierto = False
        if self.app.captura == self._tecla_recibida:
            self.app.captura = None
        if self.app.captura_midi == self._midi_recibido:
            self.app.captura_midi = None
        self.app.enfocar(self.campo_nombre, False)
        self.app.enfocar(self.campo_notas, False)
        self.app.reproductor.detener_preescucha()
