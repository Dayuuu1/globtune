"""Sistema de diseño de GlobTune: consola oscura, violeta y cian de la marca, pads de colores intensos."""

import functools
import inspect

import flet as ft

VIOLETA = "#7C3AED"
CIAN = "#06B6D4"
DEGRADADO_MARCA = [VIOLETA, CIAN]
DEGRADADO_PANICO = ["#DC2626", "#F43F5E"]
DEGRADADO_GO = ["#059669", "#22C55E"]
RADIO = 16
RADIO_CHICO = 10
ANCHO_PANEL = 340

# Colores de los pads: [intenso, claro]
COLORES = {
    "violeta": ["#7C3AED", "#A78BFA"],
    "indigo": ["#4F46E5", "#818CF8"],
    "azul": ["#2563EB", "#60A5FA"],
    "cian": ["#0891B2", "#22D3EE"],
    "turquesa": ["#0D9488", "#2DD4BF"],
    "verde": ["#059669", "#34D399"],
    "lima": ["#65A30D", "#A3E635"],
    "amarillo": ["#CA8A04", "#FACC15"],
    "naranja": ["#EA580C", "#FB923C"],
    "rojo": ["#DC2626", "#F87171"],
    "rosa": ["#DB2777", "#F472B6"],
    "gris": ["#475569", "#94A3B8"],
}
NOMBRES_COLORES = {
    "violeta": "Violeta", "indigo": "Índigo", "azul": "Azul", "cian": "Cian", "turquesa": "Turquesa",
    "verde": "Verde", "lima": "Lima", "amarillo": "Amarillo", "naranja": "Naranja", "rojo": "Rojo", "rosa": "Rosa",
    "gris": "Gris",
}


def color_pad(nombre):
    return COLORES.get(nombre, COLORES["violeta"])


def tema(oscuro=False):
    """Material 3 con la paleta de GlobTune."""
    if oscuro:
        colores = ft.ColorScheme(
            primary="#A78BFA", on_primary="#1A0B3D",
            primary_container="#33206B", on_primary_container="#E9DDFF",
            secondary="#22D3EE", on_secondary="#00262E",
            secondary_container="#123B47", on_secondary_container="#C9F3FB",
            tertiary="#F472B6",
            error="#F87171",
            surface="#0A0B10", on_surface="#ECEEF4", on_surface_variant="#9AA0B1",
            surface_container_lowest="#06070A", surface_container_low="#101219",
            surface_container="#151821", surface_container_high="#1C202B", surface_container_highest="#252A37",
            outline="#3A4052", outline_variant="#222736",
        )
    else:
        colores = ft.ColorScheme(
            primary=VIOLETA, on_primary="#FFFFFF",
            primary_container="#EDE4FF", on_primary_container="#2A0D6B",
            secondary="#0E7490", on_secondary="#FFFFFF",
            secondary_container="#D3F4FA", on_secondary_container="#06323C",
            tertiary="#DB2777",
            error="#DC2626",
            surface="#F4F5F9", on_surface="#14161D", on_surface_variant="#5B6172",
            surface_container_lowest="#FFFFFF", surface_container_low="#FFFFFF",
            surface_container="#ECEEF4", surface_container_high="#E4E7EF", surface_container_highest="#DADEE8",
            outline="#C3C8D4", outline_variant="#E1E4EC",
        )
    return ft.Theme(color_scheme_seed=VIOLETA, color_scheme=colores, visual_density=ft.VisualDensity.COMPACT)


def degradado(colores, vertical=False):
    return ft.LinearGradient(
        begin=ft.Alignment.TOP_CENTER if vertical else ft.Alignment.TOP_LEFT,
        end=ft.Alignment.BOTTOM_CENTER if vertical else ft.Alignment.BOTTOM_RIGHT,
        colors=colores,
    )


# ── Utilidades de eventos ──

def accion(funcion, *args):
    """Manejador asíncrono que llama a `funcion(*args)`.

    Los manejadores async corren en el hilo del bucle de Flet, el mismo donde llegan
    los avisos de los hilos de trabajo: así el estado nunca se toca desde dos hilos a la vez.
    """
    async def manejador(_=None):
        funcion(*args)
    return manejador


def editable(metodo):
    """Decorador para lo que cambia el espectáculo: no hace nada (y lo avisa) si el show está bloqueado.

    Sirve para métodos de la app y de las páginas (que tienen `self.app`), sincrónicos o asíncronos.
    """
    def app_de(objeto):
        return getattr(objeto, "app", objeto)

    if inspect.iscoroutinefunction(metodo):
        @functools.wraps(metodo)
        async def envoltura_async(self, *args, **kwargs):
            if app_de(self).puede_editar():
                return await metodo(self, *args, **kwargs)
            return None
        return envoltura_async

    @functools.wraps(metodo)
    def envoltura(self, *args, **kwargs):
        if app_de(self).puede_editar():
            return metodo(self, *args, **kwargs)
        return None
    return envoltura


def tarea(corrutina, *args):
    """Manejador que espera una función asíncrona (selector de archivos y otros servicios)."""
    async def manejador(_=None):
        await corrutina(*args)
    return manejador


def actualizar(*controles):
    """`update()` que ignora controles que todavía no están en pantalla."""
    for control in controles:
        try:
            control.update()
        except (RuntimeError, AssertionError, AttributeError):
            pass


# ── Componentes ──

def texto_titulo(texto, tam=24):
    return ft.Text(texto, size=tam, weight=ft.FontWeight.W_800)


def etiqueta(texto, color=ft.Colors.ON_SURFACE_VARIANT):
    return ft.Text(texto.upper(), size=11, weight=ft.FontWeight.W_700, color=color)


def insignia(texto, fondo=ft.Colors.SURFACE_CONTAINER_HIGHEST, color=ft.Colors.ON_SURFACE, icono=None, tam=11):
    contenido = ft.Text(texto, size=tam, weight=ft.FontWeight.W_700, color=color, no_wrap=True)
    if icono:
        contenido = ft.Row([ft.Icon(icono, size=tam + 1, color=color), contenido], spacing=3, tight=True)
    return ft.Container(content=contenido, bgcolor=fondo, border_radius=7,
                        padding=ft.Padding.symmetric(horizontal=7, vertical=2))


def insignia_color(texto, color, icono=None):
    return insignia(texto, ft.Colors.with_opacity(0.16, color), color, icono)


def tarjeta(contenido, on_click=None, padding=16, radio=RADIO, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            borde=True, expand=None):
    return ft.Container(
        content=contenido, padding=padding, border_radius=radio, bgcolor=bgcolor, expand=expand,
        ink=on_click is not None, on_click=on_click,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT) if borde else None,
    )


def icono_degradado(icono, colores, tam=40, radio=None, tam_icono=None):
    """Ícono blanco sobre un círculo (o cuadrado redondeado) con degradado."""
    return ft.Container(
        width=tam, height=tam, border_radius=radio if radio is not None else tam / 2,
        gradient=degradado(colores), alignment=ft.Alignment.CENTER,
        content=ft.Icon(icono, color=ft.Colors.WHITE, size=tam_icono or tam * 0.5),
    )


def boton_principal(texto, icono=None, on_click=None, colores=DEGRADADO_MARCA, alto=46, tam_texto=15,
                    expand=None, tooltip=None):
    """Botón grande con degradado (la acción principal de cada pantalla)."""
    contenido = ft.Row(
        ([ft.Icon(icono, color=ft.Colors.WHITE, size=tam_texto + 5)] if icono else [])
        + [ft.Text(texto, color=ft.Colors.WHITE, size=tam_texto, weight=ft.FontWeight.W_800)],
        alignment=ft.MainAxisAlignment.CENTER, spacing=8, tight=True,
    )
    return ft.Container(
        content=contenido, height=alto, border_radius=alto / 2, gradient=degradado(colores), expand=expand,
        alignment=ft.Alignment.CENTER, ink=True, on_click=on_click, tooltip=tooltip,
        padding=ft.Padding.symmetric(horizontal=20),
        shadow=ft.BoxShadow(blur_radius=18, spread_radius=-6, color=ft.Colors.with_opacity(0.45, colores[0]),
                            offset=ft.Offset(0, 5)),
    )


def chip_opcion(texto, seleccionado, on_click, icono=None, color=None):
    """Píldora seleccionable (filtros, bancos)."""
    fondo = ft.Colors.PRIMARY if seleccionado else ft.Colors.SURFACE_CONTAINER_HIGH
    tinta = ft.Colors.ON_PRIMARY if seleccionado else ft.Colors.ON_SURFACE
    controles = []
    if color:
        controles.append(ft.Container(width=9, height=9, border_radius=5, bgcolor=color))
    if icono:
        controles.append(ft.Icon(icono, size=16, color=tinta if seleccionado else ft.Colors.ON_SURFACE_VARIANT))
    controles.append(ft.Text(texto, size=13, weight=ft.FontWeight.W_600, color=tinta, no_wrap=True))
    return ft.Container(
        content=ft.Row(controles, tight=True, spacing=6),
        padding=ft.Padding.symmetric(horizontal=14, vertical=8), border_radius=20, bgcolor=fondo,
        ink=True, on_click=on_click, animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT),
    )


def estado_vacio(icono, titulo, texto, boton=None, colores=DEGRADADO_MARCA, tam=80):
    controles = [
        icono_degradado(icono, colores, tam=tam, radio=tam * 0.33, tam_icono=tam * 0.48),
        ft.Text(titulo, size=19, weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
        ft.Text(texto, size=14, color=ft.Colors.ON_SURFACE_VARIANT, text_align=ft.TextAlign.CENTER, width=460),
    ]
    if boton:
        controles.append(ft.Container(content=boton, padding=ft.Padding.only(top=8)))
    return ft.Container(
        content=ft.Column(controles, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
        padding=ft.Padding.symmetric(horizontal=28, vertical=36), alignment=ft.Alignment.CENTER,
    )


def fila_dato(etiqueta_, valor, ancho=120):
    return ft.Row([
        ft.Text(etiqueta_, size=13, color=ft.Colors.ON_SURFACE_VARIANT, width=ancho),
        ft.Text(valor, size=13, weight=ft.FontWeight.W_600, expand=True, selectable=True),
    ], vertical_alignment=ft.CrossAxisAlignment.START)


def barra_progreso(valor=0, color=ft.Colors.PRIMARY, alto=6, fondo=ft.Colors.SURFACE_CONTAINER_HIGHEST):
    return ft.ProgressBar(value=valor, bar_height=alto, border_radius=alto, color=color, bgcolor=fondo)


def tecla(texto, tam=11, oscuro=False):
    """Etiqueta con forma de tecla («Q», «F1», «Espacio»)."""
    return ft.Container(
        content=ft.Text(texto, size=tam, weight=ft.FontWeight.W_800,
                        color=ft.Colors.WHITE if oscuro else ft.Colors.ON_SURFACE, no_wrap=True),
        padding=ft.Padding.symmetric(horizontal=6, vertical=1), border_radius=6,
        bgcolor=ft.Colors.with_opacity(0.28, ft.Colors.BLACK) if oscuro else ft.Colors.SURFACE_CONTAINER_HIGHEST,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.35, ft.Colors.WHITE) if oscuro else ft.Colors.OUTLINE),
    )


def grupo_ajustes(titulo, filas):
    """Sección de ajustes: título y una tarjeta con filas."""
    return ft.Column([
        ft.Container(etiqueta(titulo), padding=ft.Padding.only(left=4, top=6)),
        ft.Container(content=ft.Column(filas, spacing=0), border_radius=RADIO,
                     bgcolor=ft.Colors.SURFACE_CONTAINER_LOW, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                     clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
    ], spacing=8)


def fila_ajuste(icono, titulo, descripcion=None, control=None, colores=DEGRADADO_MARCA, abajo=False):
    """Fila de ajuste. `abajo=True` pone el control debajo del texto (selectores anchos)."""
    textos = ft.Column([ft.Text(titulo, weight=ft.FontWeight.W_600)], spacing=2, expand=True)
    if descripcion:
        textos.controls.append(ft.Text(descripcion, size=12, color=ft.Colors.ON_SURFACE_VARIANT))
    fila = ft.Row([icono_degradado(icono, colores, tam=34, radio=10, tam_icono=18), textos], spacing=14,
                  vertical_alignment=ft.CrossAxisAlignment.CENTER)
    if control is not None and not abajo:
        fila.controls.append(control)
    contenido = ft.Column([fila], spacing=10)
    if control is not None and abajo:
        contenido.controls.append(ft.Container(control, padding=ft.Padding.only(left=48)))
    return ft.Container(content=contenido, padding=ft.Padding.symmetric(horizontal=16, vertical=12))
