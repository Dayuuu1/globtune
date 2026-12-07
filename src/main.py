"""Punto de entrada de GlobTune para escritorio (Flet)."""

import flet as ft

from escritorio.app import AppEscritorio


async def main(page: ft.Page):
    app = AppEscritorio(page)
    page.data = app  # mantiene vivos los servicios
    await app.iniciar()


ft.run(main, assets_dir="assets")
