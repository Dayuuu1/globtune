"""Ajustes de los controles externos: controlador MIDI y control remoto desde el celular."""

import io

import flet as ft

from globtune import midi
from globtune.utils import plural

from .estilo import COLORES, accion, actualizar, fila_ajuste, tecla

try:
    import segno
except ImportError:  # sin la librería se muestra solo la dirección
    segno = None

AZUL = COLORES["azul"]
VERDE = COLORES["verde"]


def codigo_qr(texto, escala=6):
    """PNG del código QR (bytes) o None."""
    if segno is None or not texto:
        return None
    salida = io.BytesIO()
    segno.make(texto, error="m").save(salida, kind="png", scale=escala, border=2, dark="#000000", light="#FFFFFF")
    return salida.getvalue()


class SeccionControl:
    def __init__(self, app):
        self.app = app
        aj = app.ajustes

        # ── MIDI ──
        self.entrada = ft.Dropdown(width=360, dense=True, border_radius=10, on_select=self._cambio_entrada)
        self.estado_midi = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.ultimo_midi = ft.Text("", size=12, font_family="Consolas", color="#22D3EE")

        async def luces(e):
            aj.actualizar(midi_luces=bool(e.control.value))
            app.midi.luces = bool(e.control.value)
        self.filas_acciones = ft.Column(spacing=2)
        self.midi = [
            fila_ajuste(ft.Icons.PIANO, "Controlador MIDI",
                        "Pads, GO y «Detener todo» desde un controlador USB (APC, LPD, teclado, pedalera…). "
                        "Cada pad se asigna en su editor con «Aprender».",
                        ft.Column([
                            ft.Row([self.entrada,
                                    ft.IconButton(ft.Icons.REFRESH, tooltip="Volver a buscar controladores",
                                                  on_click=accion(self._buscar))], spacing=4),
                            self.estado_midi, self.ultimo_midi,
                        ], spacing=4), AZUL, abajo=True),
            fila_ajuste(ft.Icons.LIGHTBULB_OUTLINE, "Luces del controlador",
                        "Enciende el botón mientras suena su pad (si el controlador tiene luces)",
                        ft.Switch(value=bool(aj["midi_luces"]), on_change=luces), AZUL),
            fila_ajuste(ft.Icons.GAMEPAD, "Acciones", "Botones para GO, «Detener todo», los bancos y la música; "
                        "un fader o perilla para el volumen general", self.filas_acciones, AZUL, abajo=True),
        ]

        # ── Control remoto ──
        self.interruptor_remoto = ft.Switch(value=bool(aj["remoto"]), on_change=self._cambio_remoto)
        self.qr = ft.Image(src=b"", width=172, height=172, border_radius=12, visible=False)
        self.direccion = ft.Text("", size=18, weight=ft.FontWeight.W_800, selectable=True, font_family="Consolas")
        self.pin = ft.Text("", size=28, weight=ft.FontWeight.W_900, font_family="Consolas", color="#A78BFA")
        self.clientes = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.panel_remoto = ft.Container(
            visible=False, padding=ft.Padding.only(left=64, right=16, bottom=14),
            content=ft.Row([
                self.qr,
                ft.Column([
                    ft.Text("En el celular, escanea el código o abre:", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                    self.direccion,
                    ft.Row([ft.Text("PIN", size=12, color=ft.Colors.ON_SURFACE_VARIANT), self.pin,
                            ft.TextButton(content="Nuevo PIN", icon=ft.Icons.REFRESH,
                                          on_click=accion(app.nuevo_pin_remoto),
                                          tooltip="Desconecta a todos los celulares que habían entrado")],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    self.clientes,
                    ft.Text("La computadora y el celular tienen que estar en la misma red. Si Windows pregunta, "
                            "permite el acceso en redes privadas.", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=6, expand=True),
            ], spacing=18, vertical_alignment=ft.CrossAxisAlignment.START),
        )
        self.remoto = [
            fila_ajuste(ft.Icons.PHONE_ANDROID, "Control desde el celular o una tablet",
                        "Pads de cada banco, GO, «Detener todo» y la música en el navegador del celular, "
                        "con PIN. No hace falta instalar nada ni internet.", self.interruptor_remoto, VERDE),
            self.panel_remoto,
        ]
        app.suscribir("midi", self._mensaje_midi)
        app.suscribir("remoto", lambda: self.pintar_remoto())

    # ── MIDI ──

    def al_mostrar(self):
        self._llenar_entradas()
        self._pintar_acciones()
        self.pintar_remoto()

    def _llenar_entradas(self):
        elegida = self.app.ajustes["midi_entrada"]
        puertos = self.app.midi.puertos()
        opciones = [ft.DropdownOption(key="", text="Ninguno (sin MIDI)"),
                    ft.DropdownOption(key=midi.TODOS, text="Todos los controladores conectados")]
        opciones += [ft.DropdownOption(key=p, text=p) for p in puertos]
        if elegida and elegida != midi.TODOS and elegida not in puertos:
            opciones.append(ft.DropdownOption(key=elegida, text=f"{elegida} (desconectado)"))
        self.entrada.options = opciones
        self.entrada.value = elegida
        self.entrada.disabled = not midi.DISPONIBLE
        self._pintar_estado_midi(puertos)
        actualizar(self.entrada)

    def _pintar_estado_midi(self, puertos=None):
        control = self.app.midi
        puertos = control.puertos() if puertos is None else puertos
        if not midi.DISPONIBLE:
            texto = "MIDI no está disponible en este equipo."
        elif not control.elegida:
            texto = (f"Detectados: {', '.join(puertos)}" if puertos else "No se detecta ningún controlador MIDI "
                     "(conéctalo y toca «Volver a buscar»).")
        elif control.entradas:
            nombres = sorted({midi.nombre_base(n) for n in control.entradas})
            texto = f"Conectado: {', '.join(nombres)}" + (" · con luces" if control.salidas else "")
        else:
            texto = control.error or "Esperando al controlador…"
        self.estado_midi.value = texto
        actualizar(self.estado_midi)

    async def _cambio_entrada(self, e):
        self.app.usar_midi(e.control.value or "")
        self._pintar_estado_midi()

    def _buscar(self):
        if self.app.midi.elegida:
            self.app.usar_midi(self.app.midi.elegida)
        self._llenar_entradas()

    def _mensaje_midi(self, clave):
        if not self.app.visible("ajustes"):
            return
        if clave:
            self.ultimo_midi.value = f"Último mensaje: {midi.visible(clave)}"
            actualizar(self.ultimo_midi)
        else:
            self._pintar_estado_midi()

    def _pintar_acciones(self):
        acciones = self.app.ajustes["midi_acciones"] or {}
        filas = []
        for clave_accion, texto in midi.ACCIONES.items():
            asignada = acciones.get(clave_accion, "")
            filas.append(ft.Row([
                ft.Text(texto, size=13, expand=True),
                ft.Container(tecla(midi.corto(asignada), tam=12), tooltip=midi.visible(asignada)) if asignada else
                ft.Text("—", color=ft.Colors.ON_SURFACE_VARIANT),
                ft.TextButton(content="Aprender", icon=ft.Icons.PIANO, on_click=accion(self._aprender, clave_accion),
                              disabled=not midi.DISPONIBLE),
                ft.IconButton(ft.Icons.BACKSPACE_OUTLINED, icon_size=18, tooltip="Quitar", disabled=not asignada,
                              on_click=accion(self._quitar, clave_accion)),
            ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, height=40))
        self.filas_acciones.controls = filas
        actualizar(self.filas_acciones)

    def _aprender(self, clave_accion):
        if not self.app.midi.conectado:
            self.app.aviso("Primero elige el controlador MIDI (arriba)", duracion=3000)
            return
        texto = midi.ACCIONES[clave_accion]

        def recibido(clave):
            self.app.cerrar_dialogo()
            if clave_accion in midi.CONTINUAS and not clave.startswith("CC"):
                self.app.aviso("El volumen necesita un fader o una perilla (mensaje CC), no un botón", duracion=4000)
                return
            acciones = dict(self.app.ajustes["midi_acciones"] or {})
            for otra, valor in list(acciones.items()):
                if valor == clave:
                    acciones.pop(otra)
            acciones[clave_accion] = clave
            self.app.ajustes.actualizar(midi_acciones=acciones)
            esp = self.app.espectaculo
            pad = esp.por_midi(clave) if esp else None
            if pad is not None:
                esp.actualizar_sonido(pad["id"], midi="")
                self.app.cambio([pad], f"Quitar el MIDI de «{pad['nombre']}»")
                self.app.aviso(f"«{pad['nombre']}» usaba {midi.visible(clave)}: ahora es «{texto}»", duracion=5000)
            else:
                self.app.aviso(f"«{texto}»: {midi.visible(clave)}", duracion=2500)
            self._pintar_acciones()

        async def cancelar(_=None):
            self.app.captura_midi = None
            self.app.cerrar_dialogo()

        self.app.captura_midi = recibido
        self.app.mostrar_dialogo(ft.AlertDialog(
            modal=True, title=ft.Text(f"Aprender: {texto}"),
            content=ft.Row([ft.ProgressRing(width=22, height=22, stroke_width=3),
                            ft.Text("Toca el botón del controlador" if clave_accion not in midi.CONTINUAS else
                                    "Mueve el fader o la perilla del controlador", size=14)],
                           spacing=14, tight=True),
            actions=[ft.TextButton(content="Cancelar", on_click=cancelar)]))

    def _quitar(self, clave_accion):
        acciones = dict(self.app.ajustes["midi_acciones"] or {})
        acciones.pop(clave_accion, None)
        self.app.ajustes.actualizar(midi_acciones=acciones)
        self._pintar_acciones()

    # ── Control remoto ──

    async def _cambio_remoto(self, e):
        self.app.activar_remoto(bool(e.control.value))

    def pintar_remoto(self):
        remoto = self.app.remoto
        activo = remoto.activo
        self.interruptor_remoto.value = activo
        self.panel_remoto.visible = activo
        if activo:
            enlace = remoto.enlace()
            if self.qr.data != enlace:
                imagen = codigo_qr(enlace)
                self.qr.data = enlace
                self.qr.src = imagen or b""
                self.qr.visible = imagen is not None
            self.direccion.value = remoto.direccion()
            self.pin.value = remoto.pin
            self.refrescar()
        actualizar(self.interruptor_remoto, self.panel_remoto)

    def refrescar(self):
        """Cada segundo, con Ajustes a la vista: celulares conectados."""
        if not self.app.remoto.activo:
            return
        clientes = self.app.remoto.clientes()
        self.clientes.value = (f"{plural(len(clientes), 'dispositivo conectado', 'dispositivos conectados')}: "
                               f"{', '.join(clientes)}" if clientes else "Ningún celular conectado todavía")
        self.clientes.color = "#22C55E" if clientes else ft.Colors.ON_SURFACE_VARIANT
        actualizar(self.clientes)
