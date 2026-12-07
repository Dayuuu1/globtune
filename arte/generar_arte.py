"""Genera los íconos de GlobTune a partir de arte/logo.svg.

    .venv\\Scripts\\python.exe arte\\generar_arte.py

El SVG se dibuja con Microsoft Edge sin ventana (respeta degradados, sombras y
transparencia) y se guarda en:
- src/assets/icon.png (1024 px): ícono de la ventana y del ejecutable (flet build lo convierte).
- src/assets/icon.ico (16 a 256 px): ícono de la ventana al probar con `flet run`.
- arte/vista_previa/logo.png: para revisar el resultado.
"""

import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTE = os.path.join(RAIZ, "arte")
ASSETS = os.path.join(RAIZ, "src", "assets")
EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]


def navegador():
    for ruta in EDGE:
        if os.path.isfile(ruta):
            return ruta
    sys.exit("No se encontró Microsoft Edge para dibujar el SVG.")


def capturar(svg, destino, lado):
    """Dibuja el SVG en una ventana invisible de lado×lado y guarda la captura con transparencia."""
    html = (f"<!doctype html><html><head><meta charset='utf-8'><style>html,body{{margin:0;background:transparent}}"
            f"svg{{display:block;width:{lado}px;height:{lado}px}}</style></head><body>{svg}</body></html>")
    with tempfile.TemporaryDirectory() as carpeta:
        pagina = os.path.join(carpeta, "pagina.html")
        with open(pagina, "w", encoding="utf-8") as f:
            f.write(html)
        subprocess.run([navegador(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        f"--user-data-dir={os.path.join(carpeta, 'perfil')}", "--default-background-color=00000000",
                        "--force-device-scale-factor=1", f"--window-size={lado},{lado}", f"--screenshot={destino}",
                        "file:///" + pagina.replace("\\", "/")], check=True, capture_output=True, timeout=60)
    print(f"  {os.path.relpath(destino, RAIZ)} ({lado}×{lado})")


def main():
    from PIL import Image

    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(os.path.join(ARTE, "vista_previa"), exist_ok=True)
    with open(os.path.join(ARTE, "logo.svg"), encoding="utf-8") as f:
        logo = f.read()
    icono = os.path.join(ASSETS, "icon.png")
    capturar(logo, icono, 1024)
    capturar(logo, os.path.join(ARTE, "vista_previa", "logo.png"), 512)
    imagen = Image.open(icono).convert("RGBA")
    destino_ico = os.path.join(ASSETS, "icon.ico")
    imagen.save(destino_ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"  {os.path.relpath(destino_ico, RAIZ)} (16 a 256 px)")


if __name__ == "__main__":
    main()
