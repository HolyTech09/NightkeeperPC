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


def linea_para_relanzar(argumentos: list[str], script: str | None = None) -> tuple[str, str, str]:
    """(programa, parametros, carpeta) para volver a abrir NightkeeperPC con `argumentos`.
    Empaquetado: el mismo .exe. Desde codigo: pythonw.exe (sin consola, si existe) con el script
    (`script`, o el __main__ que se esta corriendo)."""
    import subprocess as _sp
    exe = sys.executable
    if getattr(sys, "frozen", False):
        return exe, _sp.list2cmdline(argumentos), os.path.dirname(exe)
    if exe.lower().endswith("python.exe"):
        sin_consola = exe[:-len("python.exe")] + "pythonw.exe"
        if os.path.exists(sin_consola):
            exe = sin_consola
    if not script:
        script = getattr(sys.modules.get("__main__"), "__file__", None) or sys.argv[0]
    script = os.path.abspath(script)
    return exe, _sp.list2cmdline([script, *argumentos]), os.path.dirname(script)


def _shell_runas(programa: str, parametros: str, carpeta: str) -> bool:
    """Pide a Windows (UAC) abrir `programa` como administrador. True si se lanzo; False si el
    usuario dijo que no o fallo. Espera a que el usuario conteste."""
    try:
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", programa, parametros, carpeta, 1)
        return r > 32
    except Exception:     # noqa: BLE001
        return False


def relanzar_como_admin(argumentos: list[str] | None = None, script: str | None = None) -> bool:
    """Abre otra copia de NightkeeperPC como administrador. True si Windows la lanzo (el usuario
    acepto el aviso de UAC); False si dijo que no: entonces no pasa nada y esta copia sigue.
    Sin `argumentos`, usa los de esta copia sin «--sin-admin». No cierra esta copia: eso lo
    decide quien llama, solo si devuelve True."""
    if argumentos is None:
        argumentos = [a for a in sys.argv[1:] if a != "--sin-admin"]
    return _shell_runas(*linea_para_relanzar(argumentos, script))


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
        texto = descripcion.replace("'", "''")      # comilla simple de PowerShell
        powershell(f"Checkpoint-Computer -Description '{texto}' -RestorePointType MODIFY_SETTINGS",
                   tiempo=300)
        # Windows hace uno cada 24 h: si ya habia uno reciente, ese sirve («listo» vale para ambos)
        return True, "Punto de restauración listo: si algo sale mal, Windows puede volver a este momento."
    except Exception as e:     # noqa: BLE001
        return False, ("No se pudo crear el punto de restauración. Revisa que la «Protección del "
                       "sistema» esté activada en C: (en Windows, busca «Crear un punto de "
                       f"restauración» > Configurar).\n\nDetalle: {e}")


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


class ResultadoPapelera:
    """Lo que devuelve `a_la_papelera`. Es verdadero solo si todo se mando a la papelera.

    `sin_papelera`: rutas que NO se tocaron porque Windows las habria borrado para siempre
    (la unidad no tiene papelera, esta configurada para borrar directo, o no caben en ella).
    """

    def __init__(self, ok: bool, sin_papelera: list[str] | None = None):
        self.ok = ok
        self.sin_papelera = sin_papelera or []

    def __bool__(self) -> bool:
        return self.ok and not self.sin_papelera

    def __repr__(self) -> str:
        return f"ResultadoPapelera(ok={self.ok}, sin_papelera={self.sin_papelera!r})"


DRIVE_FIXED = 3


def _cabe_en_papelera(tamano: int, tipo_unidad: int, borrar_directo: bool, capacidad: int) -> bool:
    """¿Windows lo mandaria a la papelera? Solo los discos fijos tienen papelera segura; las USB,
    las unidades de red y los discos en RAM la borran para siempre."""
    return tipo_unidad == DRIVE_FIXED and not borrar_directo and 0 <= tamano <= capacidad


def _tamano_total(ruta: str) -> int:
    try:
        if not os.path.isdir(ruta) or os.path.islink(ruta):
            return os.path.getsize(ruta)
    except OSError:
        return 0
    total = 0
    for base, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(base, a))
            except OSError:
                pass
    return total


def _papelera_de(ruta: str) -> tuple[int, bool, int]:
    """(tipo de unidad, borra directo, capacidad de la papelera en bytes) del disco de `ruta`."""
    k32 = ctypes.windll.kernel32
    raiz = ctypes.create_unicode_buffer(1024)
    if not k32.GetVolumePathNameW(ruta, raiz, len(raiz)):
        return 0, True, 0
    tipo = int(k32.GetDriveTypeW(raiz.value))
    total = ctypes.c_ulonglong(0)
    k32.GetDiskFreeSpaceExW(raiz.value, None, ctypes.byref(total), None)
    capacidad, borrar_directo = total.value * 5 // 100, False      # lo que usa Windows si no hay ajuste
    nombre = ctypes.create_unicode_buffer(1024)
    if k32.GetVolumeNameForVolumeMountPointW(raiz.value, nombre, len(nombre)):
        guid = nombre.value.rstrip("\\").rsplit("\\", 1)[-1].replace("Volume", "", 1)
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion"
                                r"\Explorer\BitBucket\Volume" "\\" + guid) as k:
                try:
                    capacidad = int(winreg.QueryValueEx(k, "MaxCapacity")[0]) * 1024 * 1024   # en MB
                except OSError:
                    pass
                try:
                    borrar_directo = bool(winreg.QueryValueEx(k, "NukeOnDelete")[0])
                except OSError:
                    pass
        except OSError:
            pass
    return tipo, borrar_directo, capacidad


def _sin_papelera(rutas: list[str]) -> list[str]:
    """Las rutas que Windows borraria para siempre en vez de mandarlas a la papelera."""
    fuera = []
    for r in rutas:
        try:
            tipo, directo, capacidad = _papelera_de(r)
        except Exception:     # noqa: BLE001
            tipo, directo, capacidad = 0, True, 0
        if not _cabe_en_papelera(_tamano_total(r), tipo, directo, capacidad):
            fuera.append(r)
    return fuera


def _shell_a_la_papelera(rutas: list[str]) -> bool:
    FO_DELETE = 3
    FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400
    FOF_WANTNUKEWARNING = 0x4000      # si aun asi fuera a borrar para siempre, que pregunte
    op = _SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = "\0".join(rutas) + "\0\0"
    op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI | FOF_WANTNUKEWARNING
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted


def a_la_papelera(rutas: list[str | Path]) -> ResultadoPapelera:
    """Manda archivos o carpetas a la papelera (se pueden restaurar desde ahi).

    Lo que no cabe en la papelera o esta en una unidad sin papelera NO se borra: queda en
    `resultado.sin_papelera`. El resultado es verdadero solo si todo se mando.
    """
    rutas = [str(Path(r)) for r in rutas if Path(r).exists()]
    if not rutas:
        return ResultadoPapelera(True)
    fuera = _sin_papelera(rutas)
    apartadas = set(fuera)
    mandar = [r for r in rutas if r not in apartadas]
    ok = _shell_a_la_papelera(mandar) if mandar else True
    return ResultadoPapelera(ok, fuera)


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


def carpeta_respaldos_pesados(crear: bool = True) -> Path:
    r"""Carpeta local para respaldos grandes (drivers de hasta 1.5 GB cada uno):
    %LOCALAPPDATA%\NightkeeperPC\respaldos. No es Documentos, que con OneDrive se sube a la nube
    y gasta su espacio. Los respaldos viejos se quedan donde estaban (carpeta_datos())."""
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    base = Path(local) / "NightkeeperPC" / "respaldos"
    if crear:
        base.mkdir(parents=True, exist_ok=True)
    return base


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def segundos_inactivo() -> float:
    """Segundos desde la ultima tecla o movimiento del raton (0 si no se puede saber)."""
    try:
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        ahora = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return ((ahora - info.dwTime) & 0xFFFFFFFF) / 1000
    except Exception:     # noqa: BLE001
        return 0.0


def abrir_en_explorador(ruta: str | Path) -> None:
    ruta = Path(ruta)
    if ruta.is_file():
        subprocess.Popen(["explorer", "/select,", str(ruta)])
    elif ruta.exists():
        os.startfile(str(ruta))       # noqa: S606
