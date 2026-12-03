"""Actualizador de programas con winget (el gestor de paquetes que ya trae Windows)."""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass

from . import historial, sistema

# Programas donde subir de version mayor puede borrar datos o cambiar mucho: se proponen desmarcados.
CUIDADO = {
    "redhat.podman": "Subir de versión mayor recrea la máquina de Podman y borra sus contenedores y volúmenes. Respalda antes.",
    "docker.dockerdesktop": "Las versiones mayores pueden pedir recrear los datos de Docker. Respalda tus volúmenes antes.",
    "python.python": "Una versión nueva de Python puede dejar sin paquetes a tus entornos.",
}


@dataclass
class Actualizacion:
    nombre: str
    id: str
    version: str
    disponible: str
    marcado: bool = True
    aviso: str = ""

    @property
    def clave(self) -> str:
        return f"winget|{self.id}".lower()


def disponible() -> bool:
    return bool(shutil.which("winget"))


def _mayor(v: str) -> str:
    m = re.match(r"\D*(\d+)", v)
    return m.group(1) if m else ""


def _tabla(salida: str) -> list[list[str]]:
    """Convierte la tabla de texto de winget en filas, usando las posiciones del encabezado."""
    lineas = [l.split("\r")[-1].rstrip() for l in salida.replace("\r\n", "\n").split("\n")]
    for i in range(1, len(lineas)):
        if re.fullmatch(r"-{20,}", lineas[i].strip()):
            cab = lineas[i - 1]
            if not cab.strip():
                continue
            inicios = [m.start() for m in re.finditer(r"\S+", cab)]
            filas = []
            for l in lineas[i + 1:]:
                if not l.strip() or len(l) < inicios[-1]:
                    if filas:
                        break
                    continue
                cortes = inicios + [len(l)]
                filas.append([l[cortes[j]:cortes[j + 1]].strip() for j in range(len(inicios))])
            return filas
    return []


def buscar() -> list[Actualizacion]:
    if not disponible():
        raise RuntimeError("Este Windows no tiene winget. Instala «Instalador de aplicación» desde la "
                           "Microsoft Store.")
    _, salida = sistema.ejecutar(["winget", "upgrade", "--accept-source-agreements",
                                  "--disable-interactivity"], 300)
    guardados = historial.conservados()
    lista = []
    for f in _tabla(salida):
        if len(f) < 4 or not f[1] or "." not in f[1]:
            continue
        a = Actualizacion(f[0], f[1], f[2], f[3])
        if a.clave in guardados:
            continue
        for prefijo, aviso in CUIDADO.items():
            if a.id.lower().startswith(prefijo) and _mayor(a.version) != _mayor(a.disponible):
                a.marcado, a.aviso = False, "Versión mayor. " + aviso
        lista.append(a)
    return sorted(lista, key=lambda a: a.nombre.lower())


def actualizar(lista: list[Actualizacion], avisar=lambda _: None) -> list[tuple[Actualizacion, bool, str]]:
    resultados = []
    for n, a in enumerate(lista, 1):
        avisar(f"Actualizando {a.nombre} ({n} de {len(lista)})…")
        codigo, salida = sistema.ejecutar(
            ["winget", "upgrade", "--id", a.id, "--exact", "--silent", "--accept-package-agreements",
             "--accept-source-agreements", "--disable-interactivity"], 1800)
        ultima = [l.strip() for l in salida.replace("\r", "\n").split("\n") if l.strip()
                  and not re.search(r"[█▒]|^[-\\|/]$", l)]
        resultados.append((a, codigo == 0, ultima[-1] if ultima else f"código {codigo}"))
    return resultados
