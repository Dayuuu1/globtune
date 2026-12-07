"""Control remoto desde el celular o una tablet por la red del lugar (Wi-Fi o cable).

GlobTune sirve una página pequeña en la red local: en el celular se ven los pads de cada banco,
GO con la cue que sigue, «Detener todo», «Pausar todo» y la música de fondo. Para entrar hace
falta el PIN (el código QR ya lo lleva). Solo responde a equipos de la red local; nada sale a
internet. Cambiar el PIN desconecta a todos los que habían entrado.
"""

import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .remoto_pagina import PAGINA

PUERTO = 8765
INTENTOS = 5            # PIN incorrecto: después de tantos intentos seguidos, esa IP espera
ESPERA_BLOQUEO = 30.0
VISTO_RECIENTE = 6.0    # un celular cuenta como conectado si consultó en estos segundos
MAXIMO_CUERPO = 4096
ACCIONES = {"disparar", "detener", "go", "detener_todo", "pausar_todo", "musica_pausar", "musica_siguiente"}


def nuevo_pin():
    return f"{secrets.randbelow(10000):04d}"


def ip_local():
    """La IP de este equipo en la red local (la que el celular tiene que usar)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))  # UDP sin enviar nada: solo elige la interfaz de salida
            ip = s.getsockname()[0]
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _es_local(ip):
    try:
        direccion = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return direccion.is_private or direccion.is_loopback or direccion.is_link_local


class ServidorRemoto:
    def __init__(self, al_accion):
        """`al_accion(accion, datos, cliente)` se llama desde un hilo del servidor."""
        self.al_accion = al_accion
        self.pin = ""
        self.puerto = None
        self.error = None
        self.estructura = {"version": 0}   # bancos y pads (cambia poco); lo arma la app
        self.estado = {}                   # lo que suena ahora (cambia todo el tiempo); lo arma la app
        self.consultado = 0.0              # última consulta de algún celular (para no armar estados en vano)
        self._tokens = {}                  # token → {"ip", "visto"}
        self._fallos = {}                  # ip → (intentos, bloqueado hasta)
        self._servidor = None
        self._candado = threading.Lock()

    @property
    def activo(self):
        return self._servidor is not None

    def iniciar(self, pin, puerto=PUERTO):
        """Abre el servidor (prueba los 10 puertos siguientes si ese está ocupado). Devuelve un error o None."""
        self.detener()
        self.pin = str(pin)
        for candidato in range(puerto, puerto + 10):
            try:
                servidor = ThreadingHTTPServer(("0.0.0.0", candidato), _Manejador)
            except OSError:
                continue
            servidor.daemon_threads = True
            servidor.remoto = self
            self._servidor = servidor
            self.puerto = candidato
            self.error = None
            threading.Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True,
                             name="GlobTune-remoto").start()
            return None
        self.error = f"No se pudo abrir el control remoto: los puertos {puerto} a {puerto + 9} están ocupados"
        return self.error

    def detener(self):
        servidor, self._servidor = self._servidor, None
        if servidor is not None:
            def cerrar():
                servidor.shutdown()
                servidor.server_close()
            threading.Thread(target=cerrar, daemon=True).start()
        with self._candado:
            self._tokens.clear()

    def cambiar_pin(self, pin):
        self.pin = str(pin)
        with self._candado:
            self._tokens.clear()  # todos tienen que volver a entrar

    def direccion(self):
        return f"http://{ip_local()}:{self.puerto}/" if self.activo else ""

    def enlace(self):
        """Dirección con el PIN (para el código QR): el celular entra sin escribirlo."""
        return f"{self.direccion()}#pin={self.pin}" if self.activo else ""

    def clientes(self):
        ahora = time.monotonic()
        with self._candado:
            return sorted({d["ip"] for d in self._tokens.values() if ahora - d["visto"] < VISTO_RECIENTE})

    def necesita_estado(self):
        return self.activo and time.monotonic() - self.consultado < VISTO_RECIENTE

    # ── Usado por el manejador (hilos del servidor) ──

    def entrar(self, ip, pin):
        ahora = time.monotonic()
        with self._candado:
            intentos, hasta = self._fallos.get(ip, (0, 0.0))
            if hasta > ahora:
                return None, f"Demasiados intentos: espera {int(hasta - ahora) + 1} s"
            if not self.pin or not hmac.compare_digest(str(pin or ""), self.pin):
                intentos += 1
                self._fallos[ip] = (0, ahora + ESPERA_BLOQUEO) if intentos >= INTENTOS else (intentos, 0.0)
                return None, "PIN incorrecto"
            self._fallos.pop(ip, None)
            token = secrets.token_hex(16)
            self._tokens[token] = {"ip": ip, "visto": ahora}
            if len(self._tokens) > 50:  # celulares viejos que no volvieron
                for viejo, _ in sorted(self._tokens.items(), key=lambda x: x[1]["visto"])[:10]:
                    self._tokens.pop(viejo, None)
            return token, None

    def validar(self, token):
        with self._candado:
            datos = self._tokens.get(token or "")
            if datos is None:
                return None
            datos["visto"] = time.monotonic()
            self.consultado = datos["visto"]
            return datos["ip"]


class _Manejador(BaseHTTPRequestHandler):
    server_version = "GlobTune"
    sys_version = ""

    def log_message(self, *args):
        pass  # sin ruido en la consola

    @property
    def remoto(self):
        return self.server.remoto

    def _responder(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
        if isinstance(cuerpo, (dict, list)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))
        datos = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if tipo.startswith("text/html"):
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; "
                                                        "script-src 'unsafe-inline'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(datos)

    def _permitido(self):
        if _es_local(self.client_address[0]):
            return True
        self._responder(403, {"error": "Solo desde la red local"})
        return False

    def _cliente(self):
        ip = self.remoto.validar(self.headers.get("X-Token"))
        if ip is None:
            self._responder(401, {"error": "Hace falta el PIN"})
        return ip

    def _cuerpo(self):
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = 0
        if largo <= 0 or largo > MAXIMO_CUERPO:
            return {}
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}
        return datos if isinstance(datos, dict) else {}

    def do_GET(self):
        if not self._permitido():
            return
        ruta = self.path.split("?", 1)[0]
        if ruta in ("/", "/index.html"):
            self._responder(200, PAGINA, "text/html; charset=utf-8")
        elif ruta == "/api/estado":
            if self._cliente() is not None:
                self._responder(200, self.remoto.estado)
        elif ruta == "/api/espectaculo":
            if self._cliente() is not None:
                self._responder(200, self.remoto.estructura)
        elif ruta == "/favicon.ico":
            self._responder(204, b"", "image/x-icon")
        else:
            self._responder(404, {"error": "No existe"})

    def do_POST(self):
        if not self._permitido():
            return
        ruta = self.path.split("?", 1)[0]
        datos = self._cuerpo()
        if ruta == "/api/entrar":
            token, error = self.remoto.entrar(self.client_address[0], datos.get("pin"))
            if token:
                self._responder(200, {"token": token})
            else:
                self._responder(403, {"error": error})
        elif ruta == "/api/accion":
            ip = self._cliente()
            if ip is None:
                return
            accion = datos.get("accion")
            if accion not in ACCIONES:
                self._responder(400, {"error": "Acción desconocida"})
                return
            try:
                self.remoto.al_accion(accion, {"id": str(datos.get("id") or "")[:40]}, ip)
            except Exception:
                self._responder(500, {"error": "No se pudo"})
                return
            self._responder(200, {"ok": True})
        else:
            self._responder(404, {"error": "No existe"})
