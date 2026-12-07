"""Ayuda: contacto para errores y sugerencias, primeros pasos, atajos, preguntas frecuentes y «Acerca de»."""

import os
import platform
from datetime import datetime
from urllib.parse import quote

import flet as ft

from globtune import atajos, config, licencias
from globtune.utils import mostrar_en_carpeta

from .estilo import (COLORES, DEGRADADO_MARCA, accion, boton_principal, etiqueta, fila_ajuste, grupo_ajustes,
                     icono_degradado, tarea, tecla, texto_titulo)

B = ft.ResponsiveRowBreakpoint

PLANTILLAS = {
    "error": ("Error: ",
              "Hola, encontré un problema en GlobTune.\n\n"
              "¿Qué estaba haciendo?\n\n\n"
              "¿Qué pasó?\n\n\n"
              "¿Qué esperaba que pasara?\n\n\n"
              "(Si puedes, adjunta una captura de pantalla.)"),
    "idea": ("Sugerencia: ",
             "Hola, tengo una idea para mejorar GlobTune.\n\n"
             "¿Qué te gustaría que haga?\n\n\n"
             "¿En qué tipo de evento lo usarías?\n\n"),
}

PREGUNTAS = [
    (ft.Icons.VOLUME_OFF, "No se escucha nada",
     "Mira la barra de abajo: indica por qué salida suena GlobTune. En Ajustes › Salida de audio elige la correcta "
     "y toca «Probar salida». Si conectaste la interfaz o los auriculares con GlobTune abierto, toca «Reiniciar "
     "audio».", ("Abrir Ajustes", "ajustes")),
    (ft.Icons.AUDIO_FILE, "¿Qué formatos de audio puedo usar?",
     "WAV, MP3, OGG, Opus, FLAC, AIFF, CAF, W64 y RF64. Los sonidos cortos se cargan en memoria y suenan al "
     "instante; las canciones largas se leen del disco mientras suenan.", None),
    (ft.Icons.FOLDER_SPECIAL, "¿Dónde se guardan mis espectáculos?",
     f"En {config.ESPECTACULOS_DIR}, cada uno en su carpeta, y los cambios se guardan solos. El registro de lo que "
     f"sonó en cada evento queda en {config.REGISTROS_DIR}.", ("Abrir la carpeta", config.ESPECTACULOS_DIR)),
    (ft.Icons.ARCHIVE, "¿Cómo llevo un espectáculo a otra PC?",
     "En Inicio, «Exportar paquete…» crea un solo archivo .gtpack con el espectáculo y todos sus audios. En la otra "
     "PC, «Importar paquete…» (o doble clic en el archivo) lo deja listo para usar.", None),
    (ft.Icons.WARNING_ROUNDED, "Un pad dice «Falta el archivo»",
     "El audio se movió, se renombró o se borró. En Sonidos, «Buscar faltantes…» busca en la carpeta que elijas "
     "los archivos con el mismo nombre y los vuelve a enlazar.", ("Ir a Sonidos", "sonidos")),
    (ft.Icons.PHONE_ANDROID, "El celular no se conecta al control remoto",
     "La PC y el celular tienen que estar en la misma red Wi-Fi (o la PC por cable al mismo router). Escanea el "
     "código QR de Ajustes › Control remoto; si la página no carga, permite GlobTune en el firewall de Windows para "
     "redes privadas.", ("Abrir Ajustes", "ajustes")),
    (ft.Icons.KEYBOARD, "Los pads suenan aunque esté en otra ventana",
     "Están activos los atajos globales (Ajustes › Teclado). Mientras lo estén, las teclas de los pads disparan "
     "sonidos en cualquier programa: apágalos si no los necesitas.", ("Abrir Ajustes", "ajustes")),
    (ft.Icons.SHIELD_OUTLINED, "Al instalar, Windows dice «Windows protegió tu PC»",
     "Pasa con los programas nuevos que todavía no tienen firma digital. Toca «Más información» y después «Ejecutar "
     "de todas formas».", None),
]


class PaginaAyuda:
    def __init__(self, app):
        self.app = app
        c = COLORES

        # ── Contacto ──
        contacto = ft.Container(
            padding=1.5, border_radius=22, gradient=ft.LinearGradient(colors=DEGRADADO_MARCA + ["#EC4899"]),
            content=ft.Container(
                padding=22, border_radius=21, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                content=ft.Row([
                    icono_degradado(ft.Icons.SUPPORT_AGENT, DEGRADADO_MARCA, tam=64, radio=20, tam_icono=34),
                    ft.Column([
                        etiqueta("Soporte y sugerencias", ft.Colors.PRIMARY),
                        ft.Text("¿Encontraste un error o tienes una idea?", size=20, weight=ft.FontWeight.W_900),
                        ft.Text("Escríbenos y cuéntanos qué pasó, qué esperabas y, si puedes, adjunta una captura "
                                "de pantalla. Leemos cada mensaje para seguir mejorando GlobTune.", size=13,
                                color=ft.Colors.ON_SURFACE_VARIANT),
                        ft.Row([
                            ft.Icon(ft.Icons.MAIL_OUTLINE, size=18, color=ft.Colors.PRIMARY),
                            ft.Text(config.CORREO_CONTACTO, size=16, weight=ft.FontWeight.W_700, selectable=True),
                            ft.IconButton(ft.Icons.CONTENT_COPY, icon_size=16, tooltip="Copiar el correo",
                                          on_click=tarea(self._copiar_correo)),
                        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ft.Row([
                            boton_principal("Reportar un error", ft.Icons.BUG_REPORT, accion(self._escribir, "error"),
                                            alto=40, tam_texto=14,
                                            tooltip="Abre tu correo con un mensaje listo para completar"),
                            ft.OutlinedButton(content="Enviar una sugerencia", icon=ft.Icons.LIGHTBULB_OUTLINE,
                                              on_click=accion(self._escribir, "idea")),
                        ], spacing=10),
                    ], spacing=6, expand=True),
                ], spacing=20, vertical_alignment=ft.CrossAxisAlignment.START),
            ),
        )

        # ── Primeros pasos ──
        def ir(pagina, texto):
            return ft.TextButton(content=texto, icon=ft.Icons.ARROW_FORWARD, on_click=accion(app.ir_a, pagina))

        pasos = [
            fila_ajuste(ft.Icons.THEATER_COMEDY, "1. Crea un espectáculo",
                        "En Inicio › Nuevo espectáculo. Cada evento tiene su carpeta y se guarda solo.",
                        ir("inicio", "Inicio"), c["violeta"]),
            fila_ajuste(ft.Icons.LIBRARY_ADD, "2. Carga tus sonidos",
                        "En el Escenario, «Agregar» › Audios o una carpeta completa. Cada audio se vuelve un pad.",
                        ir("escenario", "Escenario"), c["naranja"]),
            fila_ajuste(ft.Icons.TOUCH_APP, "3. Ponles tecla, color y volumen",
                        "Activa Edición (Ctrl+E) y haz clic en un pad: nombre, color, tecla, MIDI, volumen, recorte "
                        "y fundidos. «Igualar volúmenes» (en Sonidos) los deja parejos.", None, c["amarillo"]),
            fila_ajuste(ft.Icons.QUEUE_MUSIC, "4. Agrega música de fondo",
                        "En Música › Nueva lista: canciones con fundido cruzado que bajan solas con los anuncios.",
                        ir("musica", "Música"), c["cian"]),
            fila_ajuste(ft.Icons.PLAYLIST_PLAY, "5. Arma la secuencia (opcional)",
                        "Si el evento tiene guion, ordena los momentos en Secuencia y avánzalos con la barra "
                        "espaciadora.", ir("secuencia", "Secuencia"), c["turquesa"]),
            fila_ajuste(ft.Icons.VERIFIED_USER, "6. Revisa y bloquea antes del show",
                        "«Revisar» comprueba archivos, salidas de audio y teclas; «Bloquear» (Ctrl+L) evita cambios "
                        "por error durante el evento.",
                        ft.TextButton(content="Revisar", icon=ft.Icons.FACT_CHECK, on_click=accion(app.revisar)),
                        c["verde"]),
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                content=ft.Row([
                    ft.FilledTonalButton(content="Ver la introducción", icon=ft.Icons.SLIDESHOW,
                                         on_click=accion(app.mostrar_bienvenida)),
                    ft.OutlinedButton(content="Abrir la demostración", icon=ft.Icons.AUTO_AWESOME,
                                      on_click=accion(self._demo)),
                ], spacing=10, wrap=True)),
        ]

        # ── Atajos ──
        fijos = [(t, d) for t, d in atajos.RESERVADOS.items()
                 if not (t.startswith("Ctrl+") and t[5:].isdigit()) and t != "Ctrl+Shift+Z"]
        fijos.insert(6, ("Ctrl+1 … Ctrl+9", "Ir al banco 1 a 9"))
        fijos.append(("Clic derecho", "Opciones de un pad o de un banco"))
        teclado = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            content=ft.ResponsiveRow([
                ft.Row([ft.Container(tecla(atajos.visible(t) if "…" not in t else t, tam=12), width=132),
                        ft.Text(d, size=13, expand=True)], spacing=8, col={B.XS: 12, B.LG: 6})
                for t, d in fijos
            ], spacing=12, run_spacing=10),
        )

        # ── Preguntas frecuentes ──
        preguntas = [self._pregunta(*p) for p in PREGUNTAS]

        # ── Acerca de ──
        acerca = ft.Container(padding=16, content=ft.Row([
            ft.Image(src="icon.png", width=72, height=72, border_radius=20),
            ft.Column([
                ft.Text(f"{config.APP_NOMBRE} {config.APP_VERSION}", size=20, weight=ft.FontWeight.W_900),
                ft.Text(f"{config.LEMA}. Hecho por {config.AUTOR} · © {datetime.now().year}",
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Text(f"Windows {platform.release()} · Python {platform.python_version()}", size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row([
                    ft.TextButton(content="Licencias de terceros", icon=ft.Icons.GAVEL, on_click=accion(self._licencias)),
                    ft.TextButton(content="Carpeta de datos", icon=ft.Icons.FOLDER_OPEN,
                                  on_click=accion(mostrar_en_carpeta, config.DATOS_DIR)),
                    ft.TextButton(content="Escríbenos", icon=ft.Icons.MAIL_OUTLINE,
                                  on_click=accion(self._escribir, "idea")),
                ], spacing=0, wrap=True),
            ], spacing=2, expand=True),
        ], spacing=18))

        controles = [
            ft.Column([
                etiqueta("Centro de ayuda"),
                texto_titulo("Ayuda", 22),
                ft.Text("Todo lo necesario para preparar y conducir tu evento con GlobTune.", size=13,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=0),
            contacto,
            grupo_ajustes("Primeros pasos", pasos),
            grupo_ajustes("Atajos de teclado", [teclado]),
            grupo_ajustes("Preguntas frecuentes", preguntas),
            grupo_ajustes("Acerca de", [acerca]),
        ]
        self.control = ft.Container(
            padding=ft.Padding.only(left=22, right=12, top=16), expand=True,
            content=ft.ListView(controls=[ft.Container(ft.Column(controles, spacing=14), width=860)], expand=True,
                                padding=ft.Padding.only(right=12, bottom=30)),
        )

    def _pregunta(self, icono, titulo, texto, boton):
        contenido = [ft.Text(texto, size=13, color=ft.Colors.ON_SURFACE_VARIANT, selectable=True)]
        if boton:
            etiqueta_, destino = boton
            # Una carpeta (ruta completa) se muestra en el Explorador; si no, es una página de la app.
            al_tocar = accion(self._carpeta, destino) if os.path.isabs(destino) else accion(self.app.ir_a, destino)
            contenido.append(ft.TextButton(content=etiqueta_, icon=ft.Icons.ARROW_FORWARD, on_click=al_tocar))
        return ft.ExpansionTile(
            title=ft.Text(titulo, weight=ft.FontWeight.W_600),
            leading=ft.Icon(icono, color=ft.Colors.PRIMARY, size=20),
            controls=[ft.Container(ft.Column(contenido, spacing=6), alignment=ft.Alignment.TOP_LEFT,
                                   padding=ft.Padding.only(left=56, right=20, bottom=14))],
            shape=ft.RoundedRectangleBorder(radius=0), collapsed_shape=ft.RoundedRectangleBorder(radius=0),
            expanded_cross_axis_alignment=ft.CrossAxisAlignment.START,
        )

    # ── Acciones ──

    def _datos_sistema(self):
        partes = [f"{config.APP_NOMBRE} {config.APP_VERSION}",
                  f"{platform.system()} {platform.release()} ({platform.version()})",
                  f"Python {platform.python_version()}"]
        try:
            estado = self.app.reproductor.estado_audio()
            d = estado["dispositivo"]
            partes.append("Audio: sin salida" if estado["sin_salida"] or not d else
                          f"Audio: {d['api_corta']} a {estado['frecuencia'] / 1000:g} kHz")
        except Exception:
            pass
        return " · ".join(partes)

    def _escribir(self, tipo):
        prefijo, cuerpo = PLANTILLAS[tipo]
        asunto = f"[{config.APP_NOMBRE} {config.APP_VERSION}] {prefijo}"
        cuerpo += f"\n\n---\n{self._datos_sistema()}"
        self.app.abrir_url(f"mailto:{config.CORREO_CONTACTO}?subject={quote(asunto)}&body={quote(cuerpo)}")
        self.app.aviso(f"Se abre tu programa de correo. Si no se abre, escríbenos a {config.CORREO_CONTACTO}",
                       "Copiar el correo", lambda: self.app.page.run_task(self._copiar_correo), duracion=8000)

    async def _copiar_correo(self):
        await self.app.copiar(config.CORREO_CONTACTO, "Correo copiado: pégalo en tu programa de correo")

    @staticmethod
    def _carpeta(ruta):
        try:
            os.makedirs(ruta, exist_ok=True)  # todavía no se creó ningún espectáculo
        except OSError:
            pass
        mostrar_en_carpeta(ruta)

    def _demo(self):
        from .pagina_inicio import abrir_demo
        abrir_demo(self.app)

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
