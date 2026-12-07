"""Componentes de terceros que GlobTune usa y sus licencias (para «Acerca de» y el paquete de instalación).

Las bibliotecas LGPL (libsndfile, libsoxr y pynput) se usan sin modificar y se cargan como
bibliotecas dinámicas o módulos aparte: quien quiera puede reemplazarlas por otra versión
compatible, como piden esas licencias.
"""

COMPONENTES = [  # nombre, para qué, licencia, sitio
    ("Python", "Lenguaje de la aplicación", "PSF License 2.0", "https://www.python.org"),
    ("Flet", "Interfaz", "Apache-2.0", "https://flet.dev"),
    ("Flutter", "Motor de la interfaz", "BSD-3-Clause", "https://flutter.dev"),
    ("NumPy", "Mezcla en tiempo real", "BSD-3-Clause (y 0BSD, MIT, Zlib, CC0-1.0 en partes)", "https://numpy.org"),
    ("PortAudio", "Salida de audio", "MIT", "https://www.portaudio.com"),
    ("python-sounddevice", "Salida de audio desde Python", "MIT",
     "https://github.com/spatialaudio/python-sounddevice"),
    ("libsndfile", "Lectura de WAV, MP3, OGG, FLAC y AIFF", "LGPL-2.1-or-later",
     "https://github.com/libsndfile/libsndfile"),
    ("python-soundfile", "Lectura de audio desde Python", "BSD-3-Clause", "https://github.com/bastibe/python-soundfile"),
    ("libsoxr / python-soxr", "Cambio de frecuencia de muestreo", "LGPL-2.1-or-later",
     "https://github.com/dofuuz/python-soxr"),
    ("cffi", "Puente con las bibliotecas de audio", "MIT-0", "https://cffi.readthedocs.io"),
    ("pynput", "Teclas rápidas globales", "LGPL-3.0", "https://github.com/moses-palmer/pynput"),
    ("mido", "Mensajes MIDI", "MIT", "https://github.com/mido/mido"),
    ("RtMidi / python-rtmidi", "Puertos MIDI", "MIT", "https://github.com/SpotlightKid/python-rtmidi"),
    ("segno", "Código QR del control remoto", "BSD-3-Clause", "https://github.com/heuer/segno"),
]

AVISO_LGPL = ("libsndfile, libsoxr y pynput se distribuyen bajo la licencia LGPL: se usan sin modificar, como "
              "bibliotecas dinámicas, y pueden reemplazarse por otra versión compatible. Sus textos de licencia y "
              "códigos fuente están en los sitios indicados.")


def texto():
    """Aviso de licencias en texto plano (para LICENCIAS-TERCEROS.txt del paquete)."""
    lineas = ["GlobTune usa los siguientes componentes de terceros:", ""]
    for nombre, uso, licencia, sitio in COMPONENTES:
        lineas += [f"{nombre} — {uso}", f"  Licencia: {licencia}", f"  {sitio}", ""]
    lineas += [AVISO_LGPL, ""]
    return "\n".join(lineas)
