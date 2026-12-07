"""Revisión antes del show y vista del registro del evento.

La revisión mira en un solo vistazo lo que puede fallar en vivo: archivos que faltan o no se
pueden leer, efectos que todavía no están en memoria (los carga), salida principal, de respaldo
y de pre-escucha, cortes de audio, volumen general, teclas repetidas, secuencia y bloqueo.
"""

import os
import threading
from collections import Counter

import flet as ft

from globtune import atajos, config, midi, registro
from globtune.analisis import ArchivoNoValido
from globtune.audio import dispositivos
from globtune.utils import fader_a_db, formatear_bytes, mostrar_en_carpeta, plural, recortar

from .estilo import accion, actualizar

ESTILOS = {  # estado → (ícono, color)
    "ok": (ft.Icons.CHECK_CIRCLE, "#22C55E"),
    "aviso": (ft.Icons.WARNING_ROUNDED, "#F59E0B"),
    "error": (ft.Icons.ERROR, "#EF4444"),
    "info": (ft.Icons.INFO_OUTLINE, "#60A5FA"),
}


def _lista(nombres, maximo=4):
    nombres = list(nombres)
    texto = ", ".join(f"«{recortar(n, 28)}»" for n in nombres[:maximo])
    return texto + (f" y {len(nombres) - maximo} más" if len(nombres) > maximo else "")


class Revision:
    def __init__(self, app):
        self.app = app
        self.filas = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        self.icono = ft.Icon(ft.Icons.HOURGLASS_TOP, size=30, color=ft.Colors.ON_SURFACE_VARIANT)
        self.titulo = ft.Text("Revisando…", size=18, weight=ft.FontWeight.W_800)
        self.detalle = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.progreso = ft.ProgressBar(value=None, bar_height=4, border_radius=4)
        self.boton_bloquear = ft.FilledButton(content="Bloquear y empezar", icon=ft.Icons.LOCK,
                                              on_click=accion(self._bloquear))
        self.dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Row([ft.Icon(ft.Icons.FACT_CHECK), ft.Text("Revisión antes del show")], spacing=10),
            content=ft.Container(width=660, height=480, content=ft.Column([
                ft.Row([self.icono, ft.Column([self.titulo, self.detalle], spacing=0, expand=True)], spacing=12),
                self.progreso,
                self.filas,
            ], spacing=10)),
            actions=[
                ft.TextButton(content="Probar salida", icon=ft.Icons.VOLUME_UP, on_click=accion(self._probar)),
                ft.TextButton(content="Volver a revisar", icon=ft.Icons.REFRESH, on_click=accion(self.revisar)),
                ft.TextButton(content="Cerrar", on_click=accion(app.cerrar_dialogo)),
                self.boton_bloquear,
            ],
        )
        app.mostrar_dialogo(self.dialogo)
        self.revisar()

    # ── Revisión ──

    def revisar(self):
        self.filas.controls = []
        self.icono.icon = ft.Icons.HOURGLASS_TOP
        self.icono.color = ft.Colors.ON_SURFACE_VARIANT
        self.titulo.value = "Revisando…"
        self.detalle.value = ""
        self.progreso.visible = True
        self.progreso.value = None
        self.boton_bloquear.visible = not self.app.bloqueado
        actualizar(self.dialogo)
        threading.Thread(target=self._trabajo, daemon=True, name="GlobTune-revision").start()

    def _agregar(self, estado, titulo, detalle="", boton=None):
        self.app.despachar(self._pintar_fila, estado, titulo, detalle, boton)

    def _trabajo(self):
        app = self.app
        esp = app.espectaculo
        rep = app.reproductor
        resultados = []

        def anotar(estado, titulo, detalle="", boton=None):
            resultados.append(estado)
            self._agregar(estado, titulo, detalle, boton)

        if esp is None:
            anotar("error", "No hay un espectáculo abierto")
            app.despachar(self._terminar, resultados)
            return
        sonidos = [s for _, s in esp.sonidos()]

        # Archivos
        faltan = esp.faltantes()
        if faltan:
            anotar("error", f"Faltan los archivos de {plural(len(faltan), 'sonido')}", _lista(s["nombre"] for s in faltan),
                   ("Buscar", lambda: app.page.run_task(app.buscar_faltantes)))
        ilegibles = []
        rutas = []
        for sonido in sonidos:
            if sonido in faltan:
                continue
            try:
                rep.info(sonido["archivo"])
                rutas.append(sonido["archivo"])
            except ArchivoNoValido:
                ilegibles.append(sonido["nombre"])
        if ilegibles:
            anotar("error", f"{plural(len(ilegibles), 'archivo')} no se pueden leer", _lista(ilegibles))
        if not faltan and not ilegibles:
            anotar("ok", f"Los {plural(len(sonidos), 'sonido')} tienen su archivo y se pueden leer"
                   if sonidos else "El espectáculo no tiene sonidos todavía")

        # Carga en memoria
        rutas = list(dict.fromkeys(rutas))
        cortas = [r for r in rutas if rep.en_memoria(r)]
        for i, ruta in enumerate(cortas):
            try:
                rep.cache.cargar(ruta, rep.frecuencia)
            except Exception:
                pass
            app.despachar(self._avanzar, (i + 1) / max(1, len(cortas)), f"Cargando efectos en memoria {i + 1}/"
                                                                        f"{len(cortas)}")
        largas = len(rutas) - len(cortas)
        if rutas:
            texto = f"{plural(len(cortas), 'efecto')} listos en memoria ({formatear_bytes(rep.cache.ocupado())})"
            anotar("ok", texto, f"{plural(largas, 'pista larga')} se leen del disco mientras suenan" if largas else "")

        # Música de fondo
        if esp.listas:
            pistas = [p for lista in esp.listas for p in lista["pistas"]]
            faltan_pistas = esp.pistas_faltantes()
            if faltan_pistas:
                anotar("aviso", f"Faltan {plural(len(faltan_pistas), 'canción', 'canciones')} de las listas de música",
                       _lista(p["nombre"] for p in faltan_pistas) + " (se saltan al sonar)",
                       ("Buscar", lambda: app.page.run_task(app.buscar_faltantes)))
            elif pistas:
                anotar("ok", f"{plural(len(esp.listas), 'lista')} de música con "
                       f"{plural(len(pistas), 'canción', 'canciones')}, todas en su lugar")
            vacias = [lista["nombre"] for lista in esp.listas if not lista["pistas"]]
            if vacias:
                anotar("info", f"{plural(len(vacias), 'lista')} de música sin canciones", _lista(vacias))

        # Salidas de audio
        estado = rep.estado_audio()
        if estado["recuperando"] or estado["sin_salida"]:
            anotar("error", "No hay salida de audio: no se va a escuchar nada",
                   estado["error"] or "Revisa el cable o la interfaz y toca «Reiniciar audio» en Ajustes",
                   ("Ajustes", lambda: (app.cerrar_dialogo(), app.ir_a("ajustes"))))
        else:
            d = estado["dispositivo"]
            texto = f"{d['nombre']} · {d['api_corta']} · {estado['frecuencia'] / 1000:g} kHz · " \
                    f"{estado['latencia'] * 1000:.0f} ms"
            if estado["respaldo"]:
                anotar("aviso", "Suena por la salida de respaldo", f"{texto}. La principal se desconectó.")
            else:
                anotar("ok", "Salida principal funcionando", texto)
            if estado["subcargas"]:
                anotar("aviso", f"Hubo {plural(estado['subcargas'], 'corte')} de audio",
                       "Si se repite, sube la latencia a «Segura» en Ajustes")
        claves = {d["clave"]: d for d in dispositivos()}
        respaldo = app.ajustes["respaldo"]
        if not respaldo:
            anotar("info", "Sin salida de respaldo elegida",
                   "Si la principal se desconecta, se usa la predeterminada de Windows")
        elif respaldo in claves:
            anotar("ok", "Salida de respaldo conectada", claves[respaldo]["nombre"])
        else:
            anotar("aviso", "La salida de respaldo no está conectada", respaldo.split("|", 1)[-1])
        if estado["monitor"]:
            anotar("ok", "Pre-escucha separada", estado["monitor"]["nombre"])
        elif app.ajustes["preescucha"]:
            anotar("aviso", "La salida de pre-escucha no está disponible",
                   "Lo que pre-escuches se va a oír en la sala")
        else:
            anotar("info", "Sin pre-escucha separada", "Pre-escuchar suena por la salida principal (la sala)")
        db = fader_a_db(float(app.ajustes["fader_master"]))
        if db is None or db < -20:
            anotar("aviso", "El volumen general está muy bajo",
                   "Está en silencio" if db is None else f"Está en {db:.0f} dB")

        # Teclas
        conteo = Counter(s["atajo"] for s in sonidos if s["atajo"])
        repetidas = [t for t, n in conteo.items() if n > 1]
        reservadas = [t for t in conteo if atajos.es_reservado(t)]
        if repetidas or reservadas:
            partes = []
            if repetidas:
                partes.append("repetidas: " + ", ".join(atajos.visible(t) for t in repetidas))
            if reservadas:
                partes.append("reservadas por GlobTune: " + ", ".join(atajos.visible(t) for t in reservadas))
            anotar("aviso", "Hay teclas que no van a funcionar bien", "; ".join(partes))
        elif conteo:
            anotar("ok", f"{plural(len(conteo), 'tecla')} asignadas sin repetir")
        if app.globales.activo:
            anotar("info", "Atajos globales activos", "Las teclas disparan sonidos aunque uses otra ventana")

        # Salidas por par de canales
        canales = rep.principal.canales
        fuera = [s["nombre"] for s in sonidos if 2 * s["salida"] + 2 > canales]
        fuera += [f"lista «{x['nombre']}»" for x in esp.listas if 2 * x["salida"] + 2 > canales]
        if fuera:
            anotar("aviso", f"{plural(len(fuera), 'pad o lista', 'pads o listas')} van a canales que la salida "
                   f"no tiene ({canales} abiertos)", _lista(fuera) + ": suenan por 1-2",
                   ("Ajustes", lambda: (app.cerrar_dialogo(), app.ir_a("ajustes"))))
        elif canales > 2:
            usados = sorted({s["salida"] for s in sonidos} | {x["salida"] for x in esp.listas})
            anotar("ok", f"Salida de {canales} canales", "En uso: " + ", ".join(
                config.nombre_par(p, app.ajustes["nombres_salidas"]) for p in usados))

        # Controles externos
        if app.ajustes["midi_entrada"]:
            con_midi = sum(1 for s in sonidos if s["midi"])
            if app.midi.conectado:
                nombres = sorted({midi.nombre_base(n) for n in app.midi.entradas})
                anotar("ok", f"Controlador MIDI conectado: {', '.join(nombres)}",
                       f"{plural(con_midi, 'pad')} con MIDI" + (" · luces activas" if app.midi.salidas else ""))
            else:
                anotar("aviso", "El controlador MIDI no está conectado", app.midi.error or "Revisa el cable USB",
                       ("Ajustes", lambda: (app.cerrar_dialogo(), app.ir_a("ajustes"))))
        if app.remoto.activo:
            clientes = app.remoto.clientes()
            anotar("info", f"Control remoto activo · PIN {app.remoto.pin}",
                   f"{app.remoto.direccion()} · " + (plural(len(clientes), "celular conectado", "celulares conectados")
                                                     if clientes else "ningún celular conectado"))

        # Secuencia
        if not esp.secuencia:
            anotar("info", "La secuencia está vacía", "GO (barra espaciadora) no va a hacer nada")
        else:
            sin_archivo = [c for c in esp.secuencia if c.get("sonido") and esp.sonido(c["sonido"]) in faltan]
            if sin_archivo:
                anotar("error", f"{plural(len(sin_archivo), 'cue')} con sonidos que faltan")
            else:
                anotar("ok", f"Secuencia de {plural(len(esp.secuencia), 'cue')}",
                       f"En espera: cue {app.secuencia.actual + 1}" if app.secuencia.actual < len(esp.secuencia)
                       else "Está al final: «Volver al inicio» para empezar")

        # Guardado y bloqueo
        if app.estado_guardado == "error":
            anotar("error", "El espectáculo no se pudo guardar", "Revisa el disco o usa «Guardar como»")
        if app.bloqueado:
            anotar("ok", "Show bloqueado", "Nadie puede editarlo por error")
        else:
            anotar("info", "El show no está bloqueado", "Bloquéalo antes de empezar (Ctrl+L)")
        app.despachar(self._terminar, resultados)

    # ── Interfaz ──

    def _avanzar(self, valor, texto):
        self.progreso.value = valor
        self.detalle.value = texto
        actualizar(self.progreso, self.detalle)

    def _pintar_fila(self, estado, titulo, detalle, boton):
        icono, color = ESTILOS[estado]
        fila = ft.Container(
            data=estado, padding=ft.Padding.symmetric(horizontal=12, vertical=8), border_radius=10,
            bgcolor=ft.Colors.with_opacity(0.08 if estado in ("error", "aviso") else 0.0, color),
            content=ft.Row([
                ft.Icon(icono, color=color, size=22),
                ft.Column([ft.Text(titulo, weight=ft.FontWeight.W_600),
                           *([ft.Text(detalle, size=12, color=ft.Colors.ON_SURFACE_VARIANT)] if detalle else [])],
                          spacing=1, expand=True),
                *([ft.OutlinedButton(content=boton[0], on_click=accion(boton[1]))] if boton else []),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        self.filas.controls.append(fila)
        actualizar(self.filas)

    def _terminar(self, resultados):
        errores = resultados.count("error")
        avisos = resultados.count("aviso")
        self.progreso.visible = False
        if errores:
            self.icono.icon, self.icono.color = ESTILOS["error"]
            self.titulo.value = f"Hay {plural(errores, 'problema')} que resolver"
        elif avisos:
            self.icono.icon, self.icono.color = ESTILOS["aviso"]
            self.titulo.value = "Listo, con " + plural(avisos, "aviso")
        else:
            self.icono.icon, self.icono.color = ESTILOS["ok"]
            self.titulo.value = "Todo listo para el show"
        self.detalle.value = "Revisa los puntos marcados antes de empezar" if errores or avisos else \
            "Archivos, audio, teclas y secuencia en orden"
        # Los problemas primero.
        orden = {"error": 0, "aviso": 1, "info": 2, "ok": 3}
        self.filas.controls.sort(key=lambda f: orden[f.data])
        actualizar(self.dialogo)

    def _probar(self):
        dispositivo = self.app.reproductor.probar_salida()
        nombre = dispositivo["nombre"] if dispositivo else "la salida silenciosa"
        self.app.aviso(f"Tono de prueba por {nombre}: izquierda y después derecha", duracion=2500)

    def _bloquear(self):
        self.app.cerrar_dialogo()
        self.app.pedir_bloqueo()


def ver_registro(app):
    """Lo anotado hoy: hora, evento, sonido, cómo se disparó."""
    ruta = app.registro.archivo()
    app.registro.esperar(1.0)
    filas = registro.leer(ruta, 400)
    lista = ft.ListView(spacing=2, expand=True)
    if not filas:
        lista.controls.append(ft.Text("Todavía no hay nada anotado hoy." if app.registro.activo else
                                      "El registro está apagado (Ajustes › Show en vivo).",
                                      color=ft.Colors.ON_SURFACE_VARIANT))
    colores = {"Disparo": "#22C55E", "Cue": "#22D3EE", "Detener todo": "#EF4444", "Detenido": "#F87171",
               "Audio": "#F59E0B", "Bloqueo": "#A78BFA"}
    for fila in reversed(filas):
        fila = (fila + [""] * 8)[:8]
        _, hora, evento, sonido, _archivo, origen, detalle, _ = fila
        lista.controls.append(ft.Row([
            ft.Text(hora, size=12, font_family="Consolas", width=64),
            ft.Container(ft.Text(evento, size=11, weight=ft.FontWeight.W_700,
                                 color=colores.get(evento, ft.Colors.ON_SURFACE_VARIANT)), width=96),
            ft.Text(sonido or "—", size=13, weight=ft.FontWeight.W_600, width=200, max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS),
            ft.Text(origen, size=12, width=110, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS),
            ft.Text(detalle, size=12, color=ft.Colors.ON_SURFACE_VARIANT, expand=True, max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS),
        ], spacing=8))
    disparos = sum(1 for f in filas if len(f) > 2 and f[2] in ("Disparo", "Cue"))

    async def abrir(_=None):
        mostrar_en_carpeta(ruta if os.path.isfile(ruta) else app.registro.carpeta)

    async def cerrar(_=None):
        app.cerrar_dialogo()

    app.mostrar_dialogo(ft.AlertDialog(
        title=ft.Row([ft.Icon(ft.Icons.RECEIPT_LONG), ft.Text("Registro de hoy")], spacing=10),
        content=ft.Container(width=760, height=460, content=ft.Column([
            ft.Text(f"{plural(disparos, 'disparo')} · {os.path.basename(ruta)} (se abre con Excel)", size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT),
            lista,
        ], spacing=10)),
        actions=[ft.TextButton(content="Abrir carpeta", icon=ft.Icons.FOLDER_OPEN, on_click=abrir),
                 ft.FilledButton(content="Cerrar", on_click=cerrar)],
    ))
