"""Archivo de registro: `registro.log` en la carpeta de datos (Documentos\\NightkeeperPC).

Ahi quedan los errores con su traceback completo (el .exe no tiene consola donde verlos), para
poder copiarlos y mandarlos cuando algo falla. Se recorta solo: 1 MB y 2 copias viejas.
Para escribir en el: logging.getLogger("nightkeeper").exception("...")."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from . import sistema

NOMBRE = "registro.log"
_log = logging.getLogger("nightkeeper")


def ruta_log() -> Path:
    """Donde esta el registro (puede no existir todavia si no ha pasado nada)."""
    return sistema.carpeta_datos() / NOMBRE


def configurar() -> Path | None:
    """Empieza a escribir en registro.log. Devuelve su ruta, o None si no se pudo."""
    for h in _log.handlers:
        if isinstance(h, logging.handlers.RotatingFileHandler):
            return Path(h.baseFilename)
    try:
        ruta = ruta_log()
        h = logging.handlers.RotatingFileHandler(ruta, maxBytes=1_000_000, backupCount=2,
                                                 encoding="utf-8", delay=True)
    except OSError:
        return None
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(process)d] %(message)s"))
    _log.addHandler(h)
    _log.setLevel(logging.INFO)
    return ruta


def anotar_error(texto: str, tipo=None, valor=None, tb=None) -> None:
    """Escribe un error con su traceback (el de la excepcion que se esta atendiendo si no se da)."""
    try:
        _log.error(texto, exc_info=(tipo, valor, tb) if tipo else True)
    except Exception:     # noqa: BLE001 - el registro nunca debe tumbar al programa
        pass
