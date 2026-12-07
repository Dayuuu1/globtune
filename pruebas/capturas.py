"""Capturas de pantalla reales de GlobTune y prueba de extremo a extremo de la interfaz.

    .venv\\Scripts\\python.exe pruebas\\capturas.py [pantalla ...]

Prepara una carpeta de datos temporal con la demostración, abre la app en modo web (sin
tarjeta de sonido: el mezclador corre en silencio) y la fotografía con Microsoft Edge a
1440×900. Si una pantalla lanza un error de Python, queda en pruebas/capturas/<pantalla>.log
y el script termina con código 1. Necesita flet-web y playwright en el .venv.
"""

import asyncio
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, "src")
SALIDA = os.path.join(RAIZ, "pruebas", "capturas")
VENTANA = {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1}
# pantalla → (segundos de espera, teclas que se aprietan antes de la foto)
PANTALLAS = {
    "inicio": (7, []),
    "bienvenida": (7, []),
    "bienvenida_pasos": (7, []),
    "nuevo": (7, []),
    "ayuda": (6, []),
    "escenario": (7, []),
    "teclado": (1, ["m", "a", "q"]),
    "edicion": (6, []),
    "editor": (7, []),
    "secuencia": (7, []),
    "sonidos": (6, []),
    "ajustes": (6, []),
    "concurso": (6, []),
    "claro": (7, []),
    "cue": (6, []),
    "banco": (6, []),
    "revision": (8, []),
    "bloqueado": (6, []),
    "registro": (7, []),
    "deshacer": (6, []),
    "musica": (7, []),
    "igualar": (12, []),
    "remoto": (7, []),
    "celular": (6, []),
    "hora": (6, []),
    "faders": (7, []),
    "salida_pad": (7, []),
    "licencias": (6, []),
    "inicio_claro": (7, []),
}
# Pantallas que se fotografían donde arranca la app (Inicio); el resto, desde el Escenario.
EN_INICIO = {"inicio", "bienvenida", "bienvenida_pasos", "inicio_claro"}
PIN_PRUEBA = "2468"
CELULAR = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def preparar(datos):
    os.environ["APPDATA"] = datos
    os.environ["GLOBTUNE_DOCUMENTOS"] = os.path.join(datos, "Documentos")
    sys.path.insert(0, SRC)
    from globtune import config, demo
    from globtune.espectaculo import Espectaculo
    ruta = demo.crear()
    # Dos espectáculos más para que Inicio muestre una biblioteca: uno armado y otro recién creado.
    sonidos = [s for _, s in Espectaculo.cargar(ruta).sonidos()]
    graduacion = Espectaculo.nuevo("Graduación 2026")
    graduacion.configurar_banco(0, nombre="Ceremonia", columnas=5, filas=3)
    for i, sonido in enumerate(sonidos[:11]):
        graduacion.agregar_sonido(0, sonido["archivo"], i, nombre=sonido["nombre"], color=sonido["color"])
    graduacion.guardar()
    concurso = Espectaculo.nuevo("Concurso de talentos")
    config.Ajustes().actualizar(ultimo_espectaculo=ruta, recientes=[ruta, graduacion.ruta, concurso.ruta],
                                tema="Dark", modo_edicion=False)


def servidor(pantalla, puerto, datos):
    os.environ["APPDATA"] = datos
    os.environ["GLOBTUNE_DOCUMENTOS"] = os.path.join(datos, "Documentos")
    os.environ["GLOBTUNE_SIN_AUDIO"] = "1"
    os.environ["FLET_FORCE_WEB_SERVER"] = "1"  # servidor web sin abrir ningún navegador
    sys.path.insert(0, SRC)
    import flet as ft

    from escritorio.app import AppEscritorio
    from globtune import config

    # Cada pantalla empieza con la demostración abierta (la pantalla «nuevo» crea y abre otro espectáculo).
    config.Ajustes().actualizar(tema="Light" if pantalla in ("claro", "inicio_claro") else "Dark",
                                ultimo_espectaculo=config.DEMO_ESPECTACULO, bienvenida_vista=pantalla != "bienvenida",
                                modo_edicion=pantalla == "edicion", bloqueado=False, pin_bloqueo="",
                                remoto=pantalla in ("remoto", "celular"), remoto_pin=PIN_PRUEBA,
                                pares_salida=2 if pantalla in ("faders", "salida_pad") else 1,
                                panel_bancos=pantalla == "faders")

    async def main(page: ft.Page):
        app = AppEscritorio(page)
        page.data = app
        await app.iniciar()
        if pantalla not in EN_INICIO:
            app.ir_a("escenario")
        esp = app.espectaculo
        nombres = {s["nombre"]: s for _, s in esp.sonidos()}

        def disparar(*lista):
            for nombre in lista:
                app.disparar(nombres[nombre])

        if pantalla in ("escenario", "claro"):
            disparar("Música de fondo", "Campana de anuncio", "Aplausos", "Suspenso")
            await asyncio.sleep(1.2)
            app.reproductor.voces_de(nombres["Suspenso"]["id"])[0].pausar()
        elif pantalla == "editor":
            app.escenario.editar(nombres["Campana de anuncio"]["id"])
        elif pantalla == "secuencia":
            app.ir_a("secuencia")
            app.go()
            await asyncio.sleep(0.6)
            app.go()
        elif pantalla == "sonidos":
            disparar("Música de fondo")
            app.ir_a("sonidos")
        elif pantalla in ("ajustes", "ayuda"):
            app.ir_a(pantalla)
        elif pantalla == "bienvenida_pasos":
            app.mostrar_bienvenida()._ir(2)
        elif pantalla == "nuevo":
            app.nuevo_espectaculo("Fiesta de fin de año")
        elif pantalla == "concurso":
            app.escenario.ir_banco(1)
            disparar("Respuesta correcta", "Cuenta regresiva")
        elif pantalla == "cue":
            app.ir_a("secuencia")
            app.paginas["secuencia"]._editar(esp.secuencia[3]["id"])
        elif pantalla == "banco":
            app.escenario._configurar_banco(0)
        elif pantalla == "revision":
            app.revisar()
        elif pantalla == "bloqueado":
            disparar("Música de fondo")
            app.bloquear("1234")
            app.ir_a("ajustes")  # no debe entrar: el show está bloqueado
            app.escenario.editar(nombres["Aplausos"]["id"])  # tampoco abre el editor
        elif pantalla == "registro":
            for nombre in ("Aplausos", "Campana de anuncio", "Fanfarria"):
                app.disparar(nombres[nombre], "Tecla de prueba")
            app.go()
            app.detener_todo()
            await asyncio.sleep(0.5)
            app.ver_registro()
        elif pantalla == "deshacer":
            app.escenario.quitar(nombres["Platillo"]["id"])  # abre la confirmación
            await asyncio.sleep(0.5)
            app.cerrar_dialogo()
            app.espectaculo.quitar_sonido(nombres["Platillo"]["id"])
            app.cambio(que="Quitar «Platillo»")
            app.espectaculo.quitar_sonido(nombres["Fanfarria"]["id"])
            app.cambio(que="Quitar «Fanfarria»")
            await asyncio.sleep(0.5)
            app.deshacer()  # vuelve la Fanfarria; el Platillo sigue quitado
        elif pantalla == "musica":
            app.ir_a("musica")
            lista = esp.listas[0]
            app.musica_reproducir(lista["id"], lista["pistas"][1]["id"])
            await asyncio.sleep(2.5)
            disparar("Campana de anuncio")  # la música baja sola mientras suena el anuncio
        elif pantalla == "igualar":
            app.ir_a("sonidos")
            app.paginas["sonidos"]._igualar()
        elif pantalla == "hora":
            import datetime
            dentro = (datetime.datetime.now() + datetime.timedelta(minutes=12)).strftime("%H:%M")
            esp.actualizar_cue(esp.secuencia[0]["id"], continuar="hora", hora=dentro)
            app.cambio(que="Editar cue")
            app.ir_a("secuencia")
            app.paginas["secuencia"]._editar(esp.secuencia[0]["id"])
        elif pantalla == "faders":
            esp.actualizar_sonido(nombres["Grillos (silencio incómodo)"]["id"], salida=1)
            esp.volumen_banco(1, -6.0)
            app.cambio(que="Salidas")
            disparar("Música de fondo", "Aplausos")
        elif pantalla == "salida_pad":
            esp.actualizar_sonido(nombres["Campana de anuncio"]["id"], salida=1)
            app.escenario.editar(nombres["Campana de anuncio"]["id"])
        elif pantalla == "licencias":
            app.ir_a("ayuda")
            app.paginas["ayuda"]._licencias()
        elif pantalla == "remoto":
            app.ir_a("ajustes")
            await asyncio.sleep(1.0)
            await app.paginas["ajustes"].control.content.scroll_to(offset=1480)
        elif pantalla == "celular":
            app.musica_reproducir(esp.listas[0]["id"])
            disparar("Aplausos", "Suspenso")
            app.go()

    ft.run(main, port=puerto, view=None, assets_dir=os.path.join(SRC, "assets"), no_cdn=True)


def fotografiar(pantallas):
    from playwright.sync_api import sync_playwright

    os.makedirs(SALIDA, exist_ok=True)
    datos = tempfile.mkdtemp(prefix="globtune_capturas_")
    print("Preparando la demostración…")
    preparar(datos)
    errores = []
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel="msedge", headless=True)
        for pantalla in pantallas:
            espera, teclas = PANTALLAS[pantalla]
            puerto = puerto_libre()
            registro = os.path.join(SALIDA, f"{pantalla}.log")
            with open(registro, "w", encoding="utf-8") as log:
                proceso = subprocess.Popen([sys.executable, __file__, "--servidor", pantalla, str(puerto), datos],
                                           stdout=log, stderr=subprocess.STDOUT, cwd=RAIZ,
                                           env={**os.environ, "PYTHONUTF8": "1"})
                try:
                    for _ in range(80):
                        try:
                            socket.create_connection(("127.0.0.1", puerto), timeout=1).close()
                            break
                        except OSError:
                            time.sleep(0.5)
                    contexto = navegador.new_context(**VENTANA, color_scheme="dark")
                    pagina = contexto.new_page()
                    pagina.goto(f"http://127.0.0.1:{puerto}", wait_until="load", timeout=60000)
                    if teclas:
                        pagina.wait_for_timeout(5000)
                        pagina.mouse.click(700, 450)  # foco en la app (sobre un pad: también dispara uno)
                        for tecla in teclas:
                            pagina.keyboard.press(tecla)
                            pagina.wait_for_timeout(250)
                        pagina.wait_for_timeout(1200)
                    pagina.wait_for_timeout(espera * 1000)
                    destino = os.path.join(SALIDA, f"{pantalla}.png")
                    if pantalla == "celular":  # la página que ve el celular, servida por la app
                        movil = navegador.new_context(**CELULAR, color_scheme="dark")
                        pagina = movil.new_page()
                        pagina.goto(f"http://127.0.0.1:8765/#pin={PIN_PRUEBA}", wait_until="load", timeout=30000)
                        pagina.wait_for_timeout(2500)
                        pagina.get_by_text("Fanfarria", exact=True).click()  # de punta a punta: suena en la app
                        pagina.wait_for_timeout(1200)
                        if "sonando" not in (pagina.locator(".pad", has_text="Fanfarria").get_attribute("class") or ""):
                            raise RuntimeError("El toque en el celular no disparó «Fanfarria»")
                        pagina.screenshot(path=destino)
                        movil.close()
                    else:
                        pagina.screenshot(path=destino)
                    contexto.close()
                    print(f"  {os.path.relpath(destino, RAIZ)}")
                finally:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proceso.pid)], capture_output=True)
                    proceso.wait(timeout=20)
            with open(registro, encoding="utf-8", errors="replace") as log:
                texto = log.read()
            # Solo cuentan los errores del código de GlobTune y de la preparación de cada pantalla (al cerrar el
            # navegador el servidor web siempre se queja de la conexión cortada).
            propios = [b for b in texto.split("Traceback")[1:]
                       if "src\\escritorio" in b or "src\\globtune" in b or "pruebas\\capturas.py" in b]
            if propios:
                errores.append(pantalla)
                print(f"  ⚠ {pantalla}: hubo errores, revisa {os.path.relpath(registro, RAIZ)}")
            else:
                try:
                    os.remove(registro)
                except OSError:
                    pass
        navegador.close()
    shutil.rmtree(datos, ignore_errors=True)
    return errores


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--servidor":
        servidor(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    else:
        elegidas = [a for a in sys.argv[1:] if a in PANTALLAS] or list(PANTALLAS)
        sys.exit(1 if fotografiar(elegidas) else 0)
