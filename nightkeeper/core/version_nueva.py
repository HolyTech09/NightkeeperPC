"""¿Hay una versión nueva de NightkeeperPC? Se pregunta a GitHub Releases una vez al día.

Solo se pide la página pública del último release (sin datos de la PC). Si hay una más nueva, la
ventana muestra un botón; al pulsarlo se baja el instalador a una carpeta temporal nueva, se revisa
su SHA-256 contra el que da GitHub y se abre (el asistente normal de Inno Setup, que recuerda las
opciones de la instalación anterior). Si GitHub no da el SHA-256, se abre la página del release.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
import time
import urllib.request
from pathlib import Path

from .. import __version__
from . import sistema

API = "https://api.github.com/repos/HolyTech09/NightkeeperPC/releases/latest"
UN_DIA = 24 * 3600


def _numeros(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", v)[:4]) or (0,)


def mas_nueva(remota: str, local: str = __version__) -> bool:
    return _numeros(remota) > _numeros(local)


def elegir_instalador(release: dict) -> tuple[str, str, int] | None:
    """(nombre, url, tamaño) del instalador del release, o None."""
    for a in release.get("assets", []):
        nombre = a.get("name", "")
        if nombre.lower().startswith("instalar") and nombre.lower().endswith(".exe"):
            return nombre, a.get("browser_download_url", ""), int(a.get("size", 0))
    return None


def sha256_del_asset(release: dict, nombre: str) -> str:
    """El SHA-256 que GitHub da para el asset (campo «digest»: "sha256:…"), o "" si no hay."""
    for a in release.get("assets", []):
        if a.get("name") == nombre:
            d = str(a.get("digest") or "").strip().lower()
            if d.startswith("sha256:") and re.fullmatch(r"[0-9a-f]{64}", d[7:]):
                return d[7:]
    return ""


def _cache() -> Path:
    return sistema.carpeta_datos() / "version_nueva.json"


def revisar(forzar: bool = False) -> dict | None:
    """{"version", "url", "nombre", "tamano", "notas"} si hay una más nueva; None si no."""
    datos = None
    try:
        c = json.loads(_cache().read_text(encoding="utf-8"))
        if not forzar and time.time() - c.get("revisado", 0) < UN_DIA:
            datos = c.get("release")
    except (OSError, ValueError):
        pass
    if datos is None:
        req = urllib.request.Request(API, headers={"User-Agent": "NightkeeperPC",
                                                   "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.loads(r.read().decode("utf-8"))
        inst = elegir_instalador(rel)
        datos = {"version": rel.get("tag_name", "").lstrip("vV"), "notas": re.sub(r"\*\*|`|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "",
                                       rel.get("body") or "")[:2000],
                 "pagina": rel.get("html_url", ""),
                 **({"nombre": inst[0], "url": inst[1], "tamano": inst[2],
                     "sha256": sha256_del_asset(rel, inst[0])} if inst else {})}
        try:
            _cache().write_text(json.dumps({"revisado": time.time(), "release": datos},
                                           ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    if datos.get("version") and datos.get("url") and mas_nueva(datos["version"], __version__):
        return datos
    return None


def se_puede_verificar(datos: dict) -> bool:
    """¿GitHub dio el SHA-256 del instalador? Sin él no se ejecuta nada bajado."""
    return bool(re.fullmatch(r"[0-9a-f]{64}", str(datos.get("sha256") or "")))


def bajar(datos: dict, avisar=lambda _: None) -> Path:
    """Baja el instalador a una carpeta temporal nueva, revisa su SHA-256 y devuelve su ruta."""
    url = datos["url"]
    if not url.startswith("https://github.com/HolyTech09/NightkeeperPC/releases/download/"):
        raise RuntimeError("El enlace de descarga no es el oficial de NightkeeperPC. No se descargó.")
    if not se_puede_verificar(datos):
        raise RuntimeError("GitHub no publicó la huella (SHA-256) del instalador, así que no se puede comprobar "
                           "que esté completo y sin cambios. No se descargó.")
    carpeta = Path(tempfile.mkdtemp(prefix="NightkeeperPC-"))
    destino = carpeta / re.sub(r"[^\w.\- ]", "_", datos.get("nombre") or "Instalar.exe")
    req = urllib.request.Request(url, headers={"User-Agent": "NightkeeperPC"})
    huella = hashlib.sha256()
    try:
        with urllib.request.urlopen(req, timeout=600) as r, open(destino, "xb") as f:
            total, hecho = int(r.headers.get("Content-Length") or datos.get("tamano") or 0), 0
            while bloque := r.read(1 << 20):
                f.write(bloque)
                huella.update(bloque)
                hecho += len(bloque)
                if total:
                    avisar(f"Descargando NightkeeperPC {datos['version']}… {hecho * 100 // total} %")
    except BaseException:
        destino.unlink(missing_ok=True)      # no dejar un instalador a medias
        raise
    if datos.get("tamano") and hecho != datos["tamano"]:
        destino.unlink(missing_ok=True)
        raise RuntimeError("Descarga incompleta. Inténtalo otra vez.")
    if huella.hexdigest() != datos["sha256"]:
        destino.unlink(missing_ok=True)
        raise RuntimeError("El instalador descargado no es idéntico al publicado en GitHub (huella "
                           "SHA-256 distinta). Se borró sin abrirlo.")
    return destino
