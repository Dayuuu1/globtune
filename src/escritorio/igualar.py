"""Igualar volúmenes: todos los sonidos con la misma sonoridad percibida (LUFS).

Mide cada archivo como se mide en radio y streaming (ITU-R BS.1770) y propone el volumen de cada
pad para que suenen parejos; el pico nunca pasa de -1 dBFS (así no satura). Medir puede tardar
con archivos largos: va en segundo plano y queda guardado para la próxima vez.
"""

import threading

import flet as ft

from globtune import analisis
from globtune.utils import plural, recortar, texto_db

from .estilo import accion, actualizar, color_pad

ALCANCES = {"todos": "Todos", "efectos": "Efectos y anuncios", "musica": "Música de fondo"}
TECHO = -1.0


class Igualar:
    def __init__(self, app):
        self.app = app
        self.medidas = {}            # id de sonido → análisis (o None si no se pudo leer)
        self.elegidos = {}           # id de sonido → se aplica (casilla)
        self.cancelado = False
        objetivo = float(app.ajustes["objetivo_lufs"])
        self.texto_objetivo = ft.Text(f"{objetivo:g} LUFS", size=13, weight=ft.FontWeight.W_800,
                                      font_family="Consolas", width=84)
        self.objetivo = ft.Slider(min=-24, max=-10, divisions=14, value=objetivo, expand=True,
                                  on_change=self._mover_objetivo, on_change_end=self._soltar_objetivo)
        self.alcance = ft.SegmentedButton(
            selected=["todos"], allow_multiple_selection=False, on_change=self._cambio_alcance,
            segments=[ft.Segment(value=k, label=ft.Text(v)) for k, v in ALCANCES.items()])
        self.proteger = ft.Switch(label="No pasar de -1 dBFS de pico", value=True, on_change=self._recalcular)
        self.progreso = ft.ProgressBar(value=0, bar_height=4, border_radius=4)
        self.estado = ft.Text("Midiendo…", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.filas = ft.ListView(spacing=2, expand=True)
        self.boton_aplicar = ft.FilledButton(content="Aplicar", icon=ft.Icons.CHECK, disabled=True,
                                             on_click=accion(self._aplicar))
        encabezado = ft.Row([
            ft.Container(width=40),
            ft.Text("SONIDO", size=11, weight=ft.FontWeight.W_700, expand=True, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("MEDIDO", size=11, weight=ft.FontWeight.W_700, width=82, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("PICO", size=11, weight=ft.FontWeight.W_700, width=70, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("AHORA", size=11, weight=ft.FontWeight.W_700, width=70, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("QUEDA", size=11, weight=ft.FontWeight.W_700, width=90, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=8)
        self.dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Row([ft.Icon(ft.Icons.EQUALIZER), ft.Text("Igualar volúmenes")], spacing=10),
            content=ft.Container(width=720, height=500, content=ft.Column([
                ft.Text("Mide la sonoridad de cada sonido (LUFS, la medida de la radio y el streaming) y ajusta "
                        "el volumen de los pads para que todos suenen parejos. Después puedes retocar cualquiera "
                        "en su editor.", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row([ft.Text("Referencia", size=13, width=84), self.objetivo, self.texto_objetivo,
                        ft.Text("-14 fuerte · -16 normal · -20 suave", size=11,
                                color=ft.Colors.ON_SURFACE_VARIANT)],
                       spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row([self.alcance, self.proteger], spacing=16, wrap=True,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Column([self.progreso, self.estado], spacing=4),
                encabezado,
                self.filas,
            ], spacing=10)),
            actions=[ft.TextButton(content="Cancelar", on_click=accion(self._cerrar)), self.boton_aplicar],
        )
        app.mostrar_dialogo(self.dialogo)
        threading.Thread(target=self._medir, daemon=True, name="GlobTune-igualar").start()

    # ── Medición ──

    def _sonidos(self):
        esp = self.app.espectaculo
        alcance = (self.alcance.selected or ["todos"])[0]
        resultado = []
        for _, sonido in esp.sonidos():
            if alcance == "efectos" and sonido["musica"]:
                continue
            if alcance == "musica" and not sonido["musica"]:
                continue
            resultado.append(sonido)
        return resultado

    def _medir(self):
        sonidos = [s for _, s in self.app.espectaculo.sonidos()]
        for i, sonido in enumerate(sonidos):
            if self.cancelado:
                return
            if sonido["id"] not in self.medidas:
                try:
                    self.medidas[sonido["id"]] = analisis.analizar(sonido["archivo"])
                except (analisis.ArchivoNoValido, OSError, TypeError):
                    self.medidas[sonido["id"]] = None
            self.app.despachar(self._avance, i + 1, len(sonidos), sonido["nombre"])
        self.app.despachar(self._medido)

    def _avance(self, hechos, total, nombre):
        self.progreso.value = hechos / max(1, total)
        self.estado.value = f"Midiendo {hechos} de {total}: {recortar(nombre, 50)}"
        actualizar(self.progreso, self.estado)

    def _medido(self):
        self.progreso.visible = False
        self._pintar()

    # ── Propuesta ──

    def _propuesta(self, sonido):
        datos = self.medidas.get(sonido["id"])
        if not datos:
            return None, False
        techo = TECHO if self.proteger.value else 12.0
        return analisis.ganancia_igualada(datos, float(self.objetivo.value), techo)

    async def _recalcular(self, _=None):
        self._pintar()

    def _pintar(self):
        if self.progreso.visible:
            return
        sonidos = self._sonidos()
        filas = []
        cambian = 0
        limitados = 0
        ilegibles = 0
        for sonido in sonidos:
            datos = self.medidas.get(sonido["id"])
            nueva, limitada = self._propuesta(sonido)
            elegido = self.elegidos.setdefault(sonido["id"], True)
            if datos is None:
                ilegibles += 1
            elif elegido and abs(nueva - sonido["ganancia_db"]) >= 0.1:
                cambian += 1
            limitados += bool(limitada and elegido)
            filas.append(self._fila(sonido, datos, nueva, limitada, elegido))
        self.filas.controls = filas
        partes = [f"{plural(cambian, 'pad cambia', 'pads cambian')} de volumen"]
        if limitados:
            partes.append(f"{limitados} no llega{'n' if limitados > 1 else ''} a la referencia sin saturar")
        if ilegibles:
            partes.append(f"{plural(ilegibles, 'archivo')} sin leer")
        self.estado.value = " · ".join(partes)
        self.boton_aplicar.disabled = cambian == 0
        self.boton_aplicar.content = f"Aplicar a {plural(cambian, 'pad')}" if cambian else "Aplicar"
        actualizar(self.filas, self.estado, self.boton_aplicar)

    def _fila(self, sonido, datos, nueva, limitada, elegido):
        gris = ft.Colors.ON_SURFACE_VARIANT
        if datos is None:
            medido = ft.Text("no se lee", size=12, color="#F87171", width=82)
            pico = ft.Text("", width=70)
            queda = ft.Text("—", size=12, width=90, color=gris)
        else:
            lufs = datos.get("lufs")
            medido = ft.Text(f"{lufs:.1f}" if lufs is not None else "silencio", size=12, width=82,
                             font_family="Consolas")
            pico = ft.Text(f"{datos['pico_db']:.1f}", size=12, width=70, font_family="Consolas", color=gris)
            cambio = abs(nueva - sonido["ganancia_db"]) >= 0.1
            queda = ft.Row([
                ft.Text(texto_db(nueva), size=12, weight=ft.FontWeight.W_800 if cambio else None,
                        font_family="Consolas", color=("#F59E0B" if limitada else "#22C55E") if cambio else gris),
                ft.Icon(ft.Icons.WARNING_ROUNDED, size=14, color="#F59E0B",
                        tooltip="El pico no deja subirlo más sin saturar") if limitada else ft.Container(),
            ], spacing=2, width=90)

        async def marcar(e, sid=sonido["id"]):
            self.elegidos[sid] = bool(e.control.value)
            self._pintar()

        return ft.Row([
            ft.Checkbox(value=elegido and datos is not None, disabled=datos is None, on_change=marcar, width=32),
            ft.Container(width=8, height=8, border_radius=4, bgcolor=color_pad(sonido["color"])[0]),
            ft.Text(sonido["nombre"], size=13, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            medido, pico,
            ft.Text(texto_db(sonido["ganancia_db"]), size=12, width=70, font_family="Consolas", color=gris),
            queda,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    async def _mover_objetivo(self, e):
        self.texto_objetivo.value = f"{float(e.control.value):g} LUFS"
        actualizar(self.texto_objetivo)

    async def _soltar_objetivo(self, e):
        self.app.ajustes.actualizar(objetivo_lufs=float(e.control.value))
        self._pintar()

    async def _cambio_alcance(self, e):
        self._pintar()

    # ── Aplicar ──

    def _aplicar(self):
        if not self.app.puede_editar():
            return
        esp = self.app.espectaculo
        cambiados = []
        for sonido in self._sonidos():
            if not self.elegidos.get(sonido["id"], True) or self.medidas.get(sonido["id"]) is None:
                continue
            nueva, _ = self._propuesta(sonido)
            if abs(nueva - sonido["ganancia_db"]) >= 0.1:
                esp.actualizar_sonido(sonido["id"], ganancia_db=nueva)
                actualizado = esp.sonido(sonido["id"])
                self.app.reproductor.aplicar_en_vivo(actualizado)
                cambiados.append(actualizado)
        self._cerrar()
        if cambiados:
            self.app.cambio(cambiados, f"Igualar el volumen de {plural(len(cambiados), 'pad')}")
            self.app.aviso(f"Volumen igualado en {plural(len(cambiados), 'pad')} "
                           f"({float(self.objetivo.value):g} LUFS) · Ctrl+Z lo deshace", duracion=4000)

    def _cerrar(self):
        self.cancelado = True
        self.app.cerrar_dialogo()
