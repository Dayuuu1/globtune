"""Deshacer y rehacer los cambios del espectáculo.

Después de cada cambio se guarda una foto del espectáculo (bancos, pads, secuencia, nombre y
notas). Deshacer vuelve a la foto anterior; rehacer, a la siguiente. Las fotos son copias
profundas: un espectáculo de cientos de pads ocupa pocos kilobytes por foto.
"""

LIMITE = 100


class Historial:
    def __init__(self, espectaculo=None, limite=LIMITE):
        self.limite = limite
        self.espectaculo = None
        self._atras = []     # [(foto, descripción del cambio que llevó a esa foto)]
        self._adelante = []
        if espectaculo is not None:
            self.usar(espectaculo)

    def usar(self, espectaculo):
        """Empieza de cero con otro espectáculo (lo abierto antes no se puede deshacer)."""
        self.espectaculo = espectaculo
        self._atras = [(espectaculo.instantanea(), None)]
        self._adelante = []

    def registrar(self, descripcion=None):
        """Llamar después de cada cambio. Devuelve True si había algo nuevo que guardar."""
        if self.espectaculo is None:
            return False
        foto = self.espectaculo.instantanea()
        if self._atras and self._atras[-1][0] == foto:
            return False
        self._atras.append((foto, descripcion))
        if len(self._atras) > self.limite + 1:
            del self._atras[0]
        self._adelante.clear()
        return True

    @property
    def puede_deshacer(self):
        return len(self._atras) > 1

    @property
    def puede_rehacer(self):
        return bool(self._adelante)

    def proximo_deshacer(self):
        return self._atras[-1][1] if self.puede_deshacer else None

    def proximo_rehacer(self):
        return self._adelante[-1][1] if self._adelante else None

    def deshacer(self):
        """Vuelve al estado anterior. Devuelve la descripción de lo deshecho ("" si no la tenía) o None."""
        if not self.puede_deshacer:
            return None
        actual = self._atras.pop()
        self._adelante.append(actual)
        self.espectaculo.restaurar(self._atras[-1][0])
        return actual[1] or ""

    def rehacer(self):
        if not self._adelante:
            return None
        siguiente = self._adelante.pop()
        self._atras.append(siguiente)
        self.espectaculo.restaurar(siguiente[0])
        return siguiente[1] or ""
