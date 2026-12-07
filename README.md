# GlobTune para Windows

Programa para lanzar efectos de sonido en eventos en vivo (concursos, graduaciones, obras, conferencias,
fiestas), hecho con [Flet](https://flet.dev) (Python + Flutter) con la misma estructura que ShowPDF
(`../showpdf`). Cada sonido es un **pad** que se dispara con un clic, una tecla, un controlador MIDI o el
celular; los pads se ordenan en **bancos** y, si el evento tiene guion, una **secuencia de cues** se avanza con
la barra espaciadora (GO). La música de fondo va en **listas** con fundido cruzado. Funciona sin internet.
Primero va la versión de escritorio; la de Android vendrá después sobre el mismo motor (`src/globtune/`).

- Motor de audio propio: **sounddevice** (PortAudio: WASAPI, MME, DirectSound, WDM-KS) + mezcla con **numpy**,
  lectura con **soundfile** (libsndfile: WAV, MP3, OGG, FLAC, AIFF) y remuestreo con **soxr**.
- Interfaz en **Flet 1.0.5**; teclas globales con **pynput**; MIDI con **mido** + **python-rtmidi**; código QR
  con **segno**.

## Funciones

**Inicio** (`src/escritorio/pagina_inicio.py`, `src/globtune/biblioteca.py`)
- La app arranca en la **biblioteca de espectáculos**: los recientes y los de `Documentos\GlobTune\Espectáculos`,
  cada uno con una portada que dibuja en miniatura su primer banco de pads, cantidad de sonidos, bancos y listas,
  fecha de modificación y aviso si faltan archivos; búsqueda y orden por fecha o nombre.
- El espectáculo abierto, con **Continuar**, exportar paquete, renombrar, guardar como y sus **notas del evento**.
- **Nuevo espectáculo** crea su carpeta y lo abre en el Escenario con los **primeros pasos** (cargar audios o una
  carpeta, música de fondo, secuencia). Si la app se abrió con doble clic en un archivo o el show quedó
  bloqueado, arranca directo en el Escenario.
- La primera vez muestra una **introducción** de seis pasos (`src/escritorio/bienvenida.py`), que se vuelve a
  ver desde Ayuda.

**Ayuda** (`src/escritorio/pagina_ayuda.py`)
- **Soporte y sugerencias**: «Reportar un error» y «Enviar una sugerencia» abren el correo con un mensaje listo
  para completar (versión, Windows y salida de audio incluidas) dirigido a **mmichaeldeyvis@gmail.com**; también
  se puede copiar la dirección.
- Primeros pasos con accesos directos, todos los atajos de teclado, preguntas frecuentes (no suena nada, formatos,
  dónde se guarda, llevar a otra PC, archivos faltantes, celular, SmartScreen) y «Acerca de» con las licencias de
  terceros.

**Escenario** (`src/escritorio/escenario.py`)
- Grilla de pads de colores por banco (de 2×1 a 10×8), con nombre, tecla, tiempo, barra de avance y estado:
  sonando (brilla), en pausa, varias voces (×2), música atenuada, en bucle, MIDI, par de salida, archivo faltante.
- **En vivo**: el pad suena al apoyar el clic. **Edición** (Ctrl+E): clic para editar, arrastrar para mover o
  cambiar de banco, clic en un hueco para agregar audio.
- **Deshacer / Rehacer** (Ctrl+Z / Ctrl+Y) de todo lo que cambia el espectáculo (hasta 100 pasos), con el nombre
  del cambio en el botón.

**Cada pad** (`src/escritorio/editor.py`)
- Forma de onda con recorte de inicio y fin, volumen con la **sonoridad medida en LUFS** e **Igualar** (lleva el
  pad a la referencia sin pasar de -1 dBFS de pico), balance, fundidos, bucle, notas y color.
- Modo al disparar: **Reiniciar**, **Play / Stop**, **Play / Pausa** o **Superponer**; **grupo exclusivo**;
  **Música de fondo** y **Anuncio** (la música baja sola mientras suena un anuncio).
- Tecla rápida, **MIDI** con «Aprender» (toca el botón del controlador) y **Sale por** (par de canales).

**Sonidos** (`src/escritorio/pagina_sonidos.py`, `src/escritorio/igualar.py`)
- Lista con buscador, filtros y orden. **Igualar volúmenes**: mide todos los pads (ITU-R BS.1770, como la radio
  y el streaming) y propone el volumen de cada uno para una referencia de -14 a -24 LUFS; se puede elegir qué
  pads cambian y se deshace con Ctrl+Z.

**Música de fondo** (`src/escritorio/pagina_musica.py`, `src/globtune/musica.py`)
- Listas de canciones (cóctel, cena, baile) que suenan solas con **fundido cruzado** (0 a 12 s), en orden o
  aleatorio, con o sin repetir, con volumen y salida propios. Bajan solas con los anuncios.
- Reproductor con anterior, play/pausa, siguiente y detener con fundido; mini reproductor en el panel en vivo.
- Cues de la secuencia que empiezan o detienen una lista.

**Secuencia** (`src/escritorio/pagina_secuencia.py`, `src/globtune/secuencia.py`)
- Cues: reproducir o detener un sonido, empezar o detener una lista de música, detener todo; con nota.
- Cada cue arranca **con GO**, **junto con la anterior**, **al terminar la anterior** (más una espera) o **a una
  hora** del reloj (por ejemplo, la música de ingreso a las 19:30), con cuenta regresiva en el panel.

**Panel en vivo** (`src/escritorio/panel_vivo.py`): lo que suena con avance, pausa y stop por voz, música de fondo,
siguiente cue con GO, volumen general, **faders por banco** (botón ajustes de la tarjeta), vúmetros, aviso del
limitador, **Pausar todo** y **DETENER TODO** (Esc). La barra de estado muestra la salida, el respaldo y el
bloqueo.

**Show en vivo**
- **Revisión antes del show**: archivos que faltan o no se leen (también las canciones), carga en memoria,
  salidas principal, de respaldo y de pre-escucha, canales, volumen, teclas repetidas, MIDI, control remoto,
  secuencia y bloqueo, en un solo diálogo con acciones para resolver cada punto.
- **Bloqueo del show** (Ctrl+L) con PIN opcional: solo se puede disparar, usar la secuencia y el volumen; no se
  edita ni se cierra la app sin desbloquear.
- **Salida de respaldo**: si la interfaz de audio se desconecta, lo que suena pasa a la de respaldo sin empezar
  de nuevo; si no hay ninguna, se reintenta cada 3 s.
- **Registro del evento**: un CSV por día en `Documentos\GlobTune\Registros` (qué sonó, cuándo y cómo se disparó:
  clic, tecla, MIDI, celular, GO), que abre Excel; para el informe al cliente y la declaración de música.

**Controles externos** (`src/globtune/midi.py`, `src/globtune/remoto.py`, `src/escritorio/ajustes_control.py`)
- **Controlador MIDI** (APC, LPD, teclados, pedaleras): cada pad se asigna con «Aprender»; acciones para GO,
  Detener todo, Pausar, bancos y música; un fader o perilla para el volumen general. Enciende las luces del
  controlador mientras suena el pad y se reconecta solo si se desenchufa.
- **Control desde el celular o una tablet**: GlobTune sirve una página en la red local con los pads de cada banco,
  GO, Pausar, Detener todo y la música. Se entra con un **PIN** (el código QR de Ajustes ya lo trae), solo
  responde a equipos de la red local y tras 5 PIN equivocados hace esperar 30 s. Cambiar el PIN desconecta a
  todos.

**Audio** (`src/globtune/audio.py`, `src/globtune/reproductor.py`)
- Salida principal, **pre-escucha** en otra salida (auriculares) y salida de respaldo.
- **Varios canales**: con una interfaz de 4, 6 u 8 salidas, cada pad o lista va a su par (1-2 sala, 3-4
  monitores…, con nombres); si la tarjeta tiene menos canales, todo suena por 1-2.
- Frecuencia automática, 44,1 o 48 kHz; latencia Baja / Normal / Segura; WASAPI exclusivo opcional; limitador
  suave a -1 dBFS; los sonidos cortos se precargan en memoria y los largos se leen del disco en un hilo aparte.

**Espectáculos** (`src/globtune/espectaculo.py`)
- Carpeta con `nombre.globtune` (JSON) y sus audios, con rutas relativas; se guarda solo a cada cambio.
- **Paquete `.gtpack`** con todos los audios (también las canciones de las listas) para llevarlo a otra PC.
- Notas, **Buscar faltantes** y una **demostración** con efectos y una lista de música sintetizados
  (`src/globtune/demo.py`).

**Teclado**

| Tecla | Acción |
|---|---|
| Esc / Shift+Esc | Detener todo con fundido / cortar al instante |
| Espacio | GO: siguiente cue |
| Ctrl+P | Pausar o reanudar todo |
| Ctrl+E | Modo edición |
| Ctrl+Z / Ctrl+Y | Deshacer / rehacer |
| Ctrl+L | Bloquear o desbloquear el show |
| Ctrl+1 … Ctrl+9, RePág / AvPág | Cambiar de banco |
| F11 | Pantalla completa |

Las teclas no se disparan mientras escribes en un campo o hay un diálogo abierto, y una tecla mantenida no
repite el disparo. Con **Atajos globales** (Ajustes) los pads responden aunque la ventana activa sea otra.

## Estructura

```
src/main.py            Punto de entrada (Flet)
src/globtune/          Motor sin interfaz: config, utils, analisis (lectura, caché, LUFS), audio (mezclador
                       multicanal), reproductor, espectaculo, secuencia, musica, historial, registro, midi,
                       remoto (+ remoto_pagina), atajos, licencias, demo, biblioteca
src/escritorio/        Interfaz: app, pagina_inicio, bienvenida, escenario, editor, pagina_secuencia,
                       pagina_musica, pagina_sonidos, igualar, pagina_ajustes, ajustes_control, pagina_ayuda,
                       revision, panel_vivo, estilo, animaciones
src/assets/            Ícono de la app (lo genera arte/generar_arte.py)
arte/                  Logo en SVG + script que lo convierte a PNG e ICO
pruebas/               prueba_motor.py (motor) y capturas.py (interfaz de extremo a extremo)
build_windows.ps1      Compila el .exe y lo deja en dist\ con LICENCIAS-TERCEROS.txt
```

Los ajustes y la caché de análisis quedan en `%APPDATA%\GlobTune`; los espectáculos nuevos, en
`Documentos\GlobTune\Espectáculos`, y los registros del evento, en `Documentos\GlobTune\Registros`.

## Probar en la PC

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe flet==1.0.5 flet-cli==1.0.5 flet-desktop==1.0.5 flet-web==1.0.5 numpy==2.5.5 sounddevice==0.5.6 soundfile==0.14.0 soxr==1.2.0 pynput==1.8.2 mido==1.3.3 python-rtmidi==1.5.8 segno==1.6.6 pillow playwright pyflakes
.venv\Scripts\flet.exe run src\main.py                  # la app en una ventana
.venv\Scripts\python.exe pruebas\prueba_motor.py         # motor sin tarjeta de sonido (mezcla, LUFS, listas, MIDI, remoto…)
.venv\Scripts\python.exe pruebas\prueba_motor.py --sonido   # además, prueba la salida real (tono corto y respaldo)
.venv\Scripts\python.exe pruebas\capturas.py            # capturas de todas las pantallas en pruebas\capturas\
```

`pruebas/capturas.py` abre la app en modo web con Edge (1440×900), con la demostración y el mezclador en
silencio, recorre las pantallas, abre la página del celular (390×844) y toca un pad para comprobar que suena en
la app, y avisa si alguna pantalla lanza un error en Python. Con `GLOBTUNE_SIN_AUDIO=1` la app arranca sin
abrir la tarjeta de sonido.

## Compilar e instalador

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1                  # .exe, .zip e instalador en dist\
powershell -ExecutionPolicy Bypass -File build_windows.ps1 -SoloInstalador  # rehace solo el instalador
```

Deja en `dist\` la carpeta `GlobTune-<versión>\` (se copia y se abre `GlobTune.exe`, sin instalar), el mismo
contenido en un `.zip` y **`GlobTune-<versión>-instalador.exe`** (Inno Setup 6, script en
`instalador/GlobTune.iss`). El instalador se puede usar sin permisos de administrador (solo para ese usuario) o
para todos; crea los accesos directos, asocia los `.globtune` y `.gtpack` a GlobTune (doble clic los abre), trae
desinstalador y, instalado para todos, ofrece abrir el firewall en redes privadas para el control remoto. Al
desinstalar no se borran espectáculos, registros ni ajustes.

Necesita Visual Studio Build Tools 2022 (C++), Flutter en `D:\android-tools\flutter`, Inno Setup 6 y que
Flutter pueda crear enlaces simbólicos: **Modo de programador** de Windows activado (Configuración › Sistema ›
Para programadores) o la consola abierta como administrador; el script avisa si falta. La versión sale de
`APP_VERSION` en `src/globtune/config.py`. Mientras el instalador no esté firmado con un certificado de firma de
código, Windows SmartScreen muestra «Windows protegió tu PC» la primera vez (Más información › Ejecutar de todas
formas).

## Soporte

Errores y sugerencias: **mmichaeldeyvis@gmail.com** (en la app: Ayuda › Reportar un error).

## Consejos para el evento

- Antes de empezar: **Revisar** (barra superior del Escenario) y, si todo está bien, **Bloquear y empezar**.
- Configura una **salida de respaldo** (por ejemplo, la tarjeta de la PC) si usas una interfaz USB.
- Usa **Latencia Normal** salvo que la PC sea muy justa (Segura) o tengas una interfaz dedicada (Baja o WASAPI
  exclusivo).
- **Igualar volúmenes** una vez con todos los audios cargados: después todos los pads suenan parejos.
- Para el celular, la PC y el teléfono tienen que estar en la misma red Wi-Fi (o la PC por cable al mismo
  router).
- Exporta un **paquete .gtpack** y llévalo en un USB: trae todos los audios y canciones.
