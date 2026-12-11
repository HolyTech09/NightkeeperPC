"""Limpieza: encuentra archivos que Windows y los programas vuelven a crear solos y los borra.

Cada categoria primero se analiza (cuanto ocupa) y solo se borra lo que el usuario marca.
Lo que esta en uso se salta sin error: se cuenta como «en uso».
"""
from __future__ import annotations

import ctypes
import glob
import os
import re
import stat
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import sistema
from .fechas import en_frase, fecha

LOCAL = os.environ.get("LOCALAPPDATA", "")
WINDIR = os.environ.get("WINDIR", r"C:\Windows")
PROGRAMDATA = os.environ.get("PROGRAMDATA", r"C:\ProgramData")


@dataclass
class Analisis:
    bytes: int = 0
    archivos: list[Path] = field(default_factory=list)
    elementos: int = 0
    aviso: str = ""


@dataclass
class Resultado:
    liberado: int = 0
    borrados: int = 0
    en_uso: int = 0
    aviso: str = ""


@dataclass
class Categoria:
    clave: str
    nombre: str
    descripcion: str
    # (patron, modo): modo "contenido" vacia las carpetas que coinciden; "archivos" borra
    # los archivos que coinciden con el patron.
    objetivos: list[tuple[str, str]] = field(default_factory=list)
    marcada: bool = True
    edad_minima_horas: float = 0.0       # no tocar lo creado o modificado hace menos de esto
    requiere_admin: bool = False
    antes: Callable[[], None] | None = None
    despues: Callable[[], None] | None = None
    grupo: str = "Windows"
    procesos: tuple[str, ...] = ()        # si alguno esta abierto, no se limpia
    opcional: bool = False                # se oculta si no existe en esta PC
    # texto que se muestra antes de borrar. Con advertencia, la categoria nunca entra en el
    # mantenimiento automatico ni en «Analizar» del Panel (programada.py, pagina_panel.py)
    advertencia: str = ""
    recordar_marca: bool = True           # False: siempre empieza desmarcada al abrir

    def existe(self) -> bool:
        if not self.opcional:
            return True
        return any(glob.glob(os.path.expandvars(p)) for p, _ in self.objetivos)

    def abiertos(self) -> list[str]:
        return abiertos(self.procesos)

    # ------------------------------------------------------------ analisis
    def analizar(self) -> Analisis:
        a = Analisis()
        limite = time.time() - self.edad_minima_horas * 3600
        vistos: set[str] = set()
        for patron, modo in self.objetivos:
            for coincidencia in glob.glob(os.path.expandvars(patron)):
                p = Path(coincidencia)
                if modo == "contenido":
                    archivos = _recorrer(p)
                else:
                    archivos = [p] if p.is_file() and not p.is_symlink() else []
                for f in archivos:
                    clave = str(f).lower()
                    if clave in vistos:
                        continue
                    try:
                        st = f.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if self.edad_minima_horas and _reciente(st, limite):
                        continue
                    vistos.add(clave)
                    a.archivos.append(f)
                    a.bytes += st.st_size
        a.elementos = len(a.archivos)
        return a

    # ------------------------------------------------------------ limpieza
    def limpiar(self, analisis: Analisis) -> Resultado:
        r = Resultado()
        abiertos_ = self.abiertos()
        if abiertos_:
            r.aviso = f"Cierra {', '.join(abiertos_)} y vuelve a limpiar."
            return r
        if self.antes:
            try:
                self.antes()
            except Exception as e:     # noqa: BLE001
                r.aviso = str(e)
        try:
            for f in analisis.archivos:
                try:
                    tam = f.stat(follow_symlinks=False).st_size
                    _borrar(f)
                    r.liberado += tam
                    r.borrados += 1
                except FileNotFoundError:
                    pass
                except OSError:
                    r.en_uso += 1
            for patron, modo in self.objetivos:
                if modo == "contenido":
                    for base in glob.glob(os.path.expandvars(patron)):
                        _quitar_carpetas_vacias(Path(base), self.edad_minima_horas)
        finally:
            if self.despues:
                try:
                    self.despues()
                except Exception as e:     # noqa: BLE001
                    r.aviso = (r.aviso + "\n" + str(e)).strip()
        return r


def abiertos(nombres) -> list[str]:
    """De `nombres` (sin .exe), los programas que estan corriendo ahora."""
    if not nombres:
        return []
    _, salida = sistema.ejecutar(["tasklist", "/fo", "csv", "/nh"], 30)
    corriendo = {linea.split('","')[0].strip('"').lower().removesuffix(".exe")
                 for linea in salida.splitlines() if linea.startswith('"')}
    return sorted({n for n in nombres if n.lower() in corriendo})


def _recorrer(base: Path):
    """Todos los archivos bajo `base`, sin entrar en accesos directos de carpeta (junctions)."""
    pila = [base]
    while pila:
        carpeta = pila.pop()
        try:
            with os.scandir(carpeta) as it:
                for e in it:
                    try:
                        if e.is_symlink() or e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            pila.append(Path(e.path))
                        elif e.is_file(follow_symlinks=False):
                            yield Path(e.path)
                    except OSError:
                        continue
        except OSError:
            continue


def _creado(st: os.stat_result) -> float:
    """Fecha de creacion (en Windows, st_birthtime; si no existe, st_ctime)."""
    return getattr(st, "st_birthtime", st.st_ctime)


def _reciente(st: os.stat_result, limite: float) -> bool:
    """¿Se creo o modifico despues de `limite`? Lo recien extraido de un zip conserva su fecha de
    modificacion original (vieja), pero su fecha de creacion es de ahora."""
    return max(st.st_mtime, _creado(st)) > limite


def _borrar(f: Path) -> None:
    try:
        os.remove(f)
    except PermissionError:
        os.chmod(f, stat.S_IWRITE)       # quitar «solo lectura» y reintentar
        os.remove(f)


def _quitar_carpetas_vacias(base: Path, edad_minima_horas: float = 0.0) -> None:
    """Borra las subcarpetas vacias de `base` (nunca `base` misma). Con `edad_minima_horas`, no
    toca las creadas hace menos de eso: otro programa puede estar por usarlas. (Se mira la
    creacion y no la modificacion, que cambia al borrar lo de adentro.)"""
    limite = time.time() - edad_minima_horas * 3600
    for raiz, dirs, _ in os.walk(base, topdown=False):
        if Path(raiz) == base:
            continue
        try:
            if edad_minima_horas and _creado(os.stat(raiz)) > limite:
                continue
            if not os.listdir(raiz):
                os.rmdir(raiz)
        except OSError:
            pass


# ---------------------------------------------------------------- categorias especiales
class Papelera(Categoria):
    def analizar(self) -> Analisis:
        tam, n = sistema.papelera_info()
        return Analisis(bytes=tam, elementos=n)

    def limpiar(self, analisis: Analisis) -> Resultado:
        tam, n = sistema.papelera_info()
        ok = sistema.vaciar_papelera()
        return Resultado(liberado=tam if ok else 0, borrados=n if ok else 0,
                         aviso="" if ok else "Windows no permitió vaciar la Papelera.")


class OptimizacionEntrega(Categoria):
    """Caché de «Optimización de distribución»: se borra con el comando oficial de Windows."""

    def limpiar(self, analisis: Analisis) -> Resultado:
        try:
            sistema.powershell("Delete-DeliveryOptimizationCache -Force", tiempo=300)
            return Resultado(liberado=analisis.bytes, borrados=len(analisis.archivos))
        except Exception:     # noqa: BLE001 - si el comando no existe, a mano
            return super().limpiar(analisis)


def _parar_windows_update() -> None:
    sistema.ejecutar(["net", "stop", "wuauserv", "/y"], tiempo=120)
    sistema.ejecutar(["net", "stop", "bits", "/y"], tiempo=120)


def _arrancar_windows_update() -> None:
    sistema.ejecutar(["net", "start", "bits"], tiempo=120)
    sistema.ejecutar(["net", "start", "wuauserv"], tiempo=120)


# ---------------------------------------------------------------- restos de actualizaciones grandes
# Windows.old y las carpetas del instalador de Windows son de TrustedInstaller y tienen enlaces
# (junctions) que apuntan FUERA de ellas, p. ej. Windows.old\Users\x\Datos de programa ->
# C:\ProgramData de la Windows de ahora. Por eso NO se usa «takeown /R» ni «icacls /T» (probado:
# los dos siguen los enlaces y cambian el dueño y los permisos de lo que hay al otro lado) ni
# «robocopy /MIR /XJ» (probado: borra a traves del enlace). Se borra con la API de Windows en
# modo respaldo (SeBackup/SeRestore): no cambia dueños ni permisos y cada enlace se abre con
# FILE_FLAG_OPEN_REPARSE_POINT, asi que se borra el enlace y nunca lo que hay detras.
GRUPO_RESTOS = "Restos de Windows"
_INSTALADOR = ("SetupHost", "SetupPrep", "SetupPlatform", "SetupDiag", "MediaCreationTool",
               "Windows10UpgraderApp", "WindowsUpdateBox")
_DIAS_PARA_VOLVER = 10          # Windows deja volver a la version anterior 10 dias (por defecto)

# (clave, carpeta en la raiz del disco del sistema, nombre, descripcion, advertencia)
_RESTOS = (
    ("windows_old", "Windows.old", "Versión anterior de Windows (Windows.old)",
     "Copia de la versión de Windows anterior a la última actualización grande. Suele ocupar "
     "de 10 a 30 GB. No afecta los archivos ni los programas actuales.",
     "Sin Windows.old ya no se puede volver a la versión anterior de Windows "
     "(Configuración > Sistema > Recuperación > Volver). No se puede deshacer."),
    ("windows_bt", "$WINDOWS.~BT", "Archivos de instalación de Windows ($WINDOWS.~BT)",
     "Archivos del instalador de una actualización grande: copias de instalación, registros "
     "y datos para volver atrás.",
     "Una actualización de Windows a medias tendrá que descargarse de nuevo. Si la última "
     "actualización es reciente, también se pierde la opción de volver a la versión anterior."),
    ("windows_ws", "$Windows.~WS", "Descarga de la actualización de Windows ($Windows.~WS)",
     "Copia de instalación que bajaron el Asistente de actualización o la Herramienta de "
     "creación de medios.",
     "Una actualización de Windows a medias tendrá que descargarse de nuevo."),
    ("windows_q", "$WINDOWS.~Q", "Restos de una actualización antigua ($WINDOWS.~Q)",
     "Carpeta de las primeras actualizaciones de Windows 10. Ya no se usa.",
     "Se borra la carpeta completa, sin pasar por la Papelera."),
    ("windows_esd", "ESD", r"Instaladores de Windows descargados (C:\ESD)",
     "Copias del instalador de Windows (archivos .esd) que dejó la Herramienta de creación de "
     "medios o una reinstalación.",
     "«Restablecer este PC» tendrá que descargar la instalación de nuevo. Se borra la carpeta "
     "completa, sin pasar por la Papelera."),
)


def _unidad_sistema() -> str:
    u = os.environ.get("SystemDrive", "C:") or "C:"
    return u if re.fullmatch(r"[A-Za-z]:", u) else "C:"


def rutas_restos() -> dict[str, str]:
    """clave -> ruta exacta de cada carpeta de restos. Son las UNICAS que se pueden borrar enteras."""
    u = _unidad_sistema()
    return {clave: u + "\\" + carpeta for clave, carpeta, *_ in _RESTOS}


FILE_ATTRIBUTE_READONLY, FILE_ATTRIBUTE_DIRECTORY = 0x1, 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _normal(ruta: str) -> str:
    return os.path.normcase(os.path.abspath(ruta))


def comprobar_raiz(raiz: str, permitidas) -> str:
    """Devuelve `raiz` normalizada si es EXACTAMENTE una de `permitidas`, es una carpeta de verdad
    (no un enlace) y nada en su camino es un enlace. Si no, ValueError: no se borra nada."""
    norm = _normal(raiz)
    if norm not in {_normal(p) for p in permitidas}:
        raise ValueError(f"Ruta no permitida para borrar: {raiz}")
    if len(norm) <= 3 or norm == _normal(WINDIR) or _normal(WINDIR).startswith(norm + "\\"):
        raise ValueError(f"Ruta no permitida para borrar: {raiz}")
    try:
        st = os.lstat(norm)
    except OSError as e:
        raise ValueError(f"No existe: {raiz}") from e
    if not stat.S_ISDIR(st.st_mode) or getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"No es una carpeta normal (puede ser un enlace): {raiz}")
    if os.path.normcase(os.path.realpath(norm)) != norm:
        raise ValueError(f"La ruta pasa por un enlace: {raiz}")
    return os.path.abspath(raiz)


# --- API de Windows (modo respaldo) ----------------------------------------------------------
class _FILE_ID_BOTH_DIR_INFO(ctypes.Structure):
    _fields_ = [("NextEntryOffset", wintypes.DWORD), ("FileIndex", wintypes.DWORD),
                ("CreationTime", ctypes.c_longlong), ("LastAccessTime", ctypes.c_longlong),
                ("LastWriteTime", ctypes.c_longlong), ("ChangeTime", ctypes.c_longlong),
                ("EndOfFile", ctypes.c_longlong), ("AllocationSize", ctypes.c_longlong),
                ("FileAttributes", wintypes.DWORD), ("FileNameLength", wintypes.DWORD),
                ("EaSize", wintypes.DWORD), ("ShortNameLength", ctypes.c_byte),
                ("ShortName", ctypes.c_wchar * 12), ("FileId", ctypes.c_longlong),
                ("FileName", ctypes.c_wchar * 1)]


class _FILE_BASIC_INFO(ctypes.Structure):
    _fields_ = [("CreationTime", ctypes.c_longlong), ("LastAccessTime", ctypes.c_longlong),
                ("LastWriteTime", ctypes.c_longlong), ("ChangeTime", ctypes.c_longlong),
                ("FileAttributes", wintypes.DWORD)]


_OFFSET_NOMBRE = _FILE_ID_BOTH_DIR_INFO.FileName.offset
_FLAGS_ABRIR = 0x02000000 | 0x00200000     # FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT
_INVALIDO = wintypes.HANDLE(-1).value
_api = None


def _k32():
    global _api
    if _api is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.CreateFileW.restype = wintypes.HANDLE
        k.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                   wintypes.DWORD]
        k.GetFileInformationByHandleEx.restype = wintypes.BOOL
        k.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                 wintypes.DWORD]
        k.SetFileInformationByHandle.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        _api = k
    return _api


def _abrir(ruta: str, acceso: int):
    h = _k32().CreateFileW(ruta, acceso, 7, None, 3, _FLAGS_ABRIR, None)   # compartir todo, OPEN_EXISTING
    if h is None or h == _INVALIDO:
        raise OSError(ctypes.get_last_error(), "No se pudo abrir", ruta)
    return h


def _listar(carpeta: str) -> list[tuple[str, int, int, int, int]]:
    """(nombre, atributos, bytes, id de archivo, creacion) de lo que hay dentro de `carpeta`,
    leido en modo respaldo y sin seguir enlaces."""
    k = _k32()
    h = _abrir(carpeta, 0x0001 | 0x00100000)       # FILE_LIST_DIRECTORY | SYNCHRONIZE
    salida = []
    try:
        buf = ctypes.create_string_buffer(64 * 1024)
        base = ctypes.addressof(buf)
        clase = 11                                  # FileIdBothDirectoryRestartInfo
        while True:
            if not k.GetFileInformationByHandleEx(h, clase, buf, len(buf)):
                err = ctypes.get_last_error()
                if err == 18:                       # ERROR_NO_MORE_FILES
                    break
                raise OSError(err, "No se pudo leer la carpeta", carpeta)
            clase = 10                              # FileIdBothDirectoryInfo
            pos = 0
            while True:
                info = _FILE_ID_BOTH_DIR_INFO.from_address(base + pos)
                nombre = ctypes.wstring_at(base + pos + _OFFSET_NOMBRE, info.FileNameLength // 2)
                if nombre not in (".", ".."):
                    salida.append((nombre, info.FileAttributes, info.EndOfFile, info.FileId,
                                   info.CreationTime))
                if not info.NextEntryOffset:
                    break
                pos += info.NextEntryOffset
    finally:
        k.CloseHandle(h)
    return salida


def _borrar_uno(ruta: str, atributos: int) -> bool:
    """Borra un archivo, una carpeta vacia o un ENLACE (el enlace, nunca su destino)."""
    k = _k32()
    try:
        h = _abrir(ruta, 0x00010000 | 0x0100)       # DELETE | FILE_WRITE_ATTRIBUTES
    except OSError:
        return False
    try:
        # DELETE | POSIX_SEMANTICS | IGNORE_READONLY_ATTRIBUTE (Windows 10 1809+)
        flags = wintypes.DWORD(0x1 | 0x2 | 0x10)
        if k.SetFileInformationByHandle(h, 21, ctypes.byref(flags), ctypes.sizeof(flags)):
            return True
        if atributos & FILE_ATTRIBUTE_READONLY:     # plan B: quitar «solo lectura» y borrar
            basica = _FILE_BASIC_INFO(0, 0, 0, 0, (atributos & ~FILE_ATTRIBUTE_READONLY) or 0x80)
            k.SetFileInformationByHandle(h, 0, ctypes.byref(basica), ctypes.sizeof(basica))
        borrar = ctypes.c_ubyte(1)
        return bool(k.SetFileInformationByHandle(h, 4, ctypes.byref(borrar), 1))
    finally:
        k.CloseHandle(h)


def _ajustar_privilegios(nombres: tuple[str, ...], activar: bool) -> bool:
    """Activa (o vuelve a apagar) privilegios del proceso. True si se activaron todos."""
    try:
        from .rendimiento import _cambiar_privilegio
    except Exception:      # noqa: BLE001
        return False
    return all([_cambiar_privilegio(n, activar) for n in nombres])


_PRIV_LEER = ("SeBackupPrivilege",)
_PRIV_BORRAR = ("SeBackupPrivilege", "SeRestorePrivilege")


@dataclass
class Borrado:
    liberado: int = 0
    borrados: int = 0
    fallidos: int = 0
    raiz_borrada: bool = False


def _recorrer_protegido(raiz: str, al_archivo, al_carpeta_vacia) -> None:
    """Recorre `raiz` de abajo hacia arriba sin entrar NUNCA en enlaces. Llama a
    al_archivo(ruta, atributos, bytes, id) por cada archivo o enlace y a al_carpeta_vacia(ruta)
    por cada carpeta despues de su contenido (la raiz al final)."""
    pila = [(raiz, False)]
    while pila:
        carpeta, contenido_hecho = pila.pop()
        if contenido_hecho:
            al_carpeta_vacia(carpeta)
            continue
        pila.append((carpeta, True))
        try:
            hijos = _listar(carpeta)
        except OSError:
            continue
        for nombre, attr, tam, fid, _ in hijos:
            if "\\" in nombre or "/" in nombre or nombre in (".", ".."):
                continue        # nunca deberia pasar: no salirse de la carpeta
            ruta = carpeta + "\\" + nombre
            if attr & FILE_ATTRIBUTE_DIRECTORY and not attr & FILE_ATTRIBUTE_REPARSE_POINT:
                pila.append((ruta, False))
            else:
                al_archivo(ruta, attr, tam, fid)


def _larga(ruta: str) -> str:
    ruta = os.path.abspath(ruta)
    return ruta if ruta.startswith("\\\\?\\") else "\\\\?\\" + ruta


def medir_arbol(raiz: str) -> tuple[int, int]:
    """(bytes, archivos) de una carpeta protegida, sin seguir enlaces. Los archivos con varios
    nombres (enlaces duros, comunes en WinSxS) se cuentan una vez."""
    vistos: set[int] = set()
    total = [0, 0]

    def archivo(_ruta, attr, tam, fid):
        if attr & FILE_ATTRIBUTE_REPARSE_POINT:
            return
        total[1] += 1
        if fid not in vistos:
            vistos.add(fid)
            total[0] += tam

    _ajustar_privilegios(_PRIV_LEER, True)     # sin administrador no se activan: se lee lo que se pueda
    try:
        _recorrer_protegido(_larga(raiz), archivo, lambda _c: None)
    finally:
        _ajustar_privilegios(_PRIV_LEER, False)
    return total[0], total[1]


def borrar_arbol(raiz: str, permitidas) -> Borrado:
    """Borra la carpeta `raiz` completa, solo si es exactamente una de `permitidas`
    (ver comprobar_raiz). No va a la Papelera: Windows.old no cabe y Windows tampoco lo hace."""
    raiz = comprobar_raiz(raiz, permitidas)
    larga = _larga(raiz)
    r = Borrado()
    vistos: set[int] = set()

    def archivo(ruta, attr, tam, fid):
        if _borrar_uno(ruta, attr):
            r.borrados += 1
            if not attr & FILE_ATTRIBUTE_REPARSE_POINT and fid not in vistos:
                vistos.add(fid)
                r.liberado += tam
        else:
            r.fallidos += 1

    def carpeta(ruta):
        if _borrar_uno(ruta, FILE_ATTRIBUTE_DIRECTORY):
            if ruta == larga:
                r.raiz_borrada = True
        else:
            r.fallidos += 1

    _ajustar_privilegios(_PRIV_BORRAR, True)     # sin administrador no se activan: se lee lo que se pueda
    try:
        _recorrer_protegido(larga, archivo, carpeta)
    finally:
        _ajustar_privilegios(_PRIV_BORRAR, False)
    return r


def _fecha_corta(t: float, ahora: float | None = None) -> str:
    """El dia con el formato de la app (fechas.fecha sin hora)."""
    from datetime import datetime
    return fecha(t, hora=False, ahora=datetime.fromtimestamp(ahora) if ahora else None)


def aviso_antiguedad(clave: str, creada: float, ahora: float | None = None) -> str:
    """Texto para la columna «Resultado»: de cuando es la carpeta y, para Windows.old, si todavia
    se puede volver a la version anterior."""
    if not creada:
        return ""
    dias = int(((ahora or time.time()) - creada) // 86400)
    texto = en_frase(_fecha_corta(creada, ahora), de=True)
    texto = texto[:1].upper() + texto[1:]        # «Del 4 nov», «De ayer»
    if clave == "windows_old":
        quedan = _DIAS_PARA_VOLVER - dias
        if quedan > 0:
            texto += (f": aún puedes volver a la versión anterior "
                      f"(queda{'n' if quedan != 1 else ''} {quedan} día{'s' if quedan != 1 else ''})")
        else:
            texto += " (ya pasaron los días para volver)"
    return texto


class RestoDeActualizacion(Categoria):
    """Carpeta completa que deja una actualizacion grande de Windows. Nunca viene marcada, pide
    administrador, avisa antes de borrar y no entra en el mantenimiento automatico."""

    def __init__(self, clave: str, carpeta: str, nombre: str, descripcion: str, advertencia: str):
        ruta = rutas_restos()[clave]
        super().__init__(clave, nombre, f"{descripcion}\n\nCarpeta: {ruta}\n\n{advertencia}",
                         [(ruta.replace("$", "$$"), "contenido")],     # $$: expandvars deja «$»
                         marcada=False, requiere_admin=True, grupo=GRUPO_RESTOS, opcional=True,
                         procesos=_INSTALADOR, advertencia=advertencia, recordar_marca=False)
        self.ruta = ruta

    def existe(self) -> bool:
        try:
            comprobar_raiz(self.ruta, [self.ruta])
            return True
        except ValueError:
            return False

    def analizar(self) -> Analisis:
        if not self.existe():
            return Analisis()
        tam, n = medir_arbol(self.ruta)
        try:
            st = os.stat(self.ruta)
            creada = getattr(st, "st_birthtime", st.st_ctime)
        except OSError:
            creada = 0
        return Analisis(bytes=tam, elementos=n, aviso=aviso_antiguedad(self.clave, creada))

    def limpiar(self, analisis: Analisis) -> Resultado:
        abiertos_ = self.abiertos()
        if abiertos_:
            return Resultado(aviso="El instalador de Windows está en ejecución "
                                   f"({', '.join(abiertos_)}). Espera a que termine.")
        if not sistema.es_admin():
            return Resultado(aviso="Abre NightkeeperPC como administrador para limpiar esto.")
        try:
            b = borrar_arbol(self.ruta, [rutas_restos()[self.clave]])
        except ValueError as e:
            return Resultado(aviso=str(e))
        r = Resultado(liberado=b.liberado, borrados=b.borrados, en_uso=b.fallidos)
        if not b.raiz_borrada and b.fallidos:
            r.aviso = (f"{b.fallidos} archivos estaban en uso y no se borraron. Reinicia la PC y "
                       "vuelve a limpiar.")
        return r


def categorias_restos() -> list[Categoria]:
    return [RestoDeActualizacion(*datos) for datos in _RESTOS]


def _navegadores() -> list[tuple[str, str]]:
    objetivos = []
    for perfiles in (r"%LOCALAPPDATA%\Google\Chrome\User Data\*",
                     r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*",
                     r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\*",
                     r"%LOCALAPPDATA%\Vivaldi\User Data\*"):
        for sub in (r"Cache\Cache_Data", "Code Cache", "GPUCache", r"Service Worker\CacheStorage"):
            objetivos.append((perfiles + "\\" + sub, "contenido"))
    objetivos.append((r"%APPDATA%\Opera Software\Opera Stable\Cache", "contenido"))
    objetivos.append((r"%LOCALAPPDATA%\Opera Software\Opera Stable\Cache", "contenido"))
    objetivos.append((r"%LOCALAPPDATA%\Mozilla\Firefox\Profiles\*\cache2", "contenido"))
    return objetivos


class CacheConComando(Categoria):
    """Cache que su propia herramienta sabe podar (quita solo lo que ya no se usa)."""

    def __init__(self, *a, comando: list[str] | None = None, **k):
        super().__init__(*a, **k)
        self.comando = comando or []

    def limpiar(self, analisis: Analisis) -> Resultado:
        import shutil
        if self.comando and shutil.which(self.comando[0]):
            antes = analisis.bytes
            codigo, salida = sistema.ejecutar(self.comando, tiempo=900)
            despues = self.analizar().bytes
            return Resultado(liberado=max(0, antes - despues),
                             aviso="" if codigo == 0 else salida.strip()[-300:])
        return super().limpiar(analisis)       # la herramienta ya no esta: cache huerfana


_ELECTRON = ("Cache", "Code Cache", "GPUCache", "DawnGraphiteCache", "DawnWebGPUCache",
             "GrShaderCache", "ShaderCache")


def _electron(*bases: str) -> list[tuple[str, str]]:
    return [(b + "\\" + sub, "contenido") for b in bases for sub in _ELECTRON]


def _app(clave, nombre, procesos, *bases, extra=()) -> Categoria:
    return Categoria(clave, nombre, f"Archivos temporales de {nombre.split(' (')[0]}. Se vuelven "
                     "a crear solos. No toca tu sesión, mensajes ni configuración. Hay que cerrar "
                     "la app.",
                     _electron(*bases) + list(extra), marcada=False, grupo="Apps",
                     procesos=tuple(procesos), opcional=True)


def _dev(clave, nombre, desc, *rutas, comando=None) -> Categoria:
    if comando:
        return CacheConComando(clave, nombre, desc, [(r, "contenido") for r in rutas],
                               marcada=False, grupo="Programación", opcional=True, comando=comando)
    return Categoria(clave, nombre, desc, [(r, "contenido") for r in rutas], marcada=False,
                     grupo="Programación", opcional=True)


def categorias_apps() -> list[Categoria]:
    L, R = "%LOCALAPPDATA%", "%APPDATA%"
    return [
        _app("app_claude", "Claude Desktop", ["claude"], L + r"\Claude-Data\*", R + r"\Claude",
             L + r"\Claude-Data\*\Partitions\launch-preview-*"),
        _app("app_discord", "Discord", ["Discord", "DiscordPTB", "DiscordCanary"],
             R + r"\discord", R + r"\discordptb", R + r"\discordcanary"),
        _app("app_teams", "Microsoft Teams", ["ms-teams", "Teams"], R + r"\Microsoft\Teams",
             L + r"\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams\EBWebView\*"),
        _app("app_slack", "Slack", ["slack"], R + r"\Slack"),
        _app("app_code", "Visual Studio Code", ["Code"], R + r"\Code",
             extra=[(R + r"\Code\CachedData", "contenido"),
                    (R + r"\Code\CachedExtensionVSIXs", "contenido")]),
        _app("app_cursor", "Cursor", ["Cursor"], R + r"\Cursor"),
        _app("app_postman", "Postman", ["Postman"], R + r"\Postman"),
        _app("app_notion", "Notion", ["Notion"], R + r"\Notion"),
        _app("app_spotify", "Spotify", ["Spotify"], extra=[(L + r"\Spotify\Data", "contenido")]),
        _app("app_steam", "Steam (páginas de la tienda)", ["steam", "steamwebhelper"],
             extra=[(L + r"\Steam\htmlcache", "contenido")]),
    ]


def categorias_dev() -> list[Categoria]:
    L, U = "%LOCALAPPDATA%", "%USERPROFILE%"
    volver = "Se descarga de nuevo cuando un proyecto la necesita."
    return [
        _dev("dev_npm", "npm", "Paquetes de Node.js descargados. " + volver, L + r"\npm-cache\_cacache"),
        _dev("dev_pnpm", "pnpm", "Almacén de paquetes de pnpm. Solo se quita lo que ningún "
             "proyecto usa.", L + r"\pnpm\store", comando=["pnpm", "store", "prune"]),
        _dev("dev_yarn", "Yarn", "Paquetes de Yarn. " + volver, L + r"\Yarn\Cache"),
        _dev("dev_pip", "pip", "Paquetes de Python descargados. " + volver, L + r"\pip\cache"),
        _dev("dev_uv", "uv", "Caché de uv (Python). Solo se quita lo que ningún entorno usa.",
             L + r"\uv\cache", comando=["uv", "cache", "prune"]),
        _dev("dev_nuget", "NuGet (.NET)", "Paquetes de .NET. " + volver + " La siguiente "
             "compilación será más lenta.", U + r"\.nuget\packages"),
        _dev("dev_cargo", "Cargo (Rust)", "Descargas del registro de Rust. " + volver,
             U + r"\.cargo\registry\cache", U + r"\.cargo\registry\src"),
        _dev("dev_gradle", "Gradle (Java/Android)", "Caché de Gradle. " + volver, U + r"\.gradle\caches"),
        _dev("dev_go", "Go", "Archivos compilados de Go. Se vuelven a crear al compilar.",
             L + r"\go-build"),
        _dev("dev_playwright", "Navegadores de Playwright", "Navegadores para pruebas "
             "automáticas. Se reinstalan con «playwright install».", L + r"\ms-playwright"),
        _dev("dev_puppeteer", "Navegadores de Puppeteer", "Chrome para pruebas automáticas. "
             + volver, U + r"\.cache\puppeteer", U + r"\.cache\chrome-devtools-mcp"),
    ]


CHROMIUM = [("chrome", "Chrome", r"%LOCALAPPDATA%\Google\Chrome\User Data"),
            ("edge", "Edge", r"%LOCALAPPDATA%\Microsoft\Edge\User Data"),
            ("brave", "Brave", r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data"),
            ("vivaldi", "Vivaldi", r"%LOCALAPPDATA%\Vivaldi\User Data")]
HISTORIAL = ("History", "History-journal", "Visited Links", "Top Sites", "Top Sites-journal",
             "Shortcuts", "Shortcuts-journal", "Network Action Predictor",
             "Network Action Predictor-journal")
COOKIES = (r"Network\Cookies", r"Network\Cookies-journal", "Cookies", "Cookies-journal")


def categorias_privacidad() -> list[Categoria]:
    """Historial y cookies de cada navegador. Nunca marcadas: las cookies cierran tus sesiones."""
    salida = []
    for clave, nombre, base in CHROMIUM:
        proceso = "msedge" if clave == "edge" else clave
        salida.append(Categoria(
            f"hist_{clave}", f"Historial de {nombre}",
            "Páginas visitadas y sugerencias de la barra de direcciones. No toca favoritos, "
            "contraseñas ni pestañas abiertas.",
            [(base + "\\*\\" + f, "archivos") for f in HISTORIAL],
            marcada=False, grupo="Navegadores", procesos=(proceso,), opcional=True))
        salida.append(Categoria(
            f"cookies_{clave}", f"Cookies de {nombre}",
            "Tendrás que volver a iniciar sesión en los sitios web. No toca contraseñas "
            "guardadas.",
            [(base + "\\*\\" + f, "archivos") for f in COOKIES],
            marcada=False, grupo="Navegadores", procesos=(proceso,), opcional=True))
    salida.append(Categoria(
        "cookies_firefox", "Cookies de Firefox",
        "Tendrás que volver a iniciar sesión en los sitios web. El historial de Firefox se "
        "guarda junto con los marcadores y no se toca aquí: se borra desde Firefox.",
        [(r"%APPDATA%\Mozilla\Firefox\Profiles\*" + "\\" + f, "archivos")
         for f in ("cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm")],
        marcada=False, grupo="Navegadores", procesos=("firefox",), opcional=True))
    return salida


def todas(declarativas: bool = True) -> list[Categoria]:
    """Las de Windows, restos de actualizaciones, navegadores, apps y programacion que existen en
    esta PC, y despues las declarativas (limpiadores.json y winapp2.ini, si el usuario lo bajo)."""
    propias = [c for c in categorias() + categorias_restos() + categorias_privacidad()
               + categorias_apps() + categorias_dev() if c.existe()]
    if not declarativas:
        return propias
    from . import limpiadores
    cubiertas = [m for c in propias for p, modo in c.objetivos if modo == "contenido"
                 for m in glob.glob(os.path.expandvars(p))]
    try:
        return propias + limpiadores.todas(cubiertas)
    except Exception:      # noqa: BLE001 - un .ini roto no debe tumbar la limpieza
        return propias


def categorias() -> list[Categoria]:
    return [
        Categoria("temp_usuario", "Archivos temporales de programas",
                  "Archivos que los programas dejan al trabajar y ya no necesitan. Se conservan "
                  "los de las últimas 2 horas.\n\nCarpeta: %TEMP%",
                  [(r"%TEMP%", "contenido")], edad_minima_horas=2),
        Categoria("temp_windows", "Archivos temporales de Windows",
                  "Archivos que Windows deja al trabajar y ya no necesita. Se conservan los de "
                  "las últimas 2 horas.\n\nCarpeta: " + WINDIR + r"\Temp",
                  [(WINDIR + r"\Temp", "contenido")], edad_minima_horas=2, requiere_admin=True),
        Categoria("windows_update", "Descargas de Windows Update",
                  "Instaladores de actualizaciones que ya se instalaron. Windows Update se pausa "
                  "un momento mientras se borran.",
                  [(WINDIR + r"\SoftwareDistribution\Download", "contenido")], requiere_admin=True,
                  antes=_parar_windows_update, despues=_arrancar_windows_update),
        OptimizacionEntrega(
            "entrega", "Actualizaciones compartidas con otras PCs",
            "Copias de actualizaciones que Windows Update comparte con otras PCs de tu red o de "
            "internet. Windows las vuelve a bajar si le hacen falta.\n\n"
            "En Windows: caché de Optimización de distribución.",
            [(WINDIR + r"\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows"
              r"\DeliveryOptimization\Cache", "contenido")], requiere_admin=True),
        Categoria("errores", "Informes de fallos de Windows",
                  "Reportes que se guardan cuando un programa o Windows se cierra de golpe. Solo "
                  "sirven para diagnosticar fallos.\n\nIncluye volcados de memoria (.dmp) e "
                  "informes de errores de Windows (WER).",
                  [(r"%LOCALAPPDATA%\CrashDumps", "contenido"),
                   (PROGRAMDATA + r"\Microsoft\Windows\WER\ReportArchive", "contenido"),
                   (PROGRAMDATA + r"\Microsoft\Windows\WER\ReportQueue", "contenido"),
                   (r"%LOCALAPPDATA%\Microsoft\Windows\WER\ReportArchive", "contenido"),
                   (r"%LOCALAPPDATA%\Microsoft\Windows\WER\ReportQueue", "contenido"),
                   (WINDIR + r"\Minidump", "contenido"),
                   (WINDIR + r"\MEMORY.DMP", "archivos")]),
        Categoria("miniaturas", "Miniaturas de fotos y videos",
                  "Vistas previas que el Explorador guarda para mostrar las carpetas más rápido. "
                  "Se vuelven a crear al abrirlas. Las que estén en uso se omiten.",
                  [(r"%LOCALAPPDATA%\Microsoft\Windows\Explorer\thumbcache_*.db", "archivos"),
                   (r"%LOCALAPPDATA%\Microsoft\Windows\Explorer\iconcache_*.db", "archivos")]),
        Categoria("navegadores", "Caché de navegadores",
                  "Copias de páginas e imágenes que Chrome, Edge, Brave, Vivaldi, Opera y Firefox "
                  "guardan para cargar más rápido. No borra contraseñas, historial ni sesiones. "
                  "Con el navegador abierto, una parte se omite.",
                  _navegadores()),
        Categoria("sombreadores", "Caché de gráficos de juegos",
                  "Datos que la tarjeta de video prepara para dibujar juegos y apps. Se vuelven a "
                  "crear solos; los juegos tardan un poco más en cargar la primera vez.\n\n"
                  "Caché de sombreadores (shaders) de DirectX, NVIDIA y AMD.",
                  [(r"%LOCALAPPDATA%\D3DSCache", "contenido"),
                   (r"%LOCALAPPDATA%\NVIDIA\DXCache", "contenido"),
                   (r"%LOCALAPPDATA%\NVIDIA\GLCache", "contenido"),
                   (r"%LOCALAPPDATA%\AMD\DxCache", "contenido"),
                   (r"%LOCALAPPDATA%\AMD\DxcCache", "contenido")],
                  marcada=False),
        Categoria("prefetch", "Arranque rápido de programas (Prefetch)",
                  "Datos que Windows guarda para abrir los programas más rápido. Se vuelven a crear "
                  "solos; los programas tardan un poco más en abrir la primera vez.",
                  [(WINDIR + r"\Prefetch\*.pf", "archivos")], marcada=False, requiere_admin=True),
        Papelera("papelera", "Papelera de reciclaje",
                 "Vacía la Papelera de todos los discos. Lo que se borre ya no se puede "
                 "recuperar."),
    ]
