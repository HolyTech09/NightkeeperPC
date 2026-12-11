"""Monitor de instalacion: «foto» del sistema antes y despues de instalar algo.

La diferencia entre las dos fotos es la bitacora del programa: todo lo que su instalador creo.
Al desinstalarlo, esa bitacora dice exactamente que borrar.
"""
from __future__ import annotations

import json
import os
import re
import time
import winreg
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import perfil as _perfil
from . import rastreo, sistema
from .fechas import fecha
from .desinstalador import Programa, Resto, _quitar_anidados, listar_programas

PROFUNDIDAD_ARCHIVOS = 4
PROFUNDIDAD_REGISTRO = 3
SEP = os.sep
# Carpetas que cambian solas todo el tiempo y no dicen nada del instalador.
RUIDO = re.compile(r"(?i)\\(temp|tmp|cache|caches|code cache|gpucache|crashpad|crashdumps|logs?|"
                   r"inetcache|webcache|packages|d3dscache|dxcache|"
                   r"microsoft\\windows\\(recent|explorer|notifications|caches|history)|"
                   r"connecteddevicesplatform|comms|microsoft\\edge|google\\chrome\\user data|"
                   r"mozilla\\firefox\\profiles|windows defender|package cache|"
                   r"softwaredistribution|nightkeeperpc|cleanpc)(\\|$)")
RUIDO_REGISTRO = re.compile(r"(?i)\\(microsoft\\windows\\currentversion\\explorer|"
                            r"microsoft\\windows\\shell|local settings|"
                            r"microsoft\\windows defender|microsoft\\cryptography|"
                            r"microsoft\\windows nt\\currentversion\\appcompatflags|"
                            r"microsoft\\windows\\currentversion\\(cloudstore|"
                            r"contentdeliverymanager|notifications|pushnotifications))(\\|$)")


@dataclass
class Foto:
    archivos: dict[str, str] = field(default_factory=dict)     # minusculas -> ruta real
    claves: dict[str, str] = field(default_factory=dict)       # minusculas -> clave real
    referencias: set[tuple[str, str, str]] = field(default_factory=set)
    programas: set[str] = field(default_factory=set)           # claves de desinstalacion


@dataclass
class Bitacora:
    programa: str
    clave: str                     # entrada de la lista de programas (si se encontro)
    fecha: str
    instalador: str
    restos: list[dict]


# ---------------------------------------------------------------- foto
def _bases_archivos() -> list[tuple[str, int]]:
    env = os.environ
    perfil = env.get("USERPROFILE", "")
    bases = [(env.get("ProgramFiles"), PROFUNDIDAD_ARCHIVOS),
             (env.get("ProgramFiles(x86)"), PROFUNDIDAD_ARCHIVOS),
             (env.get("ProgramData"), PROFUNDIDAD_ARCHIVOS),
             (env.get("APPDATA"), PROFUNDIDAD_ARCHIVOS),
             (env.get("LOCALAPPDATA"), PROFUNDIDAD_ARCHIVOS),
             (os.path.join(perfil, "AppData", "LocalLow"), PROFUNDIDAD_ARCHIVOS),
             (str(_perfil.carpeta("Desktop")), 1),
             (os.path.join(env.get("PUBLIC", r"C:\Users\Public"), "Desktop"), 1)]
    vistos, salida = set(), []
    for b, prof in bases:
        if b and os.path.isdir(b) and b.lower() not in vistos:
            vistos.add(b.lower())
            salida.append((b, prof))
    return salida


def _recorrer(carpeta: str, prof: int, salida: dict[str, str]) -> None:
    try:
        with os.scandir(carpeta) as it:
            for e in it:
                try:
                    if e.is_symlink() or e.is_junction():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        salida[e.path.lower() + SEP] = e.path + SEP
                        if prof > 1:
                            _recorrer(e.path, prof - 1, salida)
                    else:
                        salida[e.path.lower()] = e.path
                except OSError:
                    continue
    except OSError:
        pass


def _claves(colmena, ruta: str, prof: int, nombre: str, salida: dict[str, str]) -> None:
    try:
        with winreg.OpenKey(colmena, ruta, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            hijas = []
            for i in range(winreg.QueryInfoKey(k)[0]):
                try:
                    hijas.append(winreg.EnumKey(k, i))
                except OSError:
                    break
    except OSError:
        return
    for h in hijas:
        completa = ruta + SEP + h
        if h.lower() in ("classes", "wow6432node"):
            continue          # clases: las cubre el indice (COM, tipos); WOW64: se recorre aparte
        real = nombre + SEP + completa
        salida[real.lower()] = real
        if prof > 1:
            _claves(colmena, completa, prof - 1, nombre, salida)


def tomar_foto() -> Foto:
    f = Foto()
    for base, prof in _bases_archivos():
        _recorrer(base, prof, f.archivos)
    _claves(winreg.HKEY_CURRENT_USER, "Software", PROFUNDIDAD_REGISTRO, "HKCU", f.claves)
    _claves(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE", PROFUNDIDAD_REGISTRO, "HKLM", f.claves)
    _claves(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node", PROFUNDIDAD_REGISTRO, "HKLM", f.claves)
    f.referencias = {(r.tipo, r.ruta, r.extra) for r in rastreo.indice()}
    f.programas = {p.clave.lower() for p in listar_programas()}
    return f


# ---------------------------------------------------------------- diferencia
def _de_arriba(rutas: set[str]) -> list[str]:
    """Solo lo de mas arriba: si se creo una carpeta, no hace falta listar lo de adentro."""
    salida: list[str] = []
    for r in sorted(rutas, key=len):
        base = r.rstrip(SEP)
        if not any(base.startswith(s.rstrip(SEP) + SEP) for s in salida):
            salida.append(r)
    return salida


def _tamano(ruta: str, carpeta: bool) -> int:
    try:
        if not carpeta:
            return os.path.getsize(ruta)
        return sum(p.stat().st_size for p in Path(ruta).rglob("*") if p.is_file())
    except OSError:
        return 0


def diferencia(antes: Foto, despues: Foto) -> tuple[list[Resto], list[Programa]]:
    """(lo nuevo que quedo, programas nuevos en la lista)."""
    restos: list[Resto] = []
    nuevos = {r for r in despues.archivos.keys() - antes.archivos.keys() if not RUIDO.search(r)}
    for r in _de_arriba(nuevos):
        carpeta = r.endswith(SEP)
        real = despues.archivos[r].rstrip(SEP)
        tipo = "acceso" if real.lower().endswith(".lnk") else "carpeta" if carpeta else "archivo"
        restos.append(Resto(tipo, real, _tamano(real, carpeta), "Lo creó el instalador"))

    nuevas = {c for c in despues.claves.keys() - antes.claves.keys() if not RUIDO_REGISTRO.search(c)}
    for c in _de_arriba(nuevas):
        restos.append(Resto("registro", despues.claves[c], 0, "Lo creó el instalador"))

    for tipo, ruta, extra in despues.referencias - antes.referencias:
        if tipo == "registro" and any(ruta.lower() == x.ruta.lower() or
                                      ruta.lower().startswith(x.ruta.lower() + SEP) for x in restos):
            continue
        restos.append(Resto(tipo, ruta, 0, "Lo creó el instalador", extra=extra))

    programas = [p for p in listar_programas() if p.clave.lower() not in antes.programas]
    for p in programas:
        if not any(x.ruta.lower() == p.clave.lower() for x in restos):
            restos.append(Resto("registro", p.clave, 0, "Su entrada en la lista de programas instalados"))
    return _quitar_anidados(restos), programas


# ---------------------------------------------------------------- bitacoras
def _carpeta() -> Path:
    c = sistema.carpeta_datos() / "Bitacoras de instalacion"
    c.mkdir(parents=True, exist_ok=True)
    return c


def _archivo(nombre: str) -> Path:
    return _carpeta() / (re.sub(r'[<>:"/\\|?*]', "_", nombre)[:80] + ".json")


def guardar_bitacora(nombre: str, clave: str, instalador: str, restos: list[Resto]) -> Path:
    b = Bitacora(nombre, clave, time.strftime("%Y-%m-%d %H:%M"), instalador,
                 [asdict(r) for r in restos])
    archivo = _archivo(nombre)
    archivo.write_text(json.dumps(asdict(b), indent=1, ensure_ascii=False), encoding="utf-8")
    return archivo


def bitacoras() -> list[Bitacora]:
    salida = []
    for f in _carpeta().glob("*.json"):
        try:
            salida.append(Bitacora(**json.loads(f.read_text(encoding="utf-8"))))
        except (OSError, ValueError, TypeError):
            continue
    return salida


def bitacora_de(p: Programa) -> Bitacora | None:
    for b in bitacoras():
        if (b.clave and b.clave.lower() == p.clave.lower()) or b.programa.lower() == p.nombre.lower():
            return b
    return None


def _existe(r: Resto) -> bool:
    if r.tipo in ("carpeta", "acceso", "archivo"):
        return os.path.exists(r.ruta)
    if r.tipo == "registro":
        colmena, _, ruta = r.ruta.partition(SEP)
        raiz = winreg.HKEY_CURRENT_USER if colmena.upper() == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        try:
            winreg.OpenKey(raiz, ruta, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY).Close()
            return True
        except OSError:
            return False
    return True             # servicios, tareas, valores, reglas: si ya no estan, borrar no hace dano


def restos_de_bitacora(p: Programa) -> list[Resto]:
    """Lo que la bitacora dice que instalo el programa y todavia existe."""
    b = bitacora_de(p)
    if not b:
        return []
    restos = []
    for d in b.restos:
        r = Resto(**{k: v for k, v in d.items() if k in Resto.__dataclass_fields__})
        r.motivo = f"Anotado al instalarlo ({fecha(b.fecha)})"
        r.marcado = True
        r.programa = p.nombre
        if _existe(r):
            restos.append(r)
    return restos


def borrar_bitacora(p: Programa) -> None:
    b = bitacora_de(p)
    if b:
        _archivo(b.programa).unlink(missing_ok=True)
