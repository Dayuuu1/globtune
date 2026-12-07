"""Prueba del motor de GlobTune sin tarjeta de sonido.

    .venv\\Scripts\\python.exe pruebas\\prueba_motor.py           # todo en silencio
    .venv\\Scripts\\python.exe pruebas\\prueba_motor.py --sonido  # además suena un tono corto por la salida real

Mezcla bloque a bloque llamando directamente al mezclador (como haría PortAudio) y revisa
modos de disparo, fundidos, bucles, ducking, grupos exclusivos, lectura desde disco,
secuencia de cues, paquetes y forma de onda. Usa una carpeta de datos temporal.
"""

import os
import shutil
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATOS = tempfile.mkdtemp(prefix="globtune_prueba_")
os.environ["APPDATA"] = DATOS
os.environ["GLOBTUNE_SIN_AUDIO"] = "1"
os.environ["GLOBTUNE_DOCUMENTOS"] = os.path.join(DATOS, "Documentos")
sys.path.insert(0, os.path.join(RAIZ, "src"))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from globtune import analisis, config, demo  # noqa: E402
from globtune.audio import LectorDisco, LectorMemoria, Mezclador, Voz  # noqa: E402
from globtune.espectaculo import Espectaculo  # noqa: E402
from globtune.reproductor import Reproductor  # noqa: E402
from globtune.secuencia import Secuencia  # noqa: E402
from globtune.utils import db_a_lineal  # noqa: E402

SR = 48000
BLOQUE = 512
resultados = []


def prueba(nombre):
    def decorador(funcion):
        try:
            funcion()
            resultados.append((nombre, None))
            print(f"  OK   {nombre}")
        except Exception as e:  # noqa: BLE001
            resultados.append((nombre, e))
            print(f"  FALLA {nombre}: {type(e).__name__}: {e}")
        return funcion
    return decorador


def mezclar(mezclador, segundos):
    """Procesa `segundos` de audio y devuelve todo lo que salió."""
    bloques = []
    for _ in range(int(segundos * mezclador.frecuencia / BLOQUE)):
        bloques.append(mezclador._procesar(BLOQUE))
    return np.concatenate(bloques) if bloques else np.zeros((0, 2), np.float32)


def nuevo_mezclador():
    m = Mezclador("prueba")
    m.frecuencia = SR
    return m


def tono(segundos, f=440.0, nivel=0.5):
    t = np.arange(int(segundos * SR)) / SR
    x = (np.sin(2 * np.pi * f * t) * nivel).astype(np.float32)
    return np.stack([x, x], axis=1)


def mezclar_aparte(segundos, f, canal, canales):
    m = nuevo_mezclador()
    m.canales = canales
    m.agregar(Voz(LectorMemoria(tono(1.0, f, 0.4), SR), SR, canal=canal))
    return mezclar(m, segundos)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


print(f"Datos temporales: {DATOS}")
print("Creando la demostración…")
RUTA_DEMO = demo.crear()
ESPECTACULO = Espectaculo.cargar(RUTA_DEMO)
POR_NOMBRE = {s["nombre"]: s for _, s in ESPECTACULO.sonidos()}


@prueba("Un sonido suena entero y termina solo")
def _():
    m = nuevo_mezclador()
    voz = m.agregar(Voz(LectorMemoria(tono(0.5), SR), SR, duracion=0.5))
    salida = mezclar(m, 0.7)
    assert voz.estado == "terminada", voz.estado
    assert rms(salida[: int(0.45 * SR)]) > 0.3
    assert rms(salida[int(0.52 * SR):]) == 0.0


@prueba("Fundido de entrada sube de a poco")
def _():
    m = nuevo_mezclador()
    m.agregar(Voz(LectorMemoria(tono(2.0), SR), SR, fade_entrada=1.0, duracion=2.0))
    salida = mezclar(m, 1.5)
    assert rms(salida[:4800]) < rms(salida[int(0.5 * SR):int(0.6 * SR)]) < rms(salida[int(1.2 * SR):int(1.3 * SR)])


@prueba("Detener con fundido tarda lo pedido")
def _():
    m = nuevo_mezclador()
    voz = m.agregar(Voz(LectorMemoria(tono(5.0), SR), SR, duracion=5.0))
    mezclar(m, 0.2)
    voz.detener(0.5)
    mezclar(m, 0.3)
    assert voz.estado == "deteniendo"
    mezclar(m, 0.3)
    assert voz.estado == "terminada", voz.estado


@prueba("Bucle: sigue sonando y la posición vuelve a empezar")
def _():
    m = nuevo_mezclador()
    voz = m.agregar(Voz(LectorMemoria(tono(0.3), SR, bucle=True), SR, bucle=True, duracion=0.3))
    mezclar(m, 1.0)
    assert voz.estado == "sonando"
    assert 0 <= voz.posicion < 0.3


@prueba("Recorte de inicio y fin")
def _():
    lector = LectorMemoria(tono(2.0), SR, inicio=0.5, fin=1.0)
    total = 0
    while True:
        datos, fin = lector.leer(BLOQUE)
        total += len(datos)
        if fin:
            break
    assert total == int(0.5 * SR), total


@prueba("Pausa y reanudación sin perder la posición")
def _():
    m = nuevo_mezclador()
    voz = m.agregar(Voz(LectorMemoria(tono(3.0), SR), SR, duracion=3.0))
    mezclar(m, 0.5)
    voz.pausar()
    mezclar(m, 0.1)
    posicion = voz.posicion
    assert voz.estado == "pausada"
    silencio = mezclar(m, 0.5)
    assert rms(silencio) == 0.0 and abs(voz.posicion - posicion) < 1e-9
    voz.reanudar()
    mezclar(m, 0.2)
    assert voz.estado == "sonando" and voz.posicion > posicion


@prueba("Ducking: la música baja mientras suena un anuncio y vuelve después")
def _():
    m = nuevo_mezclador()
    m.atenuacion = db_a_lineal(-12)
    musica = m.agregar(Voz(LectorMemoria(tono(10, 220), SR, bucle=True), SR, musica=True, bucle=True, duracion=10))
    antes = rms(mezclar(m, 0.3))
    anuncio = m.agregar(Voz(LectorMemoria(np.zeros((SR, 2), np.float32), SR), SR, atenua=True, duracion=1.0))
    mezclar(m, 0.6)
    durante = rms(mezclar(m, 0.2))
    assert musica.atenuada and durante < antes * 0.4, (antes, durante)
    mezclar(m, 2.0)
    assert anuncio.estado == "terminada" and not musica.atenuada
    assert abs(rms(mezclar(m, 0.2)) - antes) < 0.02


@prueba("Limitador: nunca pasa de 0 dBFS")
def _():
    m = nuevo_mezclador()
    for _ in range(6):
        m.agregar(Voz(LectorMemoria(tono(1.0, 330, 0.9), SR), SR, duracion=1.0))
    salida = mezclar(m, 0.5)
    assert np.abs(salida).max() <= 1.0
    assert m.limitando_hasta > time.monotonic()


@prueba("Lectura desde disco con cambio de frecuencia (44,1 → 48 kHz)")
def _():
    ruta = POR_NOMBRE["Música de fondo"]["archivo"]
    lector = LectorDisco(ruta, SR).iniciar()
    total = 0
    inicio = time.monotonic()
    while time.monotonic() - inicio < 20:
        datos, fin = lector.leer(4096)
        total += len(datos)
        if fin:
            break
        if not len(datos):
            time.sleep(0.002)
    esperado = 30.0 * SR
    assert abs(total - esperado) < SR * 0.01, (total, esperado)
    assert lector.error is None


@prueba("Lectura desde disco en bucle")
def _():
    ruta = POR_NOMBRE["Platillo"]["archivo"]
    lector = LectorDisco(ruta, SR, inicio=0.5, fin=1.0, bucle=True).iniciar()
    total = 0
    inicio = time.monotonic()
    while total < SR * 2 and time.monotonic() - inicio < 10:
        datos, fin = lector.leer(4096)
        assert not fin
        total += len(datos)
        if not len(datos):
            time.sleep(0.002)
    lector.cerrar()
    assert total >= SR * 2 and lector.transcurrido < 0.5 * SR + 4096


@prueba("Modos de disparo: alternar, pausar, superponer y reiniciar")
def _():
    rep = Reproductor(config.Ajustes())
    rep.principal.frecuencia = SR
    sonido = dict(POR_NOMBRE["Aplausos"])
    for modo, esperado in (("alternar", "detenido"), ("reiniciar", "reiniciado"), ("superponer", "iniciado")):
        rep.principal.cerrar()
        sonido["modo"] = modo
        assert rep.disparar(sonido)[0] == "iniciado"
        mezclar(rep.principal, 0.1)
        assert rep.disparar(sonido)[0] == esperado, modo
    assert len([v for v in rep.voces_de(sonido["id"]) if v.viva]) == 2  # superponer
    rep.principal.cerrar()
    sonido["modo"] = "pausar"
    rep.disparar(sonido)
    mezclar(rep.principal, 0.1)
    assert rep.disparar(sonido)[0] == "pausado"
    mezclar(rep.principal, 0.1)
    assert rep.estados()[sonido["id"]]["estado"] == "pausado"
    assert rep.disparar(sonido)[0] == "reanudado"


@prueba("Grupo exclusivo: el nuevo detiene al anterior del mismo grupo")
def _():
    rep = Reproductor(config.Ajustes())
    rep.principal.frecuencia = SR
    a = dict(POR_NOMBRE["Suspenso"], grupo=3, fade_salida=0.2)
    b = dict(POR_NOMBRE["Grillos (silencio incómodo)"], grupo=3)
    _, voz_a = rep.disparar(a)
    mezclar(rep.principal, 0.2)
    rep.disparar(b)
    mezclar(rep.principal, 0.4)
    assert voz_a.estado == "terminada"
    assert b["id"] in rep.estados()


@prueba("Detener todo con fundido")
def _():
    rep = Reproductor(config.Ajustes())
    rep.principal.frecuencia = SR
    for nombre in ("Aplausos", "Suspenso", "Música de fondo"):
        rep.disparar(POR_NOMBRE[nombre])
    mezclar(rep.principal, 0.3)
    rep.detener_todo(0.4)
    mezclar(rep.principal, 0.6)
    assert not rep.hay_sonando()


@prueba("Secuencia: GO, «al terminar» y «junto con la anterior»")
def _():
    rep = Reproductor(config.Ajustes())
    rep.principal.frecuencia = SR
    esp = Espectaculo.cargar(RUTA_DEMO)
    corto = next(s for _, s in esp.sonidos() if s["nombre"] == "Respuesta correcta")
    otro = next(s for _, s in esp.sonidos() if s["nombre"] == "Respuesta incorrecta")
    esp.secuencia = []
    esp.agregar_cue(tipo="sonido", sonido=corto["id"])
    esp.agregar_cue(tipo="sonido", sonido=otro["id"], continuar="al_terminar", espera=0.2)
    esp.agregar_cue(tipo="sonido", sonido=corto["id"], continuar="con_anterior", espera=0.3)
    esp.agregar_cue(tipo="detener_todo")
    sec = Secuencia(rep)
    sec.usar(esp)
    assert sec.go()["sonido"] == corto["id"]
    assert sec.espera and sec.actual == 1
    disparadas = []
    for _ in range(int(3.0 * SR / BLOQUE)):
        rep.principal._procesar(BLOQUE)
        cue = sec.tick()
        if cue:
            disparadas.append(cue["sonido"])
        time.sleep(BLOQUE / SR)  # la secuencia mide el tiempo real
    assert disparadas == [otro["id"], corto["id"]], disparadas
    assert sec.actual == 3 and sec.espera is None  # la última espera GO
    sec.go()
    assert sec.go() is None


@prueba("Cue a una hora: sale sola dentro de su minuto, una vez por día; tarde, espera a GO")
def _():
    import datetime as dt
    from globtune.espectaculo import hora_valida
    assert [hora_valida(x) for x in ("20:30", "8:5", "0830", "20.30", "24:00", "abc", "")] ==         ["20:30", "08:05", "08:30", "20:30", "", "", ""]
    esp = Espectaculo.cargar(RUTA_DEMO)
    esp.secuencia = []
    esp.agregar_cue(tipo="sonido", sonido=POR_NOMBRE["Campana de anuncio"]["id"], continuar="hora", hora="20:30")
    esp.agregar_cue(tipo="sonido", sonido=POR_NOMBRE["Aplausos"]["id"], continuar="hora", hora="99:99")
    assert esp.secuencia[1]["continuar"] == "manual"  # hora inválida: queda con GO
    rep = Reproductor(config.Ajustes())
    rep.principal = nuevo_mezclador()
    sec = Secuencia(rep)
    sec.usar(esp)
    ahora = [dt.datetime(2026, 12, 6, 20, 29, 30)]
    sec.reloj = lambda: ahora[0]
    assert sec.tick() is None and abs(sec.falta_hora() - 30) < 0.01
    ahora[0] = dt.datetime(2026, 12, 6, 20, 30, 5)
    assert sec.tick()["id"] == esp.secuencia[0]["id"] and sec.actual == 1
    sec.seleccionar(0)                     # el operador vuelve a la cue: ya salió hoy, no se repite sola
    assert sec.tick() is None
    sec.reiniciar()
    sec._horas.clear()
    ahora[0] = dt.datetime(2026, 12, 6, 20, 45, 0)   # llegó tarde a esa cue: espera a GO
    assert sec.tick() is None and sec.falta_hora() is None and sec.actual == 0


@prueba("Análisis: forma de onda y picos")
def _():
    datos = analisis.analizar(POR_NOMBRE["Tono de prueba 1 kHz"]["archivo"])
    assert len(datos["onda"]) <= analisis.PUNTOS_ONDA and max(datos["onda"]) == 1.0
    assert abs(datos["pico_db"] + 12) < 0.3, datos["pico_db"]
    assert abs(datos["duracion"] - 6.0) < 0.01


@prueba("Paquete: exportar e importar en otra carpeta")
def _():
    esp = Espectaculo.cargar(RUTA_DEMO)
    paquete = os.path.join(DATOS, "demo.gtpack")
    omitidos = esp.exportar_paquete(paquete)
    assert not omitidos and os.path.getsize(paquete) > 100000
    copia = Espectaculo.importar_paquete(paquete, os.path.join(DATOS, "importado"))
    assert not copia.faltantes(), copia.faltantes()
    assert copia.resumen()["sonidos"] == esp.resumen()["sonidos"] and len(copia.secuencia) == len(esp.secuencia)
    assert all(s["archivo"].startswith(os.path.join(DATOS, "importado")) for _, s in copia.sonidos())


@prueba("Mover pads: intercambio dentro del banco y a otro banco")
def _():
    esp = Espectaculo.cargar(RUTA_DEMO)
    a = esp.en_posicion(0, 0)
    b = esp.en_posicion(0, 1)
    esp.mover(a["id"], 0, 1)
    assert esp.en_posicion(0, 1) is a and esp.en_posicion(0, 0) is b
    esp.mover_a_banco(a["id"], 1)
    assert esp.ubicacion(a["id"])[0] == 1
    esp.configurar_banco(1, columnas=2, filas=1)
    assert all(s["pos"] < esp.capacidad(1) for s in esp.bancos[1]["sonidos"])


@prueba("Reubicar archivos que faltan")
def _():
    esp = Espectaculo.cargar(RUTA_DEMO)
    sonido = esp.en_posicion(0, 0)
    original = sonido["archivo"]
    sonido["archivo"] = os.path.join(DATOS, "no_existe", os.path.basename(original))
    assert esp.faltantes()
    assert esp.reubicar(os.path.dirname(original)) >= 1 and not esp.faltantes()


@prueba("Formatos: MP3, OGG y FLAC se leen igual que WAV")
def _():
    datos = tono(1.0)
    carpeta = os.path.join(DATOS, "formatos")
    os.makedirs(carpeta, exist_ok=True)
    for ext, formato in (("flac", "FLAC"), ("ogg", "OGG"), ("mp3", "MP3")):
        ruta = os.path.join(carpeta, f"tono.{ext}")
        sf.write(ruta, datos, SR, format=formato)
        cargado = analisis.cargar(ruta, 44100)
        assert abs(len(cargado) - 44100) < 2000, (ext, len(cargado))


@prueba("Deshacer y rehacer: quitar, mover, renombrar y editar la secuencia")
def _():
    from globtune.historial import Historial
    esp = Espectaculo.cargar(RUTA_DEMO)
    h = Historial(esp)
    assert not h.puede_deshacer and not h.puede_rehacer
    a = esp.en_posicion(0, 0)
    total = esp.resumen()["sonidos"]
    esp.quitar_sonido(a["id"])
    assert h.registrar("Quitar pad")
    assert not h.registrar("Nada")  # sin cambios no se anota
    esp.nombre = "Otro nombre"
    h.registrar("Renombrar")
    cue = esp.agregar_cue(tipo="detener_todo")
    h.registrar("Agregar cue")
    assert h.proximo_deshacer() == "Agregar cue"
    assert h.deshacer() == "Agregar cue" and all(c["id"] != cue["id"] for c in esp.secuencia)
    assert h.deshacer() == "Renombrar" and esp.nombre == "Demostración"
    assert h.deshacer() == "Quitar pad" and esp.resumen()["sonidos"] == total
    assert esp.sonido(a["id"]) is not None and not h.puede_deshacer
    assert h.rehacer() == "Quitar pad" and esp.sonido(a["id"]) is None
    esp.mover(esp.en_posicion(0, 1)["id"], 0, 7)
    h.registrar("Mover")
    assert not h.puede_rehacer  # un cambio nuevo borra lo que se podía rehacer
    for _ in range(Historial().limite + 20):
        esp.notas += "x"
        h.registrar()
    assert len(h._atras) == h.limite + 1


@prueba("Registro del evento: CSV por día que abre Excel")
def _():
    from globtune.registro import Registro, leer
    reg = Registro(os.path.join(DATOS, "registros"))
    reg.anotar("disparo", "Aplausos", "C:/x/aplausos.wav", "Tecla Q", espectaculo="Demo")
    reg.anotar("detener_todo", origen="Esc")
    reg.esperar()
    with open(reg.archivo(), "rb") as f:
        assert f.read(3) == b"\xef\xbb\xbf"  # BOM: Excel reconoce los acentos
    filas = leer(reg.archivo())
    assert len(filas) == 2 and filas[0][2] == "Disparo" and filas[0][4] == "aplausos.wav", filas
    assert filas[1][2] == "Detener todo" and len(reg.recientes) == 2


@prueba("Sonoridad (LUFS): tono de referencia, mono, -10 dB y silencio")
def _():
    from globtune.analisis import Sonoridad
    t = np.arange(3 * SR) / SR
    seno = (0.5 * np.sin(2 * np.pi * 1000 * t)).astype(np.float32)
    medidor = Sonoridad(SR)
    for i in range(0, len(seno), 7000):  # de a bloques irregulares, como al leer un archivo
        medidor.agregar(np.stack([seno[i:i + 7000]] * 2, axis=1))
    estereo = medidor.integrada()
    assert abs(estereo - (-6.02)) < 0.2, estereo  # 1 kHz a -6 dBFS en L y R ≈ -6,0 LUFS
    mono = Sonoridad(SR)
    mono.agregar(seno[:, None])  # mono suena por los dos lados: mide lo mismo
    assert abs(mono.integrada() - estereo) < 0.05
    ruido = np.random.default_rng(1).standard_normal((2 * SR, 2)).astype(np.float32) * 0.1
    fuerte, suave = Sonoridad(SR), Sonoridad(SR)
    fuerte.agregar(ruido)
    suave.agregar(ruido * db_a_lineal(-10))
    assert abs((fuerte.integrada() - suave.integrada()) - 10) < 0.05
    silencio = Sonoridad(SR)
    silencio.agregar(np.zeros((SR, 2), np.float32))
    assert silencio.integrada() is None
    datos = analisis.analizar(POR_NOMBRE["Aplausos"]["archivo"])
    assert datos["version"] == analisis.VERSION_ANALISIS and -40 < datos["lufs"] < 0, datos.get("lufs")


@prueba("Igualar volúmenes: referencia en LUFS sin pasar de -1 dBFS")
def _():
    g, limitada = analisis.ganancia_igualada({"lufs": -20.0, "pico_db": -10.0}, -16.0)
    assert (g, limitada) == (4.0, False)
    g, limitada = analisis.ganancia_igualada({"lufs": -20.0, "pico_db": -3.0}, -16.0)  # el pico frena en -1
    assert (g, limitada) == (2.0, True)
    g, _ = analisis.ganancia_igualada({"lufs": -8.0, "pico_db": -0.1}, -16.0)  # muy fuerte: baja
    assert g == -8.0
    g, _ = analisis.ganancia_igualada({"lufs": None, "pico_db": -30.0}, -16.0)  # casi silencio: solo el pico
    assert g == 12.0
    # Con la demostración: después de igualar, todos quedan cerca de la referencia (o frenados por el pico).
    for nombre in ("Aplausos", "Campana de anuncio", "Respuesta correcta", "Música de fondo"):
        datos = analisis.analizar(POR_NOMBRE[nombre]["archivo"])
        g, limitada = analisis.ganancia_igualada(datos, -16.0)
        assert datos["pico_db"] + g <= -0.95, nombre
        assert limitada or abs(datos["lufs"] + g - (-16.0)) < 0.1, (nombre, datos["lufs"], g)


@prueba("Demostración: trae una lista de música; una demo vieja la recibe una sola vez")
def _():
    lista = ESPECTACULO.listas[0]
    assert lista["nombre"] == "Cóctel" and len(lista["pistas"]) == 3, lista
    assert not ESPECTACULO.pistas_faltantes(), ESPECTACULO.pistas_faltantes()
    from globtune.utils import guardar_json, leer_json
    datos = leer_json(RUTA_DEMO, {})
    datos.pop("listas")  # como la guardaba una versión anterior
    guardar_json(RUTA_DEMO, datos)
    demo.crear()
    listas = Espectaculo.cargar(RUTA_DEMO).listas
    assert len(listas) == 1, listas
    demo.crear()  # ya tiene la clave «listas»: no la vuelve a agregar
    listas = Espectaculo.cargar(RUTA_DEMO).listas
    assert len(listas) == 1, listas


@prueba("Lista de música: fundido cruzado, siguiente, fin sin repetir y «Detener todo»")
def _():
    from globtune.musica import ListaMusica
    carpeta = os.path.join(DATOS, "lista")
    os.makedirs(carpeta, exist_ok=True)
    rutas = []
    for i, f in enumerate((300, 400, 500)):
        ruta = os.path.join(carpeta, f"cancion {i + 1}.wav")
        sf.write(ruta, tono(2.0, f, 0.3), SR)
        rutas.append(ruta)
    esp = Espectaculo.cargar(RUTA_DEMO)
    lista = esp.agregar_lista("Cóctel")
    esp.agregar_pistas(lista["id"], rutas)
    esp.actualizar_lista(lista["id"], fundido=0.5, repetir=False)
    ajustes = config.Ajustes(os.path.join(DATOS, "config_lista.json"))
    rep = Reproductor(ajustes)
    rep.principal = nuevo_mezclador()
    musica = ListaMusica(rep)
    empezadas = []
    musica.al_cambiar = lambda _lista, pista: empezadas.append(pista["nombre"])
    assert musica.reproducir(lista)
    assert empezadas == ["Cancion 1"] and musica.voz.musica  # baja sola con los anuncios
    cruces = 0
    for _ in range(int(7.0 * SR / BLOQUE)):  # tres canciones de 2 s con fundidos de 0,5 s
        rep.principal._procesar(BLOQUE)
        if musica.tick():
            cruces += 1
            assert len(rep.principal.voces()) == 2  # la anterior baja mientras la nueva sube
    assert empezadas == ["Cancion 1", "Cancion 2", "Cancion 3"] and cruces == 2, empezadas
    assert not musica.activa  # sin repetir: terminó
    # Siguiente a mano y «Detener todo» corta la lista.
    esp.actualizar_lista(lista["id"], repetir=True)
    musica.reproducir(lista)
    mezclar(rep.principal, 0.3)
    musica.siguiente()
    assert musica.pista["nombre"] == "Cancion 2"
    # Desde una canción del medio: sigue la lista desde ahí (la 2 va seguida de la 3).
    musica.reproducir(lista, lista["pistas"][1]["id"])
    estado = musica.estado()
    assert (estado["numero"], estado["siguiente"]) == (2, "Cancion 3"), estado
    musica.anterior()
    assert musica.pista["nombre"] == "Cancion 1"
    rep.detener_todo(0.2)
    mezclar(rep.principal, 0.1)
    musica.tick()
    assert not musica.activa
    # Paquete con listas: las canciones viajan con el espectáculo.
    paquete = os.path.join(DATOS, "con_lista.gtpack")
    esp.exportar_paquete(paquete)
    copia = Espectaculo.importar_paquete(paquete, os.path.join(DATOS, "importado_lista"))
    assert len(copia.listas) == len(esp.listas) == 2 and not copia.pistas_faltantes(), copia.pistas_faltantes()


@prueba("Salidas por par: 3-4 suena solo en 3-4; sin esos canales, va a 1-2")
def _():
    m = nuevo_mezclador()
    m.canales = 4
    a = m.agregar(Voz(LectorMemoria(tono(1.0, 440, 0.4), SR), SR, canal=0))
    b = m.agregar(Voz(LectorMemoria(tono(1.0, 660, 0.4), SR), SR, canal=1))
    salida = mezclar(m, 0.5)
    assert salida.shape[1] == 4
    solo_a = mezclar_aparte(0.5, 440, canal=0, canales=4)
    solo_b = mezclar_aparte(0.5, 660, canal=1, canales=4)
    assert rms(solo_a[:, 2:]) == 0 and rms(solo_b[:, :2]) == 0 and rms(solo_b[:, 2:]) > 0.2
    assert np.allclose(salida, solo_a + solo_b, atol=1e-5)
    izquierda, derecha = m.leer_niveles()
    assert izquierda > 0.3 and derecha > 0.3
    assert a.viva and b.viva
    estereo = mezclar_aparte(0.5, 660, canal=3, canales=2)   # pide 7-8 en una tarjeta estéreo
    assert estereo.shape[1] == 2 and rms(estereo) > 0.2


@prueba("Fader de banco: baja solo los pads de ese banco y sin clics")
def _():
    m = nuevo_mezclador()
    m.buses = {"b1": db_a_lineal(-6.0)}
    m.agregar(Voz(LectorMemoria(tono(2.0, 440, 0.4), SR), SR, bus="b1"))
    con_bus = mezclar(m, 0.3)
    libre = mezclar_aparte(0.3, 440, canal=0, canales=2)
    assert abs(rms(con_bus) / rms(libre) - db_a_lineal(-6.0)) < 0.01, (rms(con_bus), rms(libre))
    m.buses = {"b1": 1.0}                       # el operador sube el fader de golpe
    salida = mezclar(m, 0.2)
    saltos = np.abs(np.diff(salida[:, 0])).max()
    assert saltos < 0.08, saltos               # la rampa evita el escalón (un tono a 0,5 salta ~0,03)
    rep = Reproductor(config.Ajustes())
    rep.principal = nuevo_mezclador()
    esp = Espectaculo.cargar(RUTA_DEMO)
    esp.volumen_banco(1, -9.0)
    rep.usar_bancos(esp.bancos)
    correcto = next(s for _, s in esp.sonidos() if s["nombre"] == "Respuesta correcta")
    _, voz = rep.disparar(correcto)
    assert voz.bus == esp.bancos[1]["id"], (voz.bus, esp.bancos[1]["id"])
    assert abs(rep.principal.buses[voz.bus] - db_a_lineal(-9.0)) < 1e-6
    rep.volumen_banco(voz.bus, 0.0)
    assert rep.principal.buses[voz.bus] == 1.0
    copia = Espectaculo(os.path.join(DATOS, "bancos.globtune"), esp.a_dict())
    assert copia.bancos[1]["ganancia_db"] == -9.0, copia.bancos[1]   # queda guardado en el espectáculo


@prueba("MIDI: notas, CC que sube, programa, nombres y luces")
def _():
    from globtune import midi
    if not midi.DISPONIBLE:
        raise RuntimeError("falta mido / python-rtmidi")
    import mido
    recibidos = []
    control = midi.ControlMidi(lambda clave, valor, dispara, puerto: recibidos.append((clave, valor, dispara)))
    control.simular(mido.Message("note_on", channel=0, note=60, velocity=100))
    control.simular(mido.Message("note_on", channel=0, note=60, velocity=0))      # soltar: no cuenta
    control.simular(mido.Message("note_off", channel=0, note=60))
    control.simular(mido.Message("control_change", channel=1, control=20, value=127))  # botón que sube
    control.simular(mido.Message("control_change", channel=1, control=20, value=0))
    control.simular(mido.Message("control_change", channel=1, control=20, value=100))  # sube otra vez
    control.simular(mido.Message("control_change", channel=1, control=20, value=110))  # sigue arriba: no dispara
    control.simular(mido.Message("program_change", channel=0, program=5))
    control.simular(mido.Message("clock"))
    assert recibidos == [("N1:60", 100, True), ("CC2:20", 127, True), ("CC2:20", 0, False), ("CC2:20", 100, True),
                         ("CC2:20", 110, False), ("PC1:5", 127, True)], recibidos
    assert midi.visible("N1:60") == "Nota Do4 · canal 1" and midi.corto("N1:60") == "Do4"
    assert midi.visible("CC2:20") == "CC 20 · canal 2" and midi.corto("CC2:20") == "CC20/2"
    assert midi.nombre_base("APC MINI 1") == "APC MINI" and midi.es_clave("PC16:127") and not midi.es_clave("X")
    # Luces: se manda solo lo que cambia.
    enviados = []

    class SalidaFalsa:
        def send(self, mensaje):
            enviados.append((mensaje.type, mensaje.bytes()))
    control.salidas = {"APC MINI": SalidaFalsa()}
    control.encender(["N1:60", "CC2:20"])
    control.encender(["N1:60"])
    control.encender(["N1:60"])
    assert sorted(enviados[:2]) == [("control_change", [0xB1, 20, 127]), ("note_on", [0x90, 60, 127])], enviados
    assert enviados[2:] == [("control_change", [0xB1, 20, 0])], enviados
    # Pads con MIDI en el espectáculo (y al duplicar no se copia).
    esp = Espectaculo.cargar(RUTA_DEMO)
    pad = esp.en_posicion(0, 0)
    esp.actualizar_sonido(pad["id"], midi="N1:36")
    assert esp.por_midi("N1:36")["id"] == pad["id"] and esp.por_midi("N1:37") is None


@prueba("Control remoto: PIN, intentos, estado y acciones desde el celular")
def _():
    import json as _json
    import urllib.error
    import urllib.request
    from globtune import remoto
    acciones = []
    servidor = remoto.ServidorRemoto(lambda accion, datos, cliente: acciones.append((accion, datos["id"], cliente)))
    assert servidor.iniciar("4321", puerto=18765) is None
    base = f"http://127.0.0.1:{servidor.puerto}"

    def pedir(ruta, cuerpo=None, token=None):
        datos = _json.dumps(cuerpo).encode() if cuerpo is not None else None
        pedido = urllib.request.Request(base + ruta, data=datos, method="POST" if datos else "GET",
                                        headers={"Content-Type": "application/json", "X-Token": token or ""})
        try:
            with urllib.request.urlopen(pedido, timeout=5) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")
    try:
        codigo, html = pedir("/")
        assert codigo == 200 and "GlobTune" in html and "/api/estado" in html
        assert pedir("/api/estado")[0] == 401                            # sin PIN no hay nada
        assert pedir("/api/entrar", {"pin": "0000"})[0] == 403
        codigo, cuerpo = pedir("/api/entrar", {"pin": "4321"})
        token = _json.loads(cuerpo)["token"]
        servidor.estructura = {"version": 1, "nombre": "Prueba", "bancos": []}
        servidor.estado = {"version": 1, "sonando": {}, "cue": None}
        codigo, cuerpo = pedir("/api/estado", token=token)
        assert codigo == 200 and _json.loads(cuerpo)["version"] == 1
        assert _json.loads(pedir("/api/espectaculo", token=token)[1])["nombre"] == "Prueba"
        assert servidor.necesita_estado() and servidor.clientes() == ["127.0.0.1"]
        assert pedir("/api/accion", {"accion": "disparar", "id": "s123"}, token)[0] == 200
        assert pedir("/api/accion", {"accion": "borrar_todo"}, token)[0] == 400   # solo acciones conocidas
        assert acciones == [("disparar", "s123", "127.0.0.1")], acciones
        # Cinco PIN equivocados seguidos: espera aunque después acierte.
        for _ in range(remoto.INTENTOS):
            pedir("/api/entrar", {"pin": "1111"})
        codigo, cuerpo = pedir("/api/entrar", {"pin": "4321"})
        assert codigo == 403 and "espera" in cuerpo, cuerpo
        # Nuevo PIN: los que habían entrado quedan afuera.
        servidor.cambiar_pin("9999")
        assert pedir("/api/estado", token=token)[0] == 401
    finally:
        servidor.detener()


@prueba("Vigilancia de la salida: detecta una tarjeta que dejó de pedir audio")
def _():
    class StreamFalso:
        active = True
    m = nuevo_mezclador()
    assert not m.en_falla  # sin stream (reloj silencioso) nunca está «en falla»
    m._stream = StreamFalso()
    m._ultimo_callback = time.monotonic()
    assert not m.en_falla
    m._ultimo_callback -= 2.0
    assert m.en_falla
    m._ultimo_callback = time.monotonic()
    m._termino()
    assert m.caido and m.en_falla
    m._stream = None


if "--sonido" in sys.argv:
    @prueba("Salida real: si la tarjeta se corta, lo que suena sigue sin empezar de nuevo")
    def _():
        os.environ.pop("GLOBTUNE_SIN_AUDIO", None)
        config.SIN_AUDIO = False
        ajustes = config.Ajustes(os.path.join(DATOS, "config_real.json"))
        rep = Reproductor(ajustes)
        rep.iniciar()
        assert not rep.principal.sin_salida, rep.principal.error
        sr = rep.frecuencia
        voz = rep.principal.agregar(Voz(LectorMemoria(tono(3.0, 660, 0.02), sr), sr, fade_entrada=0.05,
                                        fade_salida=0.2, duracion=3.0))
        time.sleep(0.4)
        antes = voz.posicion
        rep.principal._stream.abort()  # como si se desconectara: PortAudio deja de pedir audio
        time.sleep(0.1)
        assert rep.principal.en_falla
        rep.vigilar()
        time.sleep(0.4)
        assert rep.principal.activo and not rep.principal.en_falla
        assert voz.estado == "sonando" and voz.posicion > antes + 0.2, (voz.estado, antes, voz.posicion)
        voz.detener()
        time.sleep(0.3)
        rep.cerrar()

    @prueba("Salida real: abre el dispositivo y suena un tono corto")
    def _():
        os.environ.pop("GLOBTUNE_SIN_AUDIO", None)
        config.SIN_AUDIO = False
        m = Mezclador("real")
        assert m.abrir(), m.error
        print(f"        {m.dispositivo['nombre']} · {m.dispositivo['api_corta']} · {m.frecuencia} Hz · "
              f"latencia {m.latencia * 1000:.0f} ms")
        m.agregar(Voz(LectorMemoria(tono(0.4, 880, 0.1), m.frecuencia), m.frecuencia, fade_entrada=0.02,
                      fade_salida=0.1, duracion=0.4))
        time.sleep(0.7)
        assert m.cuadros > 0
        m.cerrar()

fallas = [n for n, e in resultados if e is not None]
print(f"\n{len(resultados) - len(fallas)}/{len(resultados)} pruebas correctas", flush=True)
shutil.rmtree(DATOS, ignore_errors=True)
# os._exit: sin la limpieza final de Python, que hace que soxr (nanobind) avise de objetos «perdidos»
# de los hilos de lectura que siguen vivos (es inofensivo).
os._exit(1 if fallas else 0)
