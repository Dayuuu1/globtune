"""Introducción de la primera vez: qué es GlobTune y cómo se usa, en seis pasos.

Aparece sola la primera vez que se abre la app (sobre la pantalla de Inicio) y se puede volver a
ver desde Ayuda. Se avanza con los botones o con las flechas del teclado.
"""

import flet as ft

from .estilo import COLORES, DEGRADADO_MARCA, accion, actualizar, degradado, tecla

PASOS = [
    {"icono": ft.Icons.GRAPHIC_EQ, "colores": DEGRADADO_MARCA, "etiqueta": "Bienvenido a GlobTune",
     "titulo": "Tu consola de efectos para eventos en vivo",
     "texto": "Lanza efectos de sonido, música y anuncios con un clic, una tecla, un controlador MIDI o el celular. "
              "Pensado para concursos, graduaciones, obras, conferencias y fiestas, y funciona sin internet.",
     "teclas": []},
    {"icono": ft.Icons.THEATER_COMEDY, "colores": COLORES["violeta"], "etiqueta": "Paso 1",
     "titulo": "Cada evento es un espectáculo",
     "texto": "Un espectáculo guarda tus sonidos, la música, la secuencia y las notas del evento en su propia "
              "carpeta. Lo creas en Inicio y se guarda solo con cada cambio. Para llevarlo a otra PC, exporta un "
              "paquete .gtpack con todos sus audios.",
     "teclas": []},
    {"icono": ft.Icons.GRID_VIEW_ROUNDED, "colores": COLORES["naranja"], "etiqueta": "Paso 2",
     "titulo": "Pads y bancos",
     "texto": "Cada audio es un pad: suena con un clic o con su tecla. Agrúpalos en bancos, uno por momento del "
              "evento. En modo Edición cambias nombre, color, tecla, volumen y recorte, o arrastras los pads para "
              "ordenarlos.",
     "teclas": [("Ctrl+E", "Modo edición"), ("Ctrl+1 … 9", "Cambiar de banco")]},
    {"icono": ft.Icons.QUEUE_MUSIC, "colores": COLORES["cian"], "etiqueta": "Paso 3",
     "titulo": "Música de fondo y secuencia",
     "texto": "Arma listas de canciones con fundido cruzado que bajan solas cuando suena un anuncio. Si el evento "
              "tiene guion, ordena los momentos en la Secuencia y avánzalos con la barra espaciadora.",
     "teclas": [("Espacio", "GO: siguiente cue"), ("Ctrl+P", "Pausar todo")]},
    {"icono": ft.Icons.VERIFIED_USER, "colores": COLORES["verde"], "etiqueta": "Paso 4",
     "titulo": "Tranquilidad durante el show",
     "texto": "Antes de empezar, «Revisar» comprueba archivos, salidas de audio y teclas. Bloquea el show con un "
              "PIN para que nadie lo edite por error y, si algo se sale de control, Esc detiene todo con un "
              "fundido.",
     "teclas": [("Esc", "Detener todo"), ("Ctrl+L", "Bloquear el show")]},
    {"icono": ft.Icons.ROCKET_LAUNCH, "colores": COLORES["rosa"], "etiqueta": "Todo listo",
     "titulo": "¡Empecemos!",
     "texto": "Crea tu primer espectáculo y cárgale tus audios, o explora la demostración para probar todo antes. "
              "Esta guía, los atajos y cómo escribirnos por errores o ideas están siempre en Ayuda.",
     "teclas": []},
]
ANCHO = 620


class Bienvenida:
    def __init__(self, app):
        self.app = app
        self.paso = 0
        self.contenido = ft.AnimatedSwitcher(
            content=self._vista(0), duration=260, reverse_duration=120,
            transition=ft.AnimatedSwitcherTransition.FADE, switch_in_curve=ft.AnimationCurve.EASE_OUT)
        self.puntos = ft.Row(spacing=6, tight=True)
        self.boton_atras = ft.OutlinedButton(content="Atrás", icon=ft.Icons.ARROW_BACK, on_click=accion(self._mover, -1))
        self.boton_siguiente = ft.FilledButton(content="Siguiente", icon=ft.Icons.ARROW_FORWARD,
                                               on_click=accion(self._mover, 1))
        self.boton_demo = ft.OutlinedButton(content="Explorar la demostración", icon=ft.Icons.AUTO_AWESOME,
                                            on_click=accion(self._terminar, "demo"))
        self.boton_crear = ft.FilledButton(content="Crear mi espectáculo", icon=ft.Icons.ADD,
                                           on_click=accion(self._terminar, "nuevo"))
        self.saltar = ft.TextButton(content="Saltar la introducción", on_click=accion(self._terminar, None))
        pie = ft.Container(
            padding=ft.Padding.only(left=20, right=20, top=6, bottom=18),
            content=ft.Column([
                ft.Container(self.puntos, alignment=ft.Alignment.CENTER),
                ft.Row([self.saltar, ft.Container(expand=True), self.boton_atras, self.boton_siguiente,
                        self.boton_demo, self.boton_crear], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ], spacing=14),
        )
        self._pintar_controles()
        self.dialogo = ft.AlertDialog(
            modal=True, content_padding=0, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            shape=ft.RoundedRectangleBorder(radius=24),
            content=ft.Container(width=ANCHO, content=ft.Column([self.contenido, pie], spacing=0, tight=True)),
        )
        app.captura = self._tecla
        app.mostrar_dialogo(self.dialogo)

    # ── Vista de cada paso ──

    def _vista(self, indice):
        paso = PASOS[indice]
        blanco = ft.Colors.WHITE
        circulo = ft.Container(width=104, height=104, border_radius=52, alignment=ft.Alignment.CENTER,
                               bgcolor=ft.Colors.with_opacity(0.18, blanco),
                               border=ft.Border.all(1.5, ft.Colors.with_opacity(0.45, blanco)),
                               content=ft.Icon(paso["icono"], size=54, color=blanco))
        if indice == 0:
            circulo.content = ft.Image(src="icon.png", width=84, height=84, border_radius=24)
            circulo.bgcolor = ft.Colors.with_opacity(0.12, blanco)
        banner = ft.Container(
            height=210, gradient=degradado(paso["colores"]),
            content=ft.Stack([
                # Círculos de adorno, como ondas de sonido que salen del ícono.
                ft.Container(width=320, height=320, border_radius=160, left=-90, top=-150,
                             border=ft.Border.all(1.5, ft.Colors.with_opacity(0.16, blanco))),
                ft.Container(width=240, height=240, border_radius=120, right=-70, bottom=-130,
                             border=ft.Border.all(1.5, ft.Colors.with_opacity(0.16, blanco))),
                ft.Container(width=150, height=150, border_radius=75, right=40, top=-90,
                             bgcolor=ft.Colors.with_opacity(0.07, blanco)),
                ft.Container(
                    left=0, right=0, top=0, bottom=0, alignment=ft.Alignment.CENTER,
                    content=ft.Column([
                        circulo,
                        ft.Text(paso["etiqueta"].upper(), size=12, weight=ft.FontWeight.W_800,
                                color=ft.Colors.with_opacity(0.9, blanco)),
                    ], spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ),
            ]),
        )
        teclas = []
        for atajo, que in paso["teclas"]:
            teclas.append(ft.Row([tecla(atajo, tam=12), ft.Text(que, size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                                 spacing=6, tight=True))
        cuerpo = ft.Container(
            padding=ft.Padding.only(left=32, right=32, top=24, bottom=4), height=196,
            content=ft.Column([
                ft.Text(paso["titulo"], size=23, weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER),
                ft.Text(paso["texto"], size=14, color=ft.Colors.ON_SURFACE_VARIANT, text_align=ft.TextAlign.CENTER),
                ft.Row(teclas, spacing=22, alignment=ft.MainAxisAlignment.CENTER, wrap=True) if teclas
                else ft.Container(),
            ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        )
        return ft.Column([banner, cuerpo], spacing=0, key=f"paso-{indice}")

    def _pintar_controles(self):
        ultimo = self.paso == len(PASOS) - 1
        self.puntos.controls = [
            ft.Container(width=22 if i == self.paso else 8, height=8, border_radius=4,
                         bgcolor=ft.Colors.PRIMARY if i == self.paso else ft.Colors.OUTLINE,
                         animate=ft.Animation(220, ft.AnimationCurve.EASE_OUT),
                         on_click=accion(self._ir, i))
            for i in range(len(PASOS))]
        self.boton_atras.visible = self.paso > 0
        self.boton_siguiente.visible = not ultimo
        self.boton_siguiente.content = "Comenzar el recorrido" if self.paso == 0 else "Siguiente"
        self.boton_demo.visible = self.boton_crear.visible = ultimo
        self.saltar.visible = not ultimo

    # ── Navegación ──

    def _ir(self, indice):
        indice = max(0, min(len(PASOS) - 1, indice))
        if indice == self.paso:
            return
        self.paso = indice
        self.contenido.content = self._vista(indice)
        self._pintar_controles()
        actualizar(self.dialogo)

    def _mover(self, paso):
        self._ir(self.paso + paso)

    def _tecla(self, atajo):
        if self.dialogo.open is False:
            return
        # Solo las flechas: Enter y Espacio ya los usa el botón que tiene el foco.
        if atajo == "Arrow Right":
            self._mover(1)
        elif atajo == "Arrow Left":
            self._mover(-1)
        self.app.captura = self._tecla  # la captura es de una sola tecla: se vuelve a pedir

    def _terminar(self, siguiente):
        app = self.app
        if app.captura == self._tecla:
            app.captura = None
        app.ajustes.actualizar(bienvenida_vista=True)
        app.cerrar_dialogo()
        if siguiente and not app.puede_editar():  # show bloqueado: no se cambia de espectáculo
            return
        if siguiente == "demo":
            from .pagina_inicio import abrir_demo
            abrir_demo(app)
        elif siguiente == "nuevo":
            app.ir_a("inicio")
            app.paginas["inicio"]._nuevo()
        else:
            app.aviso("Puedes volver a ver la introducción cuando quieras en Ayuda", duracion=4000)
