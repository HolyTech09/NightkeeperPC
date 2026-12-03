"""Historial de limpiezas (espacio libre antes y despues) y lista de cosas que el usuario decidio
conservar, para no volver a proponerlas.

Todo se guarda en Documentos\\NightkeeperPC: `historial.jsonl` (una linea por limpieza) y `conservar.json`.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import asdict, dataclass, field

from . import sistema

UNIDAD = os.environ.get("SystemDrive", "C:") + "\\"


def libre(unidad: str = UNIDAD) -> int:
    try:
        return shutil.disk_usage(unidad).free
    except OSError:
        return 0


# ---------------------------------------------------------------- historial
@dataclass
class Registro:
    fecha: str
    origen: str                      # "Limpieza", "Panel", "Programada", "Herramientas"...
    liberado: int                    # bytes que NightkeeperPC midio al borrar
    libre_antes: int
    libre_despues: int
    detalle: list[str] = field(default_factory=list)


def _ruta_historial():
    return sistema.carpeta_datos() / "historial.jsonl"


def registrar(origen: str, liberado: int, libre_antes: int, detalle: list[str] | None = None) -> Registro:
    r = Registro(time.strftime("%Y-%m-%d %H:%M"), origen, int(liberado), int(libre_antes), libre(),
                 detalle or [])
    try:
        with open(_ruta_historial(), "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")
    except OSError:
        pass
    return r


def registros() -> list[Registro]:
    """Del mas nuevo al mas viejo."""
    salida = []
    try:
        with open(_ruta_historial(), encoding="utf-8") as f:
            for linea in f:
                try:
                    salida.append(Registro(**json.loads(linea)))
                except (ValueError, TypeError):
                    continue
    except OSError:
        pass
    return salida[::-1]


def resumen() -> tuple[int, int, str]:
    """(total liberado, numero de limpiezas, fecha de la ultima)."""
    rs = registros()
    return sum(r.liberado for r in rs), len(rs), rs[0].fecha if rs else ""


# ---------------------------------------------------------------- conservar
def _ruta_conservar():
    return sistema.carpeta_datos() / "conservar.json"


def conservados() -> dict[str, dict]:
    try:
        with open(_ruta_conservar(), encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(datos: dict) -> None:
    with open(_ruta_conservar(), "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def conservar(elementos: list[tuple[str, str, str]]) -> None:
    """Agrega [(clave, texto, de_donde)] a la lista."""
    datos = conservados()
    hoy = time.strftime("%Y-%m-%d")
    for clave, texto, donde in elementos:
        datos[clave.lower()] = {"texto": texto, "donde": donde, "fecha": hoy}
    _guardar(datos)


def olvidar(claves: list[str]) -> None:
    datos = conservados()
    for c in claves:
        datos.pop(c.lower(), None)
    _guardar(datos)


def es_conservado(clave: str, datos: dict | None = None) -> bool:
    return clave.lower() in (conservados() if datos is None else datos)


# ---------------------------------------------------------------- casillas de Limpieza
def _ruta_marcas():
    return sistema.carpeta_datos() / "limpieza.json"


def marcas() -> dict[str, bool]:
    """Lo que el usuario dejo marcado en Limpieza la ultima vez."""
    try:
        with open(_ruta_marcas(), encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_marcas(datos: dict[str, bool]) -> None:
    try:
        with open(_ruta_marcas(), "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=1)
    except OSError:
        pass
