"""Animaciones de la interfaz.

Casi todo usa animaciones implícitas de Flutter (animate_scale, animate_opacity…): Python
solo fija el valor final y Flutter interpola a 60/120 fps.
"""

import asyncio

import flet as ft

SUAVE = ft.AnimationCurve.EASE_IN_OUT
SALIDA = ft.AnimationCurve.EASE_OUT


def _visible(control):
    try:
        return control.page is not None and control.visible
    except (RuntimeError, AttributeError):
        return False


def _actualizar(control):
    try:
        control.update()
    except (RuntimeError, AssertionError, AttributeError):
        pass


class Ondas:
    """Círculos que se expanden desde el centro (pantalla de arranque)."""

    def __init__(self, color, tam=160, cantidad=3, centro=None):
        self.activas = False
        self.ondas = [ft.Container(width=tam, height=tam, border_radius=tam / 2, border=ft.Border.all(2, color),
                                   scale=0.2, opacity=0.0) for _ in range(cantidad)]
        apilado = list(self.ondas)
        if centro is not None:
            apilado.append(ft.Container(content=centro, width=tam, height=tam, alignment=ft.Alignment.CENTER))
        self.control = ft.Stack(apilado, width=tam, height=tam, alignment=ft.Alignment.CENTER)

    def iniciar(self, page):
        if not self.activas:
            self.activas = True
            page.run_task(self._ciclo)

    def detener(self):
        self.activas = False

    async def _ciclo(self):
        while self.activas and _visible(self.control):
            for onda in self.ondas:
                if not self.activas:
                    break
                onda.animate_scale = None
                onda.animate_opacity = None
                onda.scale, onda.opacity = 0.2, 0.9
                _actualizar(onda)
                await asyncio.sleep(0.05)
                onda.animate_scale = ft.Animation(1300, SALIDA)
                onda.animate_opacity = ft.Animation(1300, SALIDA)
                onda.scale, onda.opacity = 1.0, 0.0
                _actualizar(onda)
                await asyncio.sleep(0.35)


def preparar_entrada(control, desplazamiento=0.06, duracion=380):
    """Deja un control listo para entrar con `entrar()` (aparece y sube suavemente)."""
    control.opacity = 0
    control.offset = ft.Offset(0, desplazamiento)
    control.animate_opacity = ft.Animation(duracion, SALIDA)
    control.animate_offset = ft.Animation(duracion, ft.AnimationCurve.EASE_OUT_CUBIC)
    return control


async def entrar(controles, retardo=0.05):
    for control in controles:
        control.opacity = 1
        control.offset = ft.Offset(0, 0)
        _actualizar(control)
        await asyncio.sleep(retardo)


async def destello(control, escala=0.94):
    """Hundimiento corto al disparar un pad (respuesta visual inmediata)."""
    control.scale = escala
    _actualizar(control)
    await asyncio.sleep(0.09)
    control.scale = 1.0
    _actualizar(control)
