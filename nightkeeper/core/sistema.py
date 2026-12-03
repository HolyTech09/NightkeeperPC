"""Utilidades de Windows que usan todos los modulos: permisos, PowerShell, tamanos, papelera."""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0     # CREATE_NO_WINDOW


def es_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:     # noqa: BLE001
        return False


def tamano_legible(n: int | float) -> str:
    n = float(n or 0)
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unidad}" if unidad == "B" else f"{n:.1f} {unidad}"
        n /= 1024
    return f"{n:.2f} TB"


class ErrorPowerShell(RuntimeError):
    pass


def powershell(script: str, tiempo: float | None = 600) -> str:
    """Ejecuta un script de PowerShell sin ventana y devuelve lo que escribio (UTF-8)."""
    prologo = ("$ProgressPreference='SilentlyContinue';"
               "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
               "$ErrorActionPreference='Stop';")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-Command", prologo + script],
        capture_output=True, timeout=tiempo, creationflags=SIN_VENTANA)
    salida = r.stdout.decode("utf-8", errors="replace")
    if r.returncode != 0:
        error = r.stderr.decode("utf-8", errors="replace").strip() or salida.strip()
        raise ErrorPowerShell(error or f"PowerShell terminó con código {r.returncode}")
    return salida


def powershell_json(script: str, tiempo: float | None = 600) -> list[dict]:
    """Como `powershell`, pero el script debe terminar en ConvertTo-Json. Siempre devuelve lista."""
    texto = powershell(script, tiempo).strip()
    if not texto:
        return []
    datos = json.loads(texto)
    return datos if isinstance(datos, list) else [datos]


def ejecutar(comando: list[str] | str, tiempo: float | None = None, shell: bool = False) -> tuple[int, str]:
    """Corre un programa sin ventana de consola. Devuelve (codigo, salida)."""
    r = subprocess.run(comando, capture_output=True, timeout=tiempo, shell=shell,
                       creationflags=SIN_VENTANA)
    salida = (r.stdout or b"") + (r.stderr or b"")
    for cod in ("utf-8", "cp850", "mbcs"):
        try:
            return r.returncode, salida.decode(cod)
        except (UnicodeDecodeError, LookupError):
            continue
    return r.returncode, salida.decode("latin-1")


def crear_punto_restauracion(descripcion: str) -> tuple[bool, str]:
    """Pide a Windows un punto de restauracion. Windows solo crea uno cada 24 h por defecto."""
    try:
        powershell(f"Checkpoint-Computer -Description '{descripcion}' -RestorePointType MODIFY_SETTINGS",
                   tiempo=300)
        return True, "Punto de restauración creado (o ya había uno de hoy)."
    except Exception as e:     # noqa: BLE001
        return False, ("No se pudo crear el punto de restauración. Puede que «Protección del "
                       f"sistema» esté apagada en el disco C:.\n\nDetalle: {e}")


# ---------------------------------------------------------------- papelera de reciclaje
class _SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong),
                ("i64NumItems", ctypes.c_longlong)]


def papelera_info() -> tuple[int, int]:
    """(bytes, elementos) en la papelera de todos los discos."""
    info = _SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return 0, 0
    return int(info.i64Size), int(info.i64NumItems)


def vaciar_papelera() -> bool:
    SHERB_NOCONFIRMATION, SHERB_NOPROGRESSUI, SHERB_NOSOUND = 1, 2, 4
    r = ctypes.windll.shell32.SHEmptyRecycleBinW(
        None, None, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND)
    return r in (0, -2147418113)        # S_OK o E_UNEXPECTED (papelera ya vacia)


# ---------------------------------------------------------------- mandar a la papelera
class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def a_la_papelera(rutas: list[str | Path]) -> bool:
    """Manda archivos o carpetas a la papelera (se pueden restaurar desde ahi)."""
    rutas = [str(Path(r)) for r in rutas if Path(r).exists()]
    if not rutas:
        return True
    FO_DELETE = 3
    FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400
    op = _SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = "\0".join(rutas) + "\0\0"
    op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0


def carpeta_datos() -> Path:
    """Carpeta donde NightkeeperPC guarda respaldos (.reg, drivers). Se crea si no existe."""
    from .perfil import carpeta
    docs = carpeta("Documents")
    base = docs / "NightkeeperPC"
    # versiones anteriores: se llamaba CleanPC, y antes usaba siempre %USERPROFILE%\Documents
    for viejo in (docs / "CleanPC", Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "CleanPC"):
        if not base.exists() and viejo.is_dir() and viejo != base:
            import shutil
            try:
                shutil.move(str(viejo), str(base))
            except OSError:
                pass
    base.mkdir(parents=True, exist_ok=True)
    return base


def abrir_en_explorador(ruta: str | Path) -> None:
    ruta = Path(ruta)
    if ruta.is_file():
        subprocess.Popen(["explorer", "/select,", str(ruta)])
    elif ruta.exists():
        os.startfile(str(ruta))       # noqa: S606
