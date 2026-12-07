"""Ajustes de GlobTune: salidas de audio, show, control MIDI y remoto, mezcla, pads, teclado y apariencia."""

import platform

import flet as ft

from globtune import atajos, config, licencias
from globtune.audio import dispositivos
from globtune.espectaculo import MODOS
from globtune.utils import formatear_bytes, mostrar_en_carpeta

from .ajustes_control import SeccionControl
from .estilo import (COLORES, accion, actualizar, etiqueta, fila_ajuste, grupo_ajustes, insignia, tecla,
                     texto_titulo)

TEMAS = [("System", "Sistema"), ("Light", "Claro"), ("Dark", "Oscuro")]
ROJO = COLORES["rojo"]
VERDE = COLORES["verde"]
AZUL = COLORES["azul"]
NARANJA = COLORES["naranja"]
GRIS = COLORES["gris"]


class PaginaAjustes:
    def __init__(self, app):
        self.app = app
        aj = app.ajustes

        def interruptor(clave, al_cambiar=None):
            async def manejador(e):
                aj.actualizar(**{clave: bool(e.control.value)})
                if al_cambiar:
                    al_cambiar(bool(e.control.value))
            return ft.Switch(value=bool(aj[clave]), on_change=manejador)

        def segmentos(clave, opciones, al_cambiar=None, convertir=str):
            async def manejador(e):
                valor = convertir(e.control.selected[0])
                aj.actualizar(**{clave: valor})
                if al_cambiar:
                    al_cambiar(valor)
            seleccion = str(aj[clave]) if str(aj[clave]) in {str(k) for k in opciones} else str(next(iter(opciones)))
            return ft.SegmentedButton(segments=[ft.Segment(value=str(k), label=ft.Text(t)) for k, t in opciones.items()],
                                      selected=[seleccion], on_change=manejador, show_selected_icon=False)

        def deslizador(clave, minimo, maximo, divisiones, formato, al_cambiar=None, ancho=260):
            texto = ft.Text(formato(float(aj[clave])), size=12, weight=ft.FontWeight.W_700, width=70,
                            text_align=ft.TextAlign.RIGHT, font_family="Consolas")

            async def mover(e):
                texto.value = formato(float(e.control.value))
                actualizar(texto)

            async def soltar(e):
                aj.actualizar(**{clave: float(e.control.value)})
                if al_cambiar:
                    al_cambiar(float(e.control.value))
            return ft.Row([ft.Slider(min=minimo, max=maximo, divisions=divisiones, value=float(aj[clave]),
                                     width=ancho, on_change=mover, on_change_end=soltar), texto], spacing=0, tight=True)

        # ── Audio ──
        self.salida = ft.Dropdown(width=460, dense=True, border_radius=10, on_select=self._cambio_salida,
                                  menu_height=380)
        self.preescucha = ft.Dropdown(width=460, dense=True, border_radius=10, on_select=self._cambio_preescucha,
                                      menu_height=380)
        self.respaldo = ft.Dropdown(width=460, dense=True, border_radius=10, on_select=self._cambio_respaldo,
                                    menu_height=380)
        self.estado = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, selectable=True)
        self._llenar_dispositivos()
        self.texto_bufer = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.texto_memoria = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.texto_canales = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

        audio = [
            fila_ajuste(ft.Icons.SPEAKER, "Salida principal", "Lo que escucha el público (consola, parlantes)",
                        self.salida, VERDE, abajo=True),
            fila_ajuste(ft.Icons.HEADPHONES, "Pre-escucha",
                        "Otra salida (auriculares) para escuchar un sonido antes de lanzarlo, sin que se oiga en "
                        "la sala", self.preescucha, AZUL, abajo=True),
            fila_ajuste(ft.Icons.SETTINGS_BACKUP_RESTORE, "Salida de respaldo",
                        "Si la principal se desconecta en pleno show (cable, interfaz USB), lo que suena pasa a esta "
                        "sin empezar de nuevo", self.respaldo, ROJO, abajo=True),
            fila_ajuste(ft.Icons.SPEAKER_GROUP, "Canales de la salida principal",
                        "Con una interfaz de varias salidas, cada pad puede ir a su par (sala, monitores, lobby). "
                        "Si la tarjeta tiene menos canales, todo suena por 1-2.",
                        ft.Column([
                            segmentos("pares_salida", config.PARES_SALIDA, lambda _: self._cambio_pares(), int),
                            ft.Row([self.texto_canales,
                                    ft.TextButton(content="Nombres…", icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
                                                  on_click=accion(self._nombres_salidas))], spacing=6),
                        ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.END), VERDE),
            fila_ajuste(ft.Icons.SWAP_HORIZ, "Cambiar sola a la de respaldo",
                        "Si está apagado, avisa y espera a que toques «Reiniciar audio»",
                        interruptor("cambio_automatico"), ROJO),
            fila_ajuste(ft.Icons.GRAPHIC_EQ, "Frecuencia de muestreo", "Automática usa la de la tarjeta de sonido",
                        segmentos("frecuencia", config.FRECUENCIAS, lambda _: self._reiniciar_audio(), int),
                        AZUL),
            fila_ajuste(ft.Icons.SPEED, "Latencia", None, ft.Column([
                segmentos("bufer", config.NOMBRES_BUFER, lambda _: self._reiniciar_audio()), self.texto_bufer],
                spacing=4, horizontal_alignment=ft.CrossAxisAlignment.END), AZUL),
            fila_ajuste(ft.Icons.LOCK_CLOCK, "WASAPI exclusivo",
                        "La menor latencia posible; mientras GlobTune esté abierto, Windows no podrá usar esa salida",
                        interruptor("exclusivo", lambda _: self._reiniciar_audio()), AZUL),
            ft.Container(padding=ft.Padding.symmetric(horizontal=16, vertical=12), content=ft.Column([
                self.estado,
                ft.Row([
                    ft.FilledTonalButton(content="Probar salida", icon=ft.Icons.VOLUME_UP,
                                         on_click=accion(self._probar, False),
                                         tooltip="Tono de 1 kHz: primero izquierda, después derecha"),
                    ft.FilledTonalButton(content="Probar pre-escucha", icon=ft.Icons.HEADPHONES,
                                         on_click=accion(self._probar, True)),
                    ft.OutlinedButton(content="Reiniciar audio", icon=ft.Icons.RESTART_ALT,
                                      on_click=accion(self._reiniciar_audio, True),
                                      tooltip="Vuelve a buscar dispositivos (auriculares o interfaces conectados "
                                              "después de abrir GlobTune)"),
                ], spacing=8, wrap=True),
            ], spacing=10)),
        ]
        mezcla = [
            fila_ajuste(ft.Icons.COMPRESS, "Limitador", "Evita que la salida sature cuando suenan varias cosas a la vez",
                        interruptor("limitador", lambda _: app.reproductor.aplicar_ajustes_vivo()), NARANJA),
            fila_ajuste(ft.Icons.CAMPAIGN, "Atenuación de la música",
                        "Cuánto baja la música de fondo mientras suena un anuncio",
                        deslizador("atenuacion_db", 3, 30, 27, lambda v: f"-{v:.0f} dB",
                                   lambda _: app.reproductor.aplicar_ajustes_vivo()), NARANJA),
            fila_ajuste(ft.Icons.STOP_CIRCLE, "Fundido de «Detener todo»", "Esc lo usa; Shift+Esc corta al instante",
                        deslizador("fade_detener_todo", 0, 5, 50, lambda v: f"{v:.1f} s"), NARANJA),
            fila_ajuste(ft.Icons.MEMORY, "Cargar en memoria",
                        "Sonidos de hasta esta duración se precargan y suenan al instante; los más largos se leen "
                        "del disco", deslizador("memoria_max_s", 10, 300, 29, lambda v: f"{v:.0f} s",
                                                lambda _: self._recargar()), NARANJA),
            fila_ajuste(ft.Icons.STORAGE, "Memoria de audio", None, ft.Row([
                self.texto_memoria,
                ft.TextButton(content="Liberar", icon=ft.Icons.CLEANING_SERVICES, on_click=accion(self._liberar))],
                tight=True), NARANJA),
        ]
        pads = [
            fila_ajuste(ft.Icons.KEYBOARD, "Mostrar las teclas", None, interruptor("mostrar_atajos", self._repintar)),
            fila_ajuste(ft.Icons.TIMER, "Mostrar el tiempo", None, interruptor("mostrar_tiempo", self._repintar)),
            fila_ajuste(ft.Icons.HOURGLASS_BOTTOM, "Mientras suena, mostrar",
                        None, segmentos("tiempo_restante", {"True": "Lo que falta", "False": "Lo que pasó"},
                                        self._repintar, lambda v: v == "True")),
            fila_ajuste(ft.Icons.FORMAT_SIZE, "Tamaño del texto", None,
                        segmentos("tamano_texto", config.TAMANOS_TEXTO, self._repintar)),
            fila_ajuste(ft.Icons.TOUCH_APP, "Modo de los sonidos nuevos", "Las canciones (más de 45 s) quedan en "
                        "Play / Stop con fundido", segmentos("modo_defecto", MODOS)),
            fila_ajuste(ft.Icons.TRENDING_UP, "Fundido de entrada (nuevos)", None,
                        deslizador("fade_entrada_defecto", 0, 5, 50, lambda v: f"{v:.1f} s")),
            fila_ajuste(ft.Icons.TRENDING_DOWN, "Fundido de salida (nuevos)", None,
                        deslizador("fade_salida_defecto", 0, 5, 50, lambda v: f"{v:.1f} s")),
        ]
        fijos = [r for r in atajos.RESERVADOS.items() if not (r[0].startswith("Ctrl+") and r[0][5:].isdigit())]
        fijos.insert(6, ("Ctrl+1 … Ctrl+9", "Ir al banco 1 a 9"))
        teclado = [
            fila_ajuste(ft.Icons.PUBLIC, "Atajos globales",
                        "Los pads responden aunque estés en otra ventana (por ejemplo, proyectando PowerPoint). "
                        "Ojo: mientras esté activo, esas teclas disparan sonidos en cualquier programa.",
                        interruptor("atajos_globales", lambda v: app.activar_atajos_globales(v)), GRIS),
            ft.Container(padding=ft.Padding.symmetric(horizontal=16, vertical=12), content=ft.Column([
                ft.Row([ft.Container(tecla(atajos.visible(t) if "…" not in t else t, tam=12), width=150),
                        ft.Text(d, size=13)], spacing=10) for t, d in fijos
            ], spacing=8)),
        ]
        show = [
            fila_ajuste(ft.Icons.FACT_CHECK, "Revisión antes del show",
                        "Archivos, carga en memoria, salidas de audio, teclas y secuencia en un solo vistazo",
                        ft.FilledTonalButton(content="Revisar", icon=ft.Icons.FACT_CHECK, on_click=accion(app.revisar)),
                        VERDE),
            fila_ajuste(ft.Icons.LOCK, "Bloquear el show",
                        "Solo deja disparar, usar la secuencia y el volumen; con PIN opcional (Ctrl+L)",
                        ft.FilledTonalButton(content="Bloquear", icon=ft.Icons.LOCK,
                                             on_click=accion(app.pedir_bloqueo)), ROJO),
            fila_ajuste(ft.Icons.RECEIPT_LONG, "Registro del evento",
                        "Anota qué sonó y a qué hora en Documentos › GlobTune › Registros (CSV para Excel)",
                        ft.Row([ft.TextButton(content="Ver", icon=ft.Icons.VISIBILITY, on_click=accion(app.ver_registro)),
                                interruptor("registro", self._cambio_registro)], tight=True, spacing=4), AZUL),
        ]
        apariencia = [
            fila_ajuste(ft.Icons.DARK_MODE, "Tema", "El oscuro cansa menos la vista en una cabina a oscuras",
                        ft.SegmentedButton(segments=[ft.Segment(value=k, label=ft.Text(t)) for k, t in TEMAS],
                                           selected=[aj["tema"] if aj["tema"] in dict(TEMAS) else "Dark"],
                                           on_change=self._tema, show_selected_icon=False), GRIS),
            fila_ajuste(ft.Icons.EXIT_TO_APP, "Confirmar al salir", "Pregunta antes de cerrar si hay sonidos sonando",
                        interruptor("confirmar_salida"), GRIS),
        ]
        self.control_externo = SeccionControl(app)
        versiones = config.versiones()
        import flet
        componentes = [
            fila_ajuste(ft.Icons.COMPUTER, "Sistema", None, insignia(f"{platform.system()} {platform.release()} · "
                                                                    f"{platform.machine()}"), GRIS),
            fila_ajuste(ft.Icons.SPEAKER_GROUP, "PortAudio + sounddevice", "Salida de audio de baja latencia",
                        insignia(f"{versiones['PortAudio']} · {versiones['sounddevice']}"), GRIS),
            fila_ajuste(ft.Icons.AUDIO_FILE, "libsndfile + soundfile", "Lee WAV, MP3, OGG, FLAC y AIFF",
                        insignia(f"{versiones['libsndfile']} · {versiones['soundfile']}"), GRIS),
            fila_ajuste(ft.Icons.TRANSFORM, "soxr", "Cambio de frecuencia de alta calidad", insignia(versiones["soxr"]),
                        GRIS),
            fila_ajuste(ft.Icons.FUNCTIONS, "numpy", "Mezcla en tiempo real", insignia(versiones["numpy"]), GRIS),
            fila_ajuste(ft.Icons.PIANO, "mido + python-rtmidi", "Controladores MIDI",
                        insignia(versiones.get("mido", "no instalado")), GRIS),
            fila_ajuste(ft.Icons.QR_CODE_2, "segno", "Código QR del control remoto",
                        insignia(versiones.get("segno", "no instalado")), GRIS),
            fila_ajuste(ft.Icons.CODE, "Python", None, insignia(platform.python_version()), GRIS),
            fila_ajuste(ft.Icons.LAYERS, "Flet + Flutter", "Interfaz Material 3",
                        insignia(f"Flet {flet.version.flet_version}"), GRIS),
        ]
        acerca = ft.Container(padding=16, content=ft.Row([
            ft.Image(src="icon.png", width=64, height=64, border_radius=18),
            ft.Column([
                ft.Text(f"{config.APP_NOMBRE} {config.APP_VERSION}", size=20, weight=ft.FontWeight.W_900),
                ft.Text(f"{config.LEMA} · Hecho por {config.AUTOR}", color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row([
                    ft.TextButton(content="Escríbenos", icon=ft.Icons.MAIL_OUTLINE, on_click=accion(
                        app.abrir_url, f"mailto:{config.CORREO_CONTACTO}?subject={config.APP_NOMBRE}")),
                    ft.TextButton(content="Carpeta de datos", icon=ft.Icons.FOLDER_OPEN,
                                  on_click=accion(mostrar_en_carpeta, config.DATOS_DIR)),
                    ft.TextButton(content="Licencias de terceros", icon=ft.Icons.GAVEL,
                                  on_click=accion(self._licencias)),
                ], spacing=0, wrap=True),
            ], spacing=2, expand=True),
        ], spacing=16))

        controles = [
            ft.Column([etiqueta("Configuración"), texto_titulo("Ajustes", 22)], spacing=0),
            grupo_ajustes("Salida de audio", audio),
            grupo_ajustes("Show en vivo", show),
            grupo_ajustes("Control MIDI", self.control_externo.midi),
            grupo_ajustes("Control remoto", self.control_externo.remoto),
            grupo_ajustes("Mezcla", mezcla),
            grupo_ajustes("Pads", pads),
            grupo_ajustes("Teclado", teclado),
            grupo_ajustes("Apariencia y ventana", apariencia),
            grupo_ajustes("Componentes", componentes),
            grupo_ajustes("Acerca de", [acerca]),
        ]
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=12, top=16), expand=True,
            content=ft.ListView(controls=[ft.Container(ft.Column(controles, spacing=14), width=860)], expand=True,
                                padding=ft.Padding.only(right=12, bottom=30)),
        )

    # ── Dispositivos ──

    def _llenar_dispositivos(self):
        lista = dispositivos()
        opciones = [ft.DropdownOption(key="", text="Predeterminada de Windows")]
        for d in lista:
            texto = f"{d['nombre']}  ·  {d['api_corta']}" + ("  (predeterminada)" if d["predeterminado"] else "")
            opciones.append(ft.DropdownOption(key=d["clave"], text=texto))
        claves = {d["clave"] for d in lista}
        aj = self.app.ajustes
        self.salida.options = opciones
        self.salida.value = aj["dispositivo"] if aj["dispositivo"] in claves else ""
        self.preescucha.options = [ft.DropdownOption(key="", text="Sin pre-escucha separada")] + opciones[1:]
        self.preescucha.value = aj["preescucha"] if aj["preescucha"] in claves else ""
        self.respaldo.options = opciones
        self.respaldo.value = aj["respaldo"] if aj["respaldo"] in claves else ""

    def _pintar_estado(self):
        estado = self.app.reproductor.estado_audio()
        if estado["sin_salida"]:
            texto = "Sin salida de audio: GlobTune funciona en silencio." + (f" {estado['error']}"
                                                                              if estado["error"] else "")
        else:
            d = estado["dispositivo"]
            texto = (f"Sonando por {d['nombre']} ({d['api_corta']}) a {estado['frecuencia']} Hz, bloques de "
                     f"{estado['bloque']} muestras, latencia de salida {estado['latencia'] * 1000:.0f} ms.")
            if estado["monitor"]:
                texto += f" Pre-escucha por {estado['monitor']['nombre']}."
            if estado["respaldo"]:
                texto += " Es la salida de respaldo: la principal se desconectó («Reiniciar audio» vuelve a ella)."
            if estado["error"]:
                texto += f" {estado['error']}"
        self.estado.value = texto
        bloque, _ = config.BUFERES[self.app.ajustes["bufer"]]
        self.texto_bufer.value = f"Bloques de {bloque} muestras ≈ {bloque / estado['frecuencia'] * 1000:.0f} ms"
        self.texto_memoria.value = (f"{estado['en_memoria']} sonidos · {formatear_bytes(estado['memoria'])}")
        disponibles = (estado["dispositivo"] or {}).get("canales")
        abiertos = estado["canales"]
        if estado["sin_salida"]:
            self.texto_canales.value = f"Sin tarjeta: se simulan {abiertos} canales"
        elif abiertos < 2 * estado["pares"]:
            self.texto_canales.value = f"La salida abrió {abiertos} canales (tiene {disponibles}): el resto va a 1-2"
        else:
            self.texto_canales.value = f"Abiertos {abiertos} de {disponibles} canales"
        actualizar(self.estado, self.texto_bufer, self.texto_memoria, self.texto_canales)

    def al_mostrar(self):
        self._pintar_estado()
        self.control_externo.al_mostrar()

    def refrescar_lento(self):
        self.control_externo.refrescar()

    async def _cambio_salida(self, e):
        self.app.ajustes.actualizar(dispositivo=e.control.value or "")
        self._reiniciar_audio()

    async def _cambio_preescucha(self, e):
        self.app.ajustes.actualizar(preescucha=e.control.value or "")
        self._reiniciar_audio()

    async def _cambio_respaldo(self, e):
        self.app.ajustes.actualizar(respaldo=e.control.value or "")
        self.app.aviso("Salida de respaldo guardada", duracion=1500)

    def _cambio_registro(self, activo):
        self.app.registro.activo = activo

    def _licencias(self):
        filas = [ft.ListTile(dense=True, title=ft.Text(f"{nombre} · {licencia}", weight=ft.FontWeight.W_600),
                             subtitle=ft.Text(f"{uso} — {sitio}", size=12),
                             on_click=accion(self.app.abrir_url, sitio))
                 for nombre, uso, licencia, sitio in licencias.COMPONENTES]
        self.app.mostrar_dialogo(ft.AlertDialog(
            title=ft.Text("Licencias de terceros"),
            content=ft.Container(width=600, height=440, content=ft.Column([
                ft.Text(f"{config.APP_NOMBRE} está hecho con estos componentes de código abierto. Gracias a sus "
                        "autores.", size=13, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Column(filas, spacing=0, scroll=ft.ScrollMode.AUTO, expand=True),
                ft.Text(licencias.AVISO_LGPL, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=8)),
            actions=[ft.TextButton(content="Cerrar", on_click=accion(self.app.cerrar_dialogo))]))

    def _cambio_pares(self):
        self._reiniciar_audio()
        self.app._avisar("cambios")  # el editor y la música muestran (u ocultan) el selector de salida

    def _nombres_salidas(self):
        aj = self.app.ajustes
        nombres = list(aj["nombres_salidas"]) + [""] * 4
        campos = [self.app.campo(label=f"Canales {2 * i + 1}-{2 * i + 2}", value=nombres[i], width=360,
                                 border_radius=10, max_length=20) for i in range(4)]

        async def guardar(_=None):
            for campo in campos:
                self.app.enfocar(campo, False)
            aj.actualizar(nombres_salidas=[(c.value or "").strip() for c in campos])
            self.app.cerrar_dialogo()
            self.app._avisar("cambios")

        async def cancelar(_=None):
            for campo in campos:
                self.app.enfocar(campo, False)
            self.app.cerrar_dialogo()

        self.app.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text("Nombres de las salidas"),
            content=ft.Column([*campos, ft.Text("Aparecen al elegir por dónde sale cada pad o lista de música.",
                                                size=12, color=ft.Colors.ON_SURFACE_VARIANT, width=360)],
                              tight=True, spacing=6),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar),
                     ft.FilledButton(content="Guardar", on_click=guardar)]))

    def _reiniciar_audio(self, buscar=False):
        app = self.app
        app.reproductor.reiniciar()
        if buscar:
            self._llenar_dispositivos()
            actualizar(self.salida, self.preescucha, self.respaldo)
        if app.espectaculo:
            app.reproductor.precargar([s["archivo"] for _, s in app.espectaculo.sonidos()])
        self._pintar_estado()
        app.barra.refrescar()
        error = app.reproductor.principal.error
        app.aviso(error or "Audio listo", duracion=5000 if error else 2000)

    def _probar(self, preescucha):
        if preescucha and not self.app.reproductor.preescucha_separada:
            self.app.aviso("No hay una salida de pre-escucha separada: elige una arriba")
            return
        dispositivo = self.app.reproductor.probar_salida(preescucha)
        nombre = dispositivo["nombre"] if dispositivo else "la salida silenciosa"
        self.app.aviso(f"Tono de prueba por {nombre}: izquierda y después derecha", duracion=2500)

    def _recargar(self):
        if self.app.espectaculo:
            self.app.reproductor.precargar([s["archivo"] for _, s in self.app.espectaculo.sonidos()])

    def _liberar(self):
        self.app.reproductor.cache.vaciar()
        self._pintar_estado()
        self.app.aviso("Memoria liberada: los sonidos se vuelven a cargar al dispararlos", duracion=3000)

    # ── Apariencia ──

    async def _tema(self, e):
        self.app.cambiar_tema(e.control.selected[0])

    def _repintar(self, _=None):
        self.app._avisar("cambios")
