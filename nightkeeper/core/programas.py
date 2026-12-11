"""Lista de programas instalados para reinstalarlos en otra PC (idea de UniGetUI).

Se arma con `winget export` (solo lo que winget sabe reinstalar) y los nombres de `winget list`.
Viaja dentro de nightkeeper.json; en la otra PC se instala con `winget install` lo que falte.
Las dependencias (Visual C++, runtimes, WebView, App Installer…) vienen desmarcadas: las vuelve a
instalar cada programa que las necesita.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from . import sistema

DEPENDENCIAS = ("microsoft.vcredist.*", "microsoft.vclibs*", "microsoft.ui.xaml*",
                "microsoft.windowsappruntime*", "microsoft.dotnet.*", "microsoft.xnaredist",
                "microsoft.appinstaller", "microsoft.edge", "microsoft.edgewebview2runtime",
                "microsoft.directx", "nvidia.physx", "creativetechnology.openal",
                "apple.applemobiledevicesupport", "python.launcher", "microsoft.windowsterminal",
                "microsoft.wsl", "nightkeeperpc*")


# winget: APPINSTALLER_CLI_ERROR_PACKAGE_ALREADY_INSTALLED y UPDATE_NOT_APPLICABLE
YA_INSTALADO = (0x8A150061, 0x8A15002B)


@dataclass
class Programa:
    id: str
    nombre: str = ""
    fuente: str = "winget"
    marcado: bool = True

    def dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k != "marcado"}


def es_dependencia(id_: str) -> bool:
    return any(fnmatch.fnmatch(id_.lower(), p) for p in DEPENDENCIAS)


def parsear_export(datos: dict) -> list[Programa]:
    salida, vistos = [], set()
    for fuente in datos.get("Sources", []):
        nombre_fuente = (fuente.get("SourceDetails") or {}).get("Name", "winget")
        for p in fuente.get("Packages", []):
            i = p.get("PackageIdentifier", "")
            if i and i.lower() not in vistos:
                vistos.add(i.lower())
                salida.append(Programa(i, fuente=nombre_fuente, marcado=not es_dependencia(i)))
    return salida


def _instalados_ids() -> dict[str, str]:
    """{id en minúsculas: nombre} de `winget list` (incluye lo que no vino de winget)."""
    from .actualizador import _tabla
    _, salida = sistema.ejecutar(["winget", "list", "--accept-source-agreements",
                                  "--disable-interactivity"], 300)
    return {f[1].lower(): f[0] for f in _tabla(salida) if len(f) > 1 and f[1]}


def instalados() -> list[Programa]:
    """Los programas de esta PC que winget sabe reinstalar, con su nombre."""
    destino = Path(tempfile.gettempdir()) / f"nightkeeper-export-{os.getpid()}.json"
    try:
        sistema.ejecutar(["winget", "export", "-o", str(destino), "--accept-source-agreements",
                          "--disable-interactivity"], 600)
        datos = json.loads(destino.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise RuntimeError("No se pudo armar la lista de programas: falló winget, el instalador "
                           "de programas de Windows.") from e
    finally:
        destino.unlink(missing_ok=True)
    lista = parsear_export(datos)
    nombres = _instalados_ids()
    for p in lista:
        p.nombre = nombres.get(p.id.lower(), p.id)
    return sorted(lista, key=lambda p: (not p.marcado, p.nombre.lower()))


def desde_json(datos: list) -> list[Programa]:
    salida = []
    for d in datos if isinstance(datos, list) else []:
        if isinstance(d, dict) and isinstance(d.get("id"), str) and re.fullmatch(r"[\w.+\-]+", d["id"]):
            salida.append(Programa(d["id"], str(d.get("nombre") or d["id"]),
                                   d.get("fuente") if d.get("fuente") in ("winget", "msstore") else "winget"))
    return salida


def faltantes(lista: list[Programa]) -> list[Programa]:
    ya = _instalados_ids()
    return [p for p in lista if p.id.lower() not in ya]


def instalar(lista: list[Programa], avisar=lambda _: None) -> list[tuple[Programa, bool, str]]:
    resultados = []
    for n, p in enumerate(lista, 1):
        avisar(f"Instalando {p.nombre} ({n} de {len(lista)})…")
        codigo, salida = sistema.ejecutar(
            ["winget", "install", "--id", p.id, "--exact", "--source", p.fuente, "--silent",
             "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"],
            1800)
        lineas = [l.strip() for l in salida.replace("\r", "\n").split("\n") if l.strip()
                  and not re.search(r"[█▒]|^[-\\|/]$", l)]
        ya = (codigo & 0xFFFFFFFF) in YA_INSTALADO
        resultados.append((p, codigo == 0 or ya, "ya estaba instalado" if ya else
                           (lineas[-1] if lineas else f"código {codigo}")))
    return resultados


def informe(resultados: list[tuple[Programa, bool, str]]) -> str:
    bien = [p.nombre for p, ok, _ in resultados if ok]
    mal = [f"  ✗ {p.nombre}: {t}" for p, ok, t in resultados if not ok]
    texto = f"Instalados: {len(bien)} de {len(resultados)}."
    if bien:
        texto += "\n" + "\n".join(f"  ✓ {n}" for n in bien)
    if mal:
        texto += "\n\nNo se pudieron instalar:\n" + "\n".join(mal)
    return texto
