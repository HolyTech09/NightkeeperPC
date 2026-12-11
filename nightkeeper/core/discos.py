"""Espacio que Windows no devuelve solo: discos virtuales de WSL/Docker/Podman, componentes viejos
de Windows y archivos de OneDrive que pueden quedarse solo en la nube."""
from __future__ import annotations

import ctypes
import os
import shutil
import tempfile
import winreg
from dataclasses import dataclass
from pathlib import Path

from . import sistema


@dataclass
class DiscoVirtual:
    nombre: str
    ruta: str
    tamano: int
    distro: str = ""          # nombre de la distro de WSL para hacer fstrim antes


def discos_virtuales() -> list[DiscoVirtual]:
    """Discos .vhdx de WSL, Docker Desktop y Podman del usuario."""
    salida: dict[str, DiscoVirtual] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Lxss") as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as d:
                        nombre = winreg.QueryValueEx(d, "DistributionName")[0]
                        base = os.path.expandvars(winreg.QueryValueEx(d, "BasePath")[0]).removeprefix("\\\\?\\")
                    for v in Path(base).glob("*.vhdx"):
                        salida[str(v).lower()] = DiscoVirtual(f"WSL: {nombre}", str(v), v.stat().st_size, nombre)
                except OSError:
                    continue
    except OSError:
        pass
    local, perfil_ = os.environ.get("LOCALAPPDATA", ""), os.environ.get("USERPROFILE", "")
    for patron, nombre in ((Path(local) / "Docker" / "wsl", "Docker Desktop"),
                           (Path(perfil_) / ".local" / "share" / "containers" / "podman" / "machine", "Podman")):
        if patron.is_dir():
            for v in patron.rglob("*.vhdx"):
                k = str(v).lower()
                if k not in salida:
                    salida[k] = DiscoVirtual(nombre, str(v), v.stat().st_size)
                else:
                    salida[k].nombre = f"{nombre} ({salida[k].nombre})"
    return sorted(salida.values(), key=lambda d: -d.tamano)


def compactar(discos: list[DiscoVirtual], avisar=lambda _: None) -> tuple[int, str]:
    """Hace fstrim dentro de cada distro, apaga WSL y compacta los .vhdx. Necesita administrador.

    Devuelve (bytes recuperados, informe)."""
    informe = []
    if shutil.which("wsl"):
        for d in discos:
            if d.distro:
                avisar(f"Marcando espacio libre dentro de {d.distro}…")
                sistema.ejecutar(["wsl", "-d", d.distro, "-u", "root", "fstrim", "-av"], 600)
        podman = shutil.which("podman") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Podman" / "podman.exe")
        if any("Podman" in d.nombre for d in discos) and Path(podman).exists():
            avisar("Marcando espacio libre dentro de Podman…")
            sistema.ejecutar([podman, "machine", "ssh", "sudo", "fstrim", "-av"], 600)
            sistema.ejecutar([podman, "machine", "stop"], 300)
        avisar("Apagando Linux para Windows (WSL)…")
        sistema.ejecutar(["wsl", "--shutdown"], 300)
    recuperado = 0
    for d in discos:
        antes = Path(d.ruta).stat().st_size
        avisar(f"Compactando {d.nombre} ({sistema.tamano_legible(antes)})… puede tardar varios minutos")
        ok, texto = _compactar_uno(d.ruta)
        despues = Path(d.ruta).stat().st_size
        recuperado += max(0, antes - despues)
        informe.append(f"{d.nombre}: {sistema.tamano_legible(antes)} → {sistema.tamano_legible(despues)}"
                       + ("" if ok else f"  (no se pudo: {texto})"))
    informe.append("\nLinux para Windows (WSL) quedó apagado. Docker, Podman y las distros de Linux vuelven "
                   "a arrancar al abrirlos.")
    return recuperado, "\n".join(informe)


def _ruta_corta(ruta: str) -> str:
    """Nombre corto 8.3 (solo ASCII) de la ruta, o la misma si Windows no tiene uno."""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(ruta, buf, len(buf))
        return buf.value if 0 < n < len(buf) else ruta
    except (AttributeError, OSError):
        return ruta


def _guion_diskpart(ruta: str) -> tuple[str, str] | None:
    """(texto, codificacion) del guion de diskpart. diskpart lee el guion con la pagina de codigos
    de la consola: con acentos o ñ se usa la ruta corta 8.3 (ASCII) o, si no hay, la pagina OEM.
    None si la ruta no se puede escribir de ninguna forma."""
    if not ruta.isascii():
        ruta = _ruta_corta(ruta)
    guion = f'select vdisk file="{ruta}"\nattach vdisk readonly\ncompact vdisk\ndetach vdisk\nexit\n'
    for codificacion in ("ascii", "oem"):
        try:
            guion.encode(codificacion)
            return guion, codificacion
        except (UnicodeEncodeError, LookupError):
            continue
    return None


def _compactar_uno(ruta: str) -> tuple[bool, str]:
    try:      # Optimize-VHD existe si Hyper-V esta instalado
        literal = ruta.replace("'", "''")
        sistema.powershell(f"Optimize-VHD -Path '{literal}' -Mode Full", tiempo=None)
        return True, ""
    except Exception:     # noqa: BLE001 - sin Hyper-V: diskpart sirve en todas las ediciones
        pass
    armado = _guion_diskpart(ruta)
    if armado is None:
        return False, "la ruta tiene caracteres que diskpart no admite"
    guion, codificacion = armado
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding=codificacion) as f:
        f.write(guion)
    try:
        codigo, salida = sistema.ejecutar(["diskpart", "/s", f.name], None)
    finally:
        os.unlink(f.name)
    return codigo == 0, salida.strip()[-300:]


# ---------------------------------------------------------------- Windows
def limpiar_componentes(avisar=lambda _: None) -> str:
    """Quita versiones viejas de componentes de Windows que quedaron tras las actualizaciones."""
    avisar("Borrando copias viejas de las actualizaciones (DISM)… tarda de 5 a 20 minutos")
    codigo, salida = sistema.ejecutar(
        ["DISM", "/Online", "/Cleanup-Image", "/StartComponentCleanup"], None)
    lineas = [l for l in salida.splitlines() if l.strip() and "%" not in l]
    return "\n".join(lineas[-6:]) or f"DISM terminó con el código {codigo}."


# ---------------------------------------------------------------- OneDrive
def raices_onedrive() -> list[Path]:
    rutas = []
    for var in ("OneDriveCommercial", "OneDriveConsumer", "OneDrive"):
        v = os.environ.get(var)
        if v and Path(v).is_dir() and Path(v) not in rutas:
            rutas.append(Path(v))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive\Accounts") as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as c:
                        p = Path(winreg.QueryValueEx(c, "UserFolder")[0])
                    if p.is_dir() and p not in rutas:
                        rutas.append(p)
                except OSError:
                    continue
    except OSError:
        pass
    return rutas


def en_onedrive(carpeta: Path) -> bool:
    c = str(carpeta.resolve()).lower()
    return any(c == str(r).lower() or c.startswith(str(r).lower() + "\\") for r in raices_onedrive())


def liberar_onedrive(carpeta: Path) -> str:
    """Deja la carpeta solo en la nube (como «Liberar espacio» del Explorador). No borra nada."""
    if not en_onedrive(carpeta):
        raise ValueError("Esa carpeta no está dentro de OneDrive.")
    codigo, salida = sistema.ejecutar(["attrib", "+U", "-P", str(carpeta), "/S", "/D"], None)
    if codigo:
        raise RuntimeError(salida.strip() or f"attrib terminó con código {codigo}")
    return ("Carpeta marcada como solo en la nube. OneDrive quita las copias locales en segundo plano; "
            "cada archivo se descarga al abrirlo.")
