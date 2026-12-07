"""Aplicación de escritorio de GlobTune: ventana, navegación, espectáculo abierto, teclado y bucle en vivo."""

import asyncio
import os
import threading
import time
import traceback

import flet as ft

from globtune import config, demo, midi
from globtune.analisis import ArchivoNoValido
from globtune.atajos import Antirrebote, AtajosGlobales, desde_evento, visible
from globtune.espectaculo import COLORES as COLORES_PADS
from globtune.espectaculo import Espectaculo, EspectaculoNoValido
from globtune.historial import Historial
from globtune.midi import ControlMidi
from globtune.musica import ListaMusica
from globtune.registro import Registro
from globtune.remoto import ServidorRemoto, nuevo_pin
from globtune.reproductor import Reproductor
from globtune.secuencia import Secuencia
from globtune.utils import huella_pin, mostrar_en_carpeta, nombre_seguro, plural, recortar

from .animaciones import Ondas
from .estilo import DEGRADADO_MARCA, DEGRADADO_PANICO, actualizar, color_pad, degradado, editable, tema

TEMAS = {"System": ft.ThemeMode.SYSTEM, "Light": ft.ThemeMode.LIGHT, "Dark": ft.ThemeMode.DARK}
PAGINAS = ["inicio", "escenario", "secuencia", "musica", "sonidos", "ajustes", "ayuda"]
PAGINAS_BLOQUEADAS = {"inicio", "ajustes"}   # con el show bloqueado no se entra
INTERVALO = 1 / 15          # refresco de lo que suena (pads, panel, vúmetros)
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


class Intro:
    """Pantalla de arranque: el logo aparece entre ondas de luz y se desvanece."""

    def __init__(self):
        self.logo = ft.Container(
            content=ft.Image(src="icon.png", width=104, height=104, border_radius=30),
            scale=0.5, animate_scale=ft.Animation(650, ft.AnimationCurve.EASE_OUT_BACK), border_radius=30,
            shadow=ft.BoxShadow(blur_radius=40, spread_radius=-8, color=ft.Colors.with_opacity(0.5, ft.Colors.BLACK)),
        )
        self.ondas = Ondas(ft.Colors.with_opacity(0.8, ft.Colors.WHITE), tam=280, centro=self.logo)
        self.textos = ft.Column([
            ft.Text(config.APP_NOMBRE, size=40, weight=ft.FontWeight.W_900, color=ft.Colors.WHITE),
            ft.Text(config.LEMA, size=15, color=ft.Colors.with_opacity(0.85, ft.Colors.WHITE)),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4,
            opacity=0, animate_opacity=ft.Animation(450, ft.AnimationCurve.EASE_OUT))
        self.control = ft.Container(
            gradient=degradado(DEGRADADO_MARCA), expand=True, alignment=ft.Alignment.CENTER,
            opacity=1, animate_opacity=ft.Animation(350, ft.AnimationCurve.EASE_IN_OUT),
            content=ft.Column([self.ondas.control, self.textos], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                              alignment=ft.MainAxisAlignment.CENTER, spacing=6),
        )

    async def reproducir(self, page, esperar=None):
        """Anima el logo; si hay `esperar` (una tarea), no se va hasta que termine."""
        self.ondas.iniciar(page)
        await asyncio.sleep(0.06)
        self.logo.scale = 1.0
        self.logo.update()
        await asyncio.sleep(0.3)
        self.textos.opacity = 1
        self.textos.update()
        await asyncio.sleep(0.75)
        if esperar is not None:
            try:
                await esperar
            except Exception:
                traceback.print_exc()  # la app sigue: se ve Inicio aunque no se haya podido abrir nada
        self.control.opacity = 0
        self.control.update()
        await asyncio.sleep(0.36)
        self.ondas.detener()
        self.control.visible = False
        self.control.update()


class AppEscritorio:
    def __init__(self, page: ft.Page):
        from .escenario import PaginaEscenario
        from .pagina_ajustes import PaginaAjustes
        from .pagina_ayuda import PaginaAyuda
        from .pagina_inicio import PaginaInicio
        from .pagina_musica import PaginaMusica
        from .pagina_secuencia import PaginaSecuencia
        from .pagina_sonidos import PaginaSonidos
        from .panel_vivo import BarraEstado, PanelVivo

        self.page = page
        os.makedirs(config.DATOS_DIR, exist_ok=True)
        self.ajustes = config.Ajustes()
        self.reproductor = Reproductor(self.ajustes)
        self.secuencia = Secuencia(self.reproductor)
        self.musica = ListaMusica(self.reproductor)
        self.musica.al_cambiar = self._musica_cambio
        self.secuencia.musica = self.musica
        self.espectaculo = None
        self.duraciones = {}          # id de sonido → duración con recorte (None si el archivo no se lee)
        self.bloqueado = bool(self.ajustes["bloqueado"])
        self.modo_edicion = bool(self.ajustes["modo_edicion"]) and not self.bloqueado
        self.historial = Historial()
        self.registro = Registro(activo=bool(self.ajustes["registro"]))
        self.captura = None           # el editor espera una tecla para asignarla
        self.captura_midi = None      # el editor o los ajustes esperan un mensaje MIDI para asignarlo
        self.midi = ControlMidi(self._midi_desde_hilo)
        self.remoto = ServidorRemoto(self._remoto_desde_hilo)
        self._version_remota = None
        self._numero_remoto = 0
        self.pagina_actual = "inicio"
        self._campo_con_foco = None
        self._oyentes = {"espectaculo": [], "cambios": [], "duraciones": [], "secuencia": [], "modo": [], "midi": [],
                         "remoto": []}
        self._antirrebote = Antirrebote()
        self.globales = AtajosGlobales(self._atajo_global)
        self._version_guardada = None
        self._guardado_programado = False
        self.estado_guardado = "guardado"
        self._cerrando = False

        # Servicios de Flet (se registran solos en la página; hay que guardarlos).
        self.selector = ft.FilePicker()
        self.navegador = ft.UrlLauncher()
        self.portapapeles = ft.Clipboard()

        page.title = config.APP_NOMBRE
        page.theme = tema()
        page.dark_theme = tema(oscuro=True)
        page.theme_mode = TEMAS.get(self.ajustes["tema"], ft.ThemeMode.DARK)
        page.padding = 0
        page.spacing = 0
        page.on_keyboard_event = self._teclado
        ventana = self.ajustes["ventana"] or {}
        page.window.min_width = 1120
        page.window.min_height = 700
        page.window.width = ventana.get("ancho", 1440)
        page.window.height = ventana.get("alto", 900)
        page.window.maximized = bool(ventana.get("maximizada"))
        page.window.prevent_close = True
        page.window.on_event = self._evento_ventana
        icono = os.path.join(ASSETS, "icon.ico")
        if os.path.isfile(icono):
            page.window.icon = icono

        self.escenario = PaginaEscenario(self)
        self.paginas = {
            "inicio": PaginaInicio(self),
            "escenario": self.escenario,
            "secuencia": PaginaSecuencia(self),
            "musica": PaginaMusica(self),
            "sonidos": PaginaSonidos(self),
            "ajustes": PaginaAjustes(self),
            "ayuda": PaginaAyuda(self),
        }
        self.panel = PanelVivo(self)
        self.suscribir("cambios", self._sincronizar_musica)
        self.barra = BarraEstado(self)

        self.rail = ft.NavigationRail(
            selected_index=0, label_type=ft.NavigationRailLabelType.ALL, min_width=86, group_alignment=-0.85,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST, on_change=self._navegar,
            leading=ft.Container(
                content=ft.Image(src="icon.png", width=44, height=44, border_radius=13),
                padding=ft.Padding.only(top=14, bottom=10),
                shadow=ft.BoxShadow(blur_radius=18, spread_radius=-6, color=ft.Colors.with_opacity(0.6, "#7C3AED")),
            ),
            destinations=[
                ft.NavigationRailDestination(icon=ft.Icons.HOME_OUTLINED, selected_icon=ft.Icons.HOME_ROUNDED,
                                             label="Inicio"),
                ft.NavigationRailDestination(icon=ft.Icons.GRID_VIEW_OUTLINED, selected_icon=ft.Icons.GRID_VIEW_ROUNDED,
                                             label="Escenario"),
                ft.NavigationRailDestination(icon=ft.Icons.FORMAT_LIST_NUMBERED, selected_icon=ft.Icons.PLAYLIST_PLAY,
                                             label="Secuencia"),
                ft.NavigationRailDestination(icon=ft.Icons.QUEUE_MUSIC_OUTLINED, selected_icon=ft.Icons.QUEUE_MUSIC,
                                             label="Música"),
                ft.NavigationRailDestination(icon=ft.Icons.LIBRARY_MUSIC_OUTLINED,
                                             selected_icon=ft.Icons.LIBRARY_MUSIC, label="Sonidos"),
                ft.NavigationRailDestination(icon=ft.Icons.SETTINGS_OUTLINED, selected_icon=ft.Icons.SETTINGS,
                                             label="Ajustes"),
                ft.NavigationRailDestination(icon=ft.Icons.HELP_OUTLINE, selected_icon=ft.Icons.HELP,
                                             label="Ayuda"),
            ],
        )
        self.cuerpo = ft.AnimatedSwitcher(
            content=self.paginas["inicio"].control, expand=True, duration=220, reverse_duration=120,
            transition=ft.AnimatedSwitcherTransition.FADE, switch_in_curve=ft.AnimationCurve.EASE_OUT,
        )
        self.intro = Intro()
        page.add(ft.Stack([
            ft.Row([
                self.rail,
                ft.VerticalDivider(width=1, thickness=1, color=ft.Colors.OUTLINE_VARIANT),
                ft.Column([self.cuerpo, self.barra.control], expand=True, spacing=0),
                ft.VerticalDivider(width=1, thickness=1, color=ft.Colors.OUTLINE_VARIANT),
                self.panel.control,
            ], expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
            self.intro.control,
        ], expand=True))

    # ── Arranque ──

    async def iniciar(self):
        self.reproductor.iniciar()
        # El último espectáculo se abre mientras se ve el logo.
        await self.intro.reproducir(self.page, asyncio.ensure_future(self._abrir_inicial()))
        # Se empieza en Inicio con la biblioteca de espectáculos, salvo que se haya abierto un archivo con
        # doble clic o que el show haya quedado bloqueado (la PC se reinició en pleno evento).
        directo = bool(config.ARCHIVO_INICIAL) or self.bloqueado
        self.ir_a("escenario" if directo else "inicio")
        if not directo and not self.ajustes["bienvenida_vista"]:
            self.mostrar_bienvenida()
        if self.ajustes["atajos_globales"]:
            self.activar_atajos_globales(True, avisar=False)
        if self.ajustes["midi_entrada"]:
            self.usar_midi(self.ajustes["midi_entrada"], avisar=False)
        if self.ajustes["remoto"]:
            self.activar_remoto(True, avisar=False)
        error = self.reproductor.principal.error
        if error:
            self.aviso(error, "Ajustes", lambda: self.ir_a("ajustes"), duracion=8000)
        self.page.run_task(self._bucle)

    async def _abrir_inicial(self):
        candidatos = [config.ARCHIVO_INICIAL, self.ajustes["ultimo_espectaculo"]]
        for ruta in candidatos:
            if ruta and os.path.isfile(ruta):
                if ruta.lower().endswith(config.EXTENSION_PAQUETE):
                    self.importar_paquete(ruta)
                    return
                if self.abrir_espectaculo(ruta, avisar_error=ruta == config.ARCHIVO_INICIAL):
                    return
        # Primera vez (o el último espectáculo ya no está): la demostración.
        try:
            ruta = await asyncio.to_thread(demo.crear)
            self.abrir_espectaculo(ruta)
        except Exception as e:
            self.aviso(f"No se pudo preparar la demostración: {e}")
            self._usar(Espectaculo.nuevo("Mi primer espectáculo"))

    # ── Navegación ──

    async def _navegar(self, e):
        self.ir_a(PAGINAS[e.control.selected_index])

    def ir_a(self, nombre):
        if self.bloqueado and nombre in PAGINAS_BLOQUEADAS:
            self.rail.selected_index = PAGINAS.index(self.pagina_actual)
            actualizar(self.rail)
            self.puede_editar()
            return
        pagina = self.paginas[nombre]
        self.pagina_actual = nombre
        self.rail.selected_index = PAGINAS.index(nombre)
        self.cuerpo.content = pagina.control
        if hasattr(pagina, "al_mostrar"):
            pagina.al_mostrar()
        self.page.update()

    def suscribir(self, canal, funcion):
        self._oyentes[canal].append(funcion)

    def _avisar(self, canal, *args):
        for funcion in list(self._oyentes[canal]):
            try:
                funcion(*args)
            except Exception:
                traceback.print_exc()

    def visible(self, nombre):
        return self.pagina_actual == nombre

    # ── Espectáculo ──

    def abrir_espectaculo(self, ruta, avisar_error=True):
        try:
            espectaculo = Espectaculo.cargar(ruta)
        except (EspectaculoNoValido, OSError) as e:
            if avisar_error:
                self.aviso(f"No se pudo abrir «{os.path.basename(ruta)}»: {e}", duracion=6000)
            return False
        self._usar(espectaculo)
        return True

    def _usar(self, espectaculo):
        self.guardar_ahora()
        self.musica.detener(0.4)
        if self.reproductor.hay_sonando():
            self.reproductor.detener_todo(0.4)
        self.espectaculo = espectaculo
        self._version_guardada = espectaculo.version
        self.estado_guardado = "guardado"
        self.historial.usar(espectaculo)
        self.secuencia.usar(espectaculo)
        self.reproductor.usar_bancos(espectaculo.bancos)
        self.anotar("espectaculo", detalle=f"Abierto: {espectaculo.ruta}")
        self.ajustes.agregar_reciente(espectaculo.ruta)
        self.page.title = f"{espectaculo.nombre} — {config.APP_NOMBRE}"
        self.duraciones = {}
        self.calcular_duraciones()
        self.reproductor.precargar([s["archivo"] for _, s in espectaculo.sonidos()])
        self._avisar("espectaculo")
        actualizar(self.page)
        faltan = espectaculo.faltantes()
        if faltan:
            self.aviso(f"Faltan los archivos de {plural(len(faltan), 'sonido')}", "Buscarlos",
                       lambda: self.page.run_task(self.buscar_faltantes), duracion=8000)

    @editable
    def nuevo_espectaculo(self, nombre):
        try:
            espectaculo = Espectaculo.nuevo(nombre.strip() or "Espectáculo sin título")
        except OSError as e:
            self.aviso(f"No se pudo crear: {e}")
            return
        self._usar(espectaculo)
        self.ir_a("escenario")
        self.aviso(f"«{espectaculo.nombre}» está listo: agrégale tus audios", "Abrir su carpeta",
                   lambda: mostrar_en_carpeta(espectaculo.carpeta), duracion=6000)

    def cambio(self, sonidos=None, que=None):
        """Llamar después de modificar el espectáculo: guarda solo, anota el paso para deshacerlo y repinta.

        `que` describe el cambio («Quitar pad «Aplausos»») para el botón de deshacer.
        """
        if self.espectaculo is None:
            return
        self.espectaculo.cambio()
        self.historial.registrar(que)
        self._tras_cambio(sonidos)

    def _tras_cambio(self, sonidos=None):
        self.estado_guardado = "pendiente"
        self.reproductor.usar_bancos(self.espectaculo.bancos)
        if sonidos:
            self.calcular_duraciones(sonidos)
        if not self._guardado_programado:
            self._guardado_programado = True
            self.page.run_task(self._guardar_luego)
        self._avisar("cambios")

    async def _guardar_luego(self):
        await asyncio.sleep(0.8)
        self._guardado_programado = False
        self.guardar_ahora()

    def guardar_ahora(self):
        espectaculo = self.espectaculo
        if espectaculo is None or espectaculo.version == self._version_guardada:
            return True
        try:
            espectaculo.guardar()
        except OSError as e:
            self.estado_guardado = "error"
            self.aviso(f"No se pudo guardar el espectáculo: {e}", duracion=8000)
            return False
        self._version_guardada = espectaculo.version
        self.estado_guardado = "guardado"
        return True

    def calcular_duraciones(self, sonidos=None):
        """Duración de cada pad en segundo plano (abrir un MP3 largo puede tardar)."""
        espectaculo = self.espectaculo
        lista = list(sonidos) if sonidos else [s for _, s in espectaculo.sonidos()]

        def trabajo():
            resultado = {s["id"]: self.reproductor.duracion(s) for s in lista}
            self.despachar(self._duraciones_listas, espectaculo, resultado)

        threading.Thread(target=trabajo, daemon=True).start()

    def _duraciones_listas(self, espectaculo, resultado):
        if espectaculo is not self.espectaculo:
            return
        self.duraciones.update(resultado)
        self._avisar("duraciones")

    # ── Archivos ──

    async def elegir_audios(self, multiple=True):
        try:
            archivos = await self.selector.pick_files(
                dialog_title="Elige audios", file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=config.FORMATOS_AUDIO, allow_multiple=multiple)
        except Exception as e:
            self.aviso(f"No se pudo abrir el selector: {e}")
            return []
        return [a.path for a in archivos or [] if a.path]

    async def elegir_carpeta(self, titulo="Elige una carpeta"):
        try:
            return await self.selector.get_directory_path(dialog_title=titulo)
        except Exception as e:
            self.aviso(f"No se pudo abrir el selector: {e}")
            return None

    @staticmethod
    def audios_de_carpeta(carpeta, maximo=400):
        encontrados = []
        for raiz, carpetas, archivos in os.walk(carpeta):
            carpetas.sort()
            for nombre in sorted(archivos, key=str.lower):
                if nombre.lower().rsplit(".", 1)[-1] in config.FORMATOS_AUDIO:
                    encontrados.append(os.path.join(raiz, nombre))
                    if len(encontrados) >= maximo:
                        return encontrados
        return encontrados

    @editable
    def agregar_audios(self, rutas, banco=None, pos=None):
        """Crea un pad por archivo desde `pos`. Si el banco se llena, sigue en uno nuevo."""
        if not rutas or self.espectaculo is None:
            return []
        esp = self.espectaculo
        banco = self.escenario.banco if banco is None else banco
        aj = self.ajustes
        creados = []
        siguiente = pos or 0
        for i, ruta in enumerate(rutas):
            libre = esp.posicion_libre(banco, siguiente)
            if libre >= esp.capacidad(banco):
                datos = esp.bancos[banco]
                if datos["filas"] < 8:
                    esp.configurar_banco(banco, filas=datos["filas"] + 1)
                else:
                    banco = esp.agregar_banco()
                    libre = 0
            try:
                duracion = self.reproductor.info(ruta)["duracion"]
            except ArchivoNoValido as e:
                self.aviso(f"«{os.path.basename(ruta)}»: {e}")
                continue
            ajustes_pad = {"color": COLORES_PADS[(len(esp.bancos[banco]["sonidos"]) + i) % len(COLORES_PADS)],
                           "modo": aj["modo_defecto"], "fade_entrada": aj["fade_entrada_defecto"],
                           "fade_salida": aj["fade_salida_defecto"]}
            if duracion >= 45:  # canciones: se inician y detienen con el mismo pad, con fundido
                ajustes_pad.update(modo="alternar", fade_salida=max(1.5, aj["fade_salida_defecto"]))
            creados.append(esp.agregar_sonido(banco, ruta, libre, **ajustes_pad))
            siguiente = libre + 1
        if creados:
            self.cambio(creados, f"Agregar {plural(len(creados), 'sonido')}")
            self.reproductor.precargar([s["archivo"] for s in creados])
            self.escenario.ir_banco(banco, repintar=False)
            self.aviso(f"Se agregaron {plural(len(creados), 'sonido')}", duracion=2500)
        return creados

    @editable
    async def agregar_desde_selector(self, banco=None, pos=None):
        rutas = await self.elegir_audios()
        self.agregar_audios(rutas, banco, pos)

    @editable
    async def agregar_desde_carpeta(self):
        carpeta = await self.elegir_carpeta("Carpeta con audios")
        if not carpeta:
            return
        rutas = self.audios_de_carpeta(carpeta)
        if not rutas:
            self.aviso("Esa carpeta no tiene audios que GlobTune pueda leer")
            return
        nombre = os.path.basename(carpeta.rstrip("\\/")) or "Carpeta"
        banco = self.espectaculo.agregar_banco(recortar(nombre, 24))
        self.agregar_audios(rutas, banco, 0)

    @editable
    async def buscar_faltantes(self):
        if not self.espectaculo or not (self.espectaculo.faltantes() or self.espectaculo.pistas_faltantes()):
            self.aviso("No falta ningún archivo", duracion=2000)
            return
        carpeta = await self.elegir_carpeta("¿Dónde están los audios que faltan?")
        if not carpeta:
            return
        encontrados = await asyncio.to_thread(self.espectaculo.reubicar, carpeta)
        if encontrados:
            self.cambio([s for _, s in self.espectaculo.sonidos()], "Buscar archivos que faltan")
            self.reproductor.precargar([s["archivo"] for _, s in self.espectaculo.sonidos()])
        faltan = len(self.espectaculo.faltantes()) + len(self.espectaculo.pistas_faltantes())
        self.aviso(f"Se encontraron {plural(encontrados, 'archivo')}" + (f"; todavía faltan {faltan}" if faltan else ""),
                   duracion=5000)

    @editable
    async def elegir_espectaculo(self):
        try:
            archivos = await self.selector.pick_files(
                dialog_title="Abrir espectáculo", file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[config.EXTENSION[1:], config.EXTENSION_PAQUETE[1:]],
                initial_directory=config.ESPECTACULOS_DIR if os.path.isdir(config.ESPECTACULOS_DIR) else None)
        except Exception as e:
            self.aviso(f"No se pudo abrir el selector: {e}")
            return
        ruta = next((a.path for a in archivos or [] if a.path), None)
        if not ruta:
            return
        if ruta.lower().endswith(config.EXTENSION_PAQUETE):
            self.importar_paquete(ruta)
        elif self.abrir_espectaculo(ruta):
            self.ir_a("escenario")

    async def guardar_como(self):
        esp = self.espectaculo
        try:
            ruta = await self.selector.save_file(
                dialog_title="Guardar espectáculo como", file_name=nombre_seguro(esp.nombre) + config.EXTENSION,
                file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=[config.EXTENSION[1:]],
                initial_directory=esp.carpeta)
        except Exception as e:
            self.aviso(f"No se pudo abrir el selector: {e}")
            return
        if not ruta:
            return
        if not ruta.lower().endswith(config.EXTENSION):
            ruta += config.EXTENSION
        try:
            esp.guardar(ruta)
        except OSError as e:
            self.aviso(f"No se pudo guardar: {e}")
            return
        self._version_guardada = esp.version
        self.ajustes.agregar_reciente(ruta)
        self._avisar("espectaculo")
        self.aviso(f"Guardado en {ruta}", duracion=4000)

    async def exportar_paquete(self):
        esp = self.espectaculo
        try:
            ruta = await self.selector.save_file(
                dialog_title="Exportar paquete (espectáculo + audios)",
                file_name=nombre_seguro(esp.nombre) + config.EXTENSION_PAQUETE, file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[config.EXTENSION_PAQUETE[1:]])
        except Exception as e:
            self.aviso(f"No se pudo abrir el selector: {e}")
            return
        if not ruta:
            return
        if not ruta.lower().endswith(config.EXTENSION_PAQUETE):
            ruta += config.EXTENSION_PAQUETE
        self.guardar_ahora()
        progreso = self.mostrar_progreso("Exportando paquete…", esp.nombre)

        def trabajo():
            try:
                omitidos = esp.exportar_paquete(ruta, lambda a, b: self.despachar(progreso, a / max(1, b)))
                self.despachar(self._paquete_exportado, ruta, omitidos)
            except Exception as e:
                self.despachar(self._fallo_progreso, f"No se pudo exportar: {e}")

        threading.Thread(target=trabajo, daemon=True).start()

    def _paquete_exportado(self, ruta, omitidos):
        self.cerrar_dialogo()
        texto = f"Paquete listo: {os.path.basename(ruta)}"
        if omitidos:
            texto += f" (sin {plural(len(omitidos), 'audio')} que faltaba{'n' if len(omitidos) > 1 else ''})"
        self.aviso(texto, "Mostrar", lambda: mostrar_en_carpeta(ruta), duracion=7000)

    def importar_paquete(self, ruta):
        self.mostrar_progreso("Importando paquete…", os.path.basename(ruta), indeterminado=True)

        def trabajo():
            try:
                espectaculo = Espectaculo.importar_paquete(ruta)
                self.despachar(self._paquete_importado, espectaculo)
            except Exception as e:
                self.despachar(self._fallo_progreso, f"No se pudo importar: {e}")

        threading.Thread(target=trabajo, daemon=True).start()

    def _paquete_importado(self, espectaculo):
        self.cerrar_dialogo()
        self._usar(espectaculo)
        self.ir_a("escenario")
        self.aviso(f"Importado en {espectaculo.carpeta}", duracion=5000)

    def _fallo_progreso(self, texto):
        self.cerrar_dialogo()
        self.aviso(texto, duracion=7000)

    # ── En vivo ──

    def disparar(self, sonido, origen="Clic"):
        try:
            accion_, _ = self.reproductor.disparar(sonido)
        except ArchivoNoValido as e:
            self.aviso(f"«{sonido['nombre']}»: {e}", "Buscar", lambda: self.page.run_task(self.buscar_faltantes),
                       duracion=5000)
            self.anotar("disparo", sonido, origen, f"No sonó: {e}")
            return None
        self.escenario.destello(sonido["id"])
        evento = {"iniciado": "disparo", "reiniciado": "disparo"}.get(accion_, accion_)
        self.anotar(evento, sonido, origen, "Desde el principio" if accion_ == "reiniciado" else "")
        return accion_

    def anotar(self, evento, sonido=None, origen="", detalle=""):
        """Registro del evento (Documentos/GlobTune/Registros)."""
        try:
            self.registro.anotar(evento, sonido["nombre"] if sonido else "", sonido["archivo"] if sonido else "",
                                 origen, detalle, self.espectaculo.nombre if self.espectaculo else "")
        except Exception:
            traceback.print_exc()

    def _anotar_cue(self, cue, origen):
        if cue is None:
            return
        indice = next((i for i, c in enumerate(self.espectaculo.secuencia) if c["id"] == cue["id"]), 0)
        sonido = self.espectaculo.sonido(cue["sonido"]) if cue.get("sonido") else None
        partes = [f"Cue {indice + 1}"]
        if cue["tipo"] == "detener":
            partes.append(f"Detener «{sonido['nombre']}»" if sonido else "Detener")
        elif cue["tipo"] in ("detener_todo", "lista", "detener_lista"):
            partes.append(self.espectaculo.nombre_cue(cue))
        if cue["nota"]:
            partes.append(cue["nota"])
        self.anotar("cue", sonido if cue["tipo"] == "sonido" else None, origen, " · ".join(partes))

    def go(self, origen="GO"):
        if not self.espectaculo or not self.espectaculo.secuencia:
            self.aviso("La secuencia está vacía: agrega cues en «Secuencia»", "Ir", lambda: self.ir_a("secuencia"))
            return
        cue = self.secuencia.go()
        self._anotar_cue(cue, origen)
        if cue is None:
            self.aviso("Llegaste al final de la secuencia", "Volver al inicio", self.reiniciar_secuencia)
        if self.secuencia.error:
            self.aviso(self.secuencia.error, duracion=5000)
        self._avisar("secuencia")

    def reiniciar_secuencia(self):
        self.secuencia.reiniciar()
        self._avisar("secuencia")

    def detener_todo(self, fade=None):
        hubo = self.reproductor.hay_sonando()
        self.secuencia.espera = None
        self.reproductor.detener_todo(fade)
        self._avisar("secuencia")
        if hubo:
            self.anotar("detener_todo", detalle="Al instante" if fade == 0 else "Con fundido")

    def pausar_todo(self):
        pausado = self.reproductor.pausar_todo()
        self.anotar("pausa_general", detalle="Pausa" if pausado else "Reanudado")
        self.aviso("Todo en pausa: Ctrl+P o cualquier pad para seguir" if pausado else "Reanudado", duracion=2000)

    def volumen_general(self, fader):
        self.reproductor.volumen_general(fader)

    def volumen_banco(self, indice, db):
        """Fader de un banco soltado: queda guardado en el espectáculo (y se puede deshacer)."""
        if self.espectaculo is None or not 0 <= indice < len(self.espectaculo.bancos):
            return
        banco = self.espectaculo.volumen_banco(indice, db)
        self.cambio(que=f"Volumen del banco «{banco['nombre']}»")

    def alternar_edicion(self, valor=None):
        nuevo = (not self.modo_edicion) if valor is None else bool(valor)
        if nuevo and not self.puede_editar():
            self._avisar("modo")
            return
        self.modo_edicion = nuevo
        self.ajustes.actualizar(modo_edicion=self.modo_edicion)
        self._avisar("modo")
        actualizar(self.page)

    def preescuchar(self, sonido, desde=None):
        try:
            return self.reproductor.preescuchar(sonido, desde)
        except ArchivoNoValido as e:
            self.aviso(f"«{sonido['nombre']}»: {e}")
            return None

    async def _bucle(self):
        """Refresca pads, panel y secuencia ~15 veces por segundo; lo lento, una vez por segundo."""
        def paso(funcion, *args):
            # Cada parte por separado: si una pantalla falla, la secuencia y el panel en vivo siguen.
            try:
                return funcion(*args)
            except Exception:
                traceback.print_exc()
                return None

        vuelta = 0
        while not self._cerrando:
            cue = paso(self.secuencia.tick)
            if cue is not None:
                paso(self._anotar_cue, cue, "Automática")
                if self.secuencia.error:
                    paso(lambda: self.aviso(self.secuencia.error, duracion=5000))
                paso(self._avisar, "secuencia")
            paso(self.musica.tick)
            if self.musica.error:
                error, self.musica.error = self.musica.error, None
                paso(self.aviso, f"No se pudo leer la canción {error}", None, None, 6000)
            estados = paso(self.reproductor.estados) or {}
            if self.pagina_actual == "escenario":
                paso(self.escenario.pintar_estados, estados)
            elif self.pagina_actual == "secuencia":
                paso(self.paginas["secuencia"].refrescar_vivo)
            elif self.pagina_actual == "sonidos":
                paso(self.paginas["sonidos"].refrescar_vivo, estados)
            elif self.pagina_actual == "musica":
                paso(self.paginas["musica"].refrescar_vivo)
            paso(self.panel.refrescar)
            if vuelta % 2 == 0 and self.midi.conectado:
                paso(self._luces_midi, estados)
            if vuelta % 4 == 0:
                paso(self._vigilar_audio)
                if self.remoto.activo:
                    paso(self._estado_remoto, estados)
            if vuelta % 30 == 0 and self.midi.elegida:
                paso(self._vigilar_midi)
            if vuelta % 15 == 0:
                paso(self.barra.refrescar)
                paso(self.panel.refrescar_lento)
                if self.pagina_actual == "ajustes":
                    paso(self.paginas["ajustes"].refrescar_lento)
            vuelta += 1
            await asyncio.sleep(INTERVALO)

    def _vigilar_audio(self):
        mensaje = self.reproductor.vigilar()
        if mensaje:
            self.aviso(mensaje, duracion=10000)
            self.anotar("audio", detalle=mensaje)
            self.barra.refrescar()

    # ── Música de fondo ──

    def musica_reproducir(self, lista_id, desde=None):
        lista = self.espectaculo.lista(lista_id) if self.espectaculo else None
        if lista is None or not lista["pistas"]:
            self.aviso("La lista no tiene canciones: agrégalas en «Música»", "Ir", lambda: self.ir_a("musica"))
            return False
        if not self.musica.reproducir(lista, desde):
            self.aviso(f"No se pudo reproducir «{lista['nombre']}»: {self.musica.error or 'sin canciones'}",
                       duracion=6000)
            self.musica.error = None
            return False
        return True

    def musica_pausar(self):
        if not self.musica.activa:
            listas = self.espectaculo.listas if self.espectaculo else []
            lista = next((x for x in listas if x["pistas"]), None)
            if lista is None:
                self.aviso("No hay listas de música con canciones", "Ir", lambda: self.ir_a("musica"))
                return
            self.musica_reproducir(lista["id"])
            return
        pausada = self.musica.pausar()
        self.anotar("musica", origen=self.musica.lista["nombre"], detalle="Pausa" if pausada else "Reanudada")

    def musica_siguiente(self):
        self.musica.siguiente()

    def musica_anterior(self):
        self.musica.anterior()

    def musica_detener(self):
        if self.musica.activa:
            self.anotar("musica", origen=self.musica.lista["nombre"], detalle="Detenida")
        self.musica.detener()

    def _musica_cambio(self, lista, pista):
        self.anotar("musica", {"nombre": pista["nombre"], "archivo": pista["archivo"]}, lista["nombre"])

    def _sincronizar_musica(self, *_):
        if self.musica.activa and self.espectaculo is not None:
            self.musica.actualizar_lista(self.espectaculo.lista(self.musica.lista["id"]))

    # ── Acciones de los controles externos (MIDI, celular) ──

    def ejecutar_accion(self, accion, origen):
        if accion == "go":
            self.go(origen)
        elif accion == "detener_todo":
            self.detener_todo()
        elif accion == "pausar_todo":
            self.pausar_todo()
        elif accion in ("banco_anterior", "banco_siguiente"):
            self.escenario.cambiar_banco(-1 if accion == "banco_anterior" else 1)
            if self.pagina_actual != "escenario":
                self.ir_a("escenario")
        elif accion == "musica_pausar":
            self.musica_pausar()
        elif accion == "musica_siguiente":
            self.musica_siguiente()

    # ── MIDI ──

    def usar_midi(self, entrada, avisar=True):
        self.ajustes.actualizar(midi_entrada=entrada or "")
        mensaje = self.midi.usar(entrada, self.ajustes["midi_luces"])
        if avisar and (mensaje or self.midi.error):
            self.aviso(mensaje or self.midi.error, duracion=4000)
        self._avisar("midi", None)

    def _midi_desde_hilo(self, clave, valor, dispara, puerto):
        self.despachar(self._midi, clave, valor, dispara, puerto)

    def _midi(self, clave, valor, dispara, puerto):
        self._avisar("midi", clave)
        if self.captura_midi is not None:
            funcion, self.captura_midi = self.captura_midi, None
            funcion(clave)
            return
        acciones = self.ajustes["midi_acciones"] or {}
        accion_ = next((a for a, c in acciones.items() if c == clave), None)
        if accion_ == "volumen_general":
            posicion = valor / 127
            self.volumen_general(posicion)
            self.panel.mostrar_volumen(posicion)
            return
        if not dispara:
            return
        origen = f"MIDI {midi.visible(clave)}"
        if accion_:
            self.ejecutar_accion(accion_, origen)
            return
        sonido = self.espectaculo.por_midi(clave) if self.espectaculo else None
        if sonido is not None:
            self.disparar(sonido, origen)

    def _vigilar_midi(self):
        mensaje = self.midi.vigilar()
        if mensaje:
            self.aviso(mensaje, duracion=4000)
            self._avisar("midi", None)

    def _luces_midi(self, estados):
        if self.espectaculo is None or not self.midi.luces:
            return
        self.midi.encender(s["midi"] for _, s in self.espectaculo.sonidos() if s["midi"] and s["id"] in estados)

    # ── Control remoto (celular) ──

    def activar_remoto(self, activo, avisar=True):
        if activo:
            pin = self.ajustes["remoto_pin"] or nuevo_pin()
            self.ajustes.actualizar(remoto_pin=pin)
            error = self.remoto.iniciar(pin)
            if error:
                self.ajustes.actualizar(remoto=False)
                self.aviso(error, duracion=6000)
                self._avisar("remoto")
                return False
            self._version_remota = None
            self._estado_remoto(self.reproductor.estados())
            if avisar:
                self.aviso(f"Control remoto activo: en el celular abre {self.remoto.direccion()} · PIN {pin}",
                           duracion=6000)
        else:
            self.remoto.detener()
        self.ajustes.actualizar(remoto=bool(activo))
        self._avisar("remoto")
        return True

    def nuevo_pin_remoto(self):
        pin = nuevo_pin()
        self.ajustes.actualizar(remoto_pin=pin)
        self.remoto.cambiar_pin(pin)
        self._avisar("remoto")
        self.aviso(f"PIN nuevo: {pin}. Los celulares conectados tienen que volver a entrar", duracion=5000)

    def _remoto_desde_hilo(self, accion, datos, cliente):
        self.despachar(self._remoto_accion, accion, datos, cliente)

    def _remoto_accion(self, accion, datos, cliente):
        origen = f"Celular {cliente}"
        if accion in ("disparar", "detener"):
            sonido = self.espectaculo.sonido(datos.get("id")) if self.espectaculo else None
            if sonido is None:
                return
            if accion == "disparar":
                self.disparar(sonido, origen)
            elif self.reproductor.voces_de(sonido["id"]):
                self.reproductor.detener(sonido["id"], 0.2)
                self.anotar("detenido", sonido, origen)
        else:
            self.ejecutar_accion(accion, origen)

    def _estado_remoto(self, estados):
        """Lo que ve el celular: los bancos (solo si cambiaron) y lo que suena ahora."""
        esp = self.espectaculo
        if esp is None:
            return
        version = (id(esp), esp.version)
        if version != self._version_remota:
            self._version_remota = version
            self._numero_remoto += 1
            self.remoto.estructura = {
                "version": self._numero_remoto, "nombre": esp.nombre,
                "bancos": [{"nombre": b["nombre"], "columnas": b["columnas"], "filas": b["filas"],
                            "pads": [{"id": s["id"], "nombre": s["nombre"], "color": color_pad(s["color"])[0],
                                      "pos": s["pos"], "tecla": visible(s["atajo"]) if s["atajo"] else ""}
                                     for s in b["sonidos"]]} for b in esp.bancos]}
        if not self.remoto.necesita_estado() and self.remoto.estado:
            return
        cue = self.secuencia.cue_actual()
        musica = self.musica.estado()
        self.remoto.estado = {
            "version": self._numero_remoto,
            "sonando": {sid: {"p": round(e["progreso"], 3), "r": round(e["restante"], 1), "e": e["estado"]}
                        for sid, e in estados.items()},
            "cue": {"numero": self.secuencia.actual + 1, "nombre": esp.nombre_cue(cue), "nota": cue["nota"]}
            if cue else None,
            "hay_cues": bool(esp.secuencia),
            "musica": {k: musica[k] for k in ("pista", "lista", "pausada", "progreso", "atenuada")}
            if musica else None,
            "pausa": bool(self.reproductor.pausa_general),
            "hora": time.strftime("%H:%M"),
        }

    def revisar(self):
        from .revision import Revision
        Revision(self)

    def mostrar_bienvenida(self):
        from .bienvenida import Bienvenida
        return Bienvenida(self)

    def ver_registro(self):
        from .revision import ver_registro
        ver_registro(self)

    # ── Deshacer ──

    @editable
    def deshacer(self):
        self._restaurar(self.historial.deshacer(), "Deshecho", "No hay nada para deshacer")

    @editable
    def rehacer(self):
        self._restaurar(self.historial.rehacer(), "Rehecho", "No hay nada para rehacer")

    def _restaurar(self, descripcion, titulo, sin_nada):
        if descripcion is None:
            self.aviso(sin_nada, duracion=1500)
            return
        esp = self.espectaculo
        if self.secuencia.actual > len(esp.secuencia):
            self.secuencia.seleccionar(len(esp.secuencia))
        for _, sonido in esp.sonidos():
            self.reproductor.aplicar_en_vivo(sonido)
        self.page.title = f"{esp.nombre} — {config.APP_NOMBRE}"
        self._tras_cambio([s for _, s in esp.sonidos()])
        self._avisar("secuencia")
        self.aviso(f"{titulo}: {descripcion}" if descripcion else titulo, duracion=2000)

    # ── Bloqueo del show ──

    def puede_editar(self, avisar=True):
        if not self.bloqueado:
            return True
        if avisar:
            self.aviso("El show está bloqueado: desbloquéalo para hacer cambios (Ctrl+L)", "Desbloquear",
                       self.pedir_desbloqueo, duracion=4000)
        return False

    def alternar_bloqueo(self):
        if self.bloqueado:
            self.pedir_desbloqueo()
        else:
            self.pedir_bloqueo()

    def pedir_bloqueo(self):
        """Diálogo para bloquear, con PIN opcional para desbloquear."""
        pin = self.campo(label="PIN para desbloquear (opcional)", password=True, can_reveal_password=True,
                         width=320, max_length=8, border_radius=12, keyboard_type=ft.KeyboardType.NUMBER)

        async def bloquear(_=None):
            self.enfocar(pin, False)
            self.cerrar_dialogo()
            self.bloquear((pin.value or "").strip())

        async def cancelar(_=None):
            self.enfocar(pin, False)
            self.cerrar_dialogo()

        pin.on_submit = bloquear
        self.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Row([ft.Icon(ft.Icons.LOCK), ft.Text("Bloquear el show")], spacing=10),
            content=ft.Column([
                ft.Text("Mientras esté bloqueado solo se puede disparar, detener, usar la secuencia y el volumen. "
                        "No se puede editar, cambiar de espectáculo, tocar los ajustes ni cerrar GlobTune por error.",
                        width=440, color=ft.Colors.ON_SURFACE_VARIANT),
                pin,
                ft.Text("Sin PIN, se desbloquea con Ctrl+L y una confirmación.", size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], tight=True, spacing=12),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar),
                     ft.FilledButton(content="Bloquear", icon=ft.Icons.LOCK, on_click=bloquear)],
        ))

    def bloquear(self, pin=""):
        self.bloqueado = True
        self.modo_edicion = False
        self.ajustes.actualizar(bloqueado=True, pin_bloqueo=huella_pin(pin), modo_edicion=False)
        if self.pagina_actual in PAGINAS_BLOQUEADAS:
            self.ir_a("escenario")
        self.anotar("bloqueo", detalle="Show bloqueado" + (" con PIN" if pin else ""))
        self._avisar("modo")
        actualizar(self.page)
        self.aviso("Show bloqueado: solo se puede disparar. Ctrl+L para desbloquear", duracion=3500)

    def pedir_desbloqueo(self, al_desbloquear=None, titulo="Desbloquear el show", boton="Desbloquear"):
        """Pide el PIN (si hay) o una confirmación y desbloquea. `al_desbloquear` se llama después."""
        huella = self.ajustes["pin_bloqueo"]
        if not self.bloqueado:
            if al_desbloquear:
                al_desbloquear()
            return

        def listo():
            self.desbloquear()
            if al_desbloquear:
                al_desbloquear()

        if not huella:
            self.confirmar(titulo, "Vas a poder editar el espectáculo, cambiar los ajustes y cerrar GlobTune.",
                           boton, listo)
            return
        pin = self.campo(label="PIN", password=True, autofocus=True, width=280, max_length=8, border_radius=12,
                         keyboard_type=ft.KeyboardType.NUMBER)

        async def aceptar(_=None):
            if huella_pin(pin.value) != huella:
                pin.error = "PIN incorrecto"
                pin.value = ""
                pin.update()
                self.anotar("bloqueo", detalle="PIN incorrecto")
                return
            self.enfocar(pin, False)
            self.cerrar_dialogo()
            listo()

        async def cancelar(_=None):
            self.enfocar(pin, False)
            self.cerrar_dialogo()

        pin.on_submit = aceptar
        self.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Row([ft.Icon(ft.Icons.LOCK_OPEN), ft.Text(titulo)], spacing=10),
            content=ft.Column([ft.Text("Escribe el PIN con el que se bloqueó el show.",
                                       color=ft.Colors.ON_SURFACE_VARIANT), pin], tight=True, spacing=12),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar),
                     ft.FilledButton(content=boton, icon=ft.Icons.LOCK_OPEN, on_click=aceptar)],
        ))

    def desbloquear(self):
        self.bloqueado = False
        self.ajustes.actualizar(bloqueado=False, pin_bloqueo="")
        self.anotar("bloqueo", detalle="Show desbloqueado")
        self._avisar("modo")
        actualizar(self.page)
        self.aviso("Show desbloqueado", duracion=2000)

    # ── Teclado ──

    def enfocar(self, campo, activo):
        """Los campos de texto avisan cuando tienen el foco: así las letras no disparan pads."""
        if activo:
            self._campo_con_foco = campo
        elif self._campo_con_foco is campo:
            self._campo_con_foco = None

    def campo(self, **opciones):
        """ft.TextField que bloquea los atajos mientras se escribe en él."""
        campo = ft.TextField(**opciones)

        async def foco(_=None):
            self.enfocar(campo, True)

        async def sin_foco(_=None):
            self.enfocar(campo, False)

        campo.on_focus = foco
        campo.on_blur = sin_foco
        return campo

    @property
    def escribiendo(self):
        campo = self._campo_con_foco
        if campo is None:
            return False
        try:
            return campo.page is not None and campo.visible
        except (RuntimeError, AttributeError):
            return False

    def hay_dialogo(self):
        try:
            return any(getattr(d, "open", False) and not isinstance(d, ft.SnackBar)
                       for d in self.page._dialogs.controls)
        except Exception:
            return False

    async def _teclado(self, e: ft.KeyboardEvent):
        atajo = desde_evento(e)
        if not atajo:
            return
        if self.captura is not None:
            funcion, self.captura = self.captura, None
            funcion(atajo)
            return
        if self.globales.activo:
            return  # los atajos globales ya reciben esta tecla
        if not self._antirrebote.aceptar(atajo):
            return
        self.ejecutar_atajo(atajo)

    def _atajo_global(self, atajo):
        self.despachar(self._atajo_desde_global, atajo)

    def _atajo_desde_global(self, atajo):
        if self.captura is None:
            self.ejecutar_atajo(atajo)

    def ejecutar_atajo(self, atajo):
        if self.hay_dialogo():
            return
        if atajo in ("Escape", "Shift+Escape"):
            self.detener_todo(0.0 if atajo == "Shift+Escape" else None)
            return
        if self.escribiendo:
            return
        if atajo == "Space":
            self.go()
        elif atajo == "Ctrl+P":
            self.pausar_todo()
        elif atajo == "F11":
            self.pantalla_completa()
        elif atajo == "Ctrl+E":
            self.alternar_edicion()
        elif atajo == "Ctrl+L":
            self.alternar_bloqueo()
        elif atajo == "Ctrl+Z":
            self.deshacer()
        elif atajo in ("Ctrl+Y", "Ctrl+Shift+Z"):
            self.rehacer()
        elif atajo in ("Page Up", "Page Down"):
            self.escenario.cambiar_banco(-1 if atajo == "Page Up" else 1)
            if self.pagina_actual != "escenario":
                self.ir_a("escenario")
        elif atajo.startswith("Ctrl+") and atajo[5:].isdigit() and atajo[5:] != "0":
            self.escenario.ir_banco(int(atajo[5:]) - 1)
            if self.pagina_actual != "escenario":
                self.ir_a("escenario")
        elif self.espectaculo is not None:
            sonido = self.espectaculo.por_atajo(atajo)
            if sonido is not None:
                self.disparar(sonido, f"Tecla {visible(atajo)}" + (" (global)" if self.globales.activo else ""))

    def activar_atajos_globales(self, activo, avisar=True):
        if activo:
            error = self.globales.iniciar()
            if error:
                self.ajustes.actualizar(atajos_globales=False)
                self.aviso(error, duracion=6000)
                return False
            if avisar:
                self.aviso("Atajos globales activos: los pads responden aunque uses otra ventana", duracion=4000)
        else:
            self.globales.detener()
        self.ajustes.actualizar(atajos_globales=bool(activo))
        return True

    def pantalla_completa(self):
        self.page.window.full_screen = not self.page.window.full_screen
        self.page.update()

    # ── Ventana ──

    async def _evento_ventana(self, e):
        if e.type == ft.WindowEventType.CLOSE:
            await self.salir()

    async def salir(self, forzar=False):
        if not forzar and self.bloqueado:
            self.pedir_desbloqueo(lambda: self.page.run_task(self.salir, True), "El show está bloqueado",
                                  "Desbloquear y salir")
            return
        if not forzar and self.ajustes["confirmar_salida"] and self.reproductor.hay_sonando():
            self.confirmar("¿Salir de GlobTune?", "Todavía hay sonidos sonando: se cortarán al cerrar.", "Salir",
                           lambda: self.page.run_task(self.salir, True), peligro=True)
            return
        self._cerrando = True
        self.guardar_ahora()
        try:
            ventana = self.page.window
            self.ajustes.actualizar(ventana={"ancho": int(ventana.width or 1440), "alto": int(ventana.height or 900),
                                             "maximizada": bool(ventana.maximized)})
        except Exception:
            pass
        self.globales.detener()
        self.midi.cerrar()
        self.remoto.detener()
        self.reproductor.cerrar()
        self.anotar("espectaculo", detalle="GlobTune se cerró")
        self.registro.esperar(1.0)
        await self.page.window.destroy()

    # ── Servicios ──

    def despachar(self, funcion, *args):
        """Ejecuta `funcion` en el bucle de Flet (los hilos de trabajo llaman aquí)."""
        self.page.loop.call_soon_threadsafe(funcion, *args)

    def aviso(self, texto, texto_accion=None, al_accion=None, duracion=4000):
        snack = ft.SnackBar(content=ft.Text(texto), duration=duracion, behavior=ft.SnackBarBehavior.FLOATING,
                            show_close_icon=texto_accion is None, width=560)
        if texto_accion:
            snack.action = texto_accion

            async def ejecutar(_=None):
                al_accion()

            snack.on_action = ejecutar
        self.page.show_dialog(snack)

    def mostrar_dialogo(self, dialogo):
        self.page.show_dialog(dialogo)

    def cerrar_dialogo(self):
        try:
            self.page.pop_dialog()
        except Exception:
            pass

    def confirmar(self, titulo, texto, boton, al_si, peligro=False):
        async def si(_=None):
            self.cerrar_dialogo()
            al_si()

        async def no(_=None):
            self.cerrar_dialogo()

        estilo = ft.ButtonStyle(bgcolor=DEGRADADO_PANICO[0], color=ft.Colors.WHITE) if peligro else None
        self.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text(titulo), content=ft.Text(texto, width=440),
            actions=[ft.TextButton(content="Cancelar", on_click=no),
                     ft.FilledButton(content=boton, on_click=si, style=estilo)],
        ))

    def pedir_texto(self, titulo, etiqueta_, valor, al_aceptar, boton="Guardar", ayuda=None, sugerencia=None):
        campo = self.campo(label=etiqueta_, value=valor, autofocus=True, border_radius=12, width=420,
                           hint_text=sugerencia)

        async def aceptar(_=None):
            texto = (campo.value or "").strip()
            if not texto:
                campo.error = "Escribe algo"
                campo.update()
                return
            self.enfocar(campo, False)
            self.cerrar_dialogo()
            al_aceptar(texto)

        async def cancelar(_=None):
            self.enfocar(campo, False)
            self.cerrar_dialogo()

        campo.on_submit = aceptar
        contenido = [campo]
        if ayuda:
            contenido.append(ft.Text(ayuda, size=12, color=ft.Colors.ON_SURFACE_VARIANT, width=420))
        self.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text(titulo), content=ft.Column(contenido, tight=True, spacing=10),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar),
                     ft.FilledButton(content=boton, on_click=aceptar)],
        ))

    def mostrar_progreso(self, titulo, detalle, indeterminado=False):
        """Diálogo con barra de progreso. Devuelve una función para actualizarla (0 a 1)."""
        barra = ft.ProgressBar(value=None if indeterminado else 0, width=380, bar_height=6, border_radius=6)
        self.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text(titulo),
            content=ft.Column([ft.Text(recortar(detalle, 60), color=ft.Colors.ON_SURFACE_VARIANT), barra],
                              tight=True, spacing=14),
        ))

        def avanzar(valor):
            barra.value = valor
            actualizar(barra)
        return avanzar

    def abrir_url(self, url):
        self.page.run_task(self.navegador.launch_url, url)

    async def copiar(self, texto, aviso="Copiado"):
        try:
            await self.portapapeles.set(texto)
        except Exception as e:
            self.aviso(f"No se pudo copiar: {e}")
            return
        self.aviso(aviso, duracion=2500)

    def cambiar_tema(self, clave):
        self.ajustes.actualizar(tema=clave)
        self.page.theme_mode = TEMAS[clave]
        self.page.update()
