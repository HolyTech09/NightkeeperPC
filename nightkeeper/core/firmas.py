"""Firmas digitales de lo que corre solo: servicios, drivers y tareas programadas (idea de
System Informer y Sigcheck).

Casi todo lo legitimo esta firmado: Windows por Microsoft (muchas veces en un catalogo .cat, no
dentro del archivo) y los programas serios por su fabricante. Lo que no tiene firma, la tiene
rota o apunta a un archivo que ya no existe merece una mirada. Tambien las tareas que usan
PowerShell, cmd, wscript o rundll32 para correr algo desde AppData o Temp: es el patron tipico
del malware que se esconde detras de un programa de Windows firmado.

Solo se lee: nada se cambia. La verificacion es local (sin consultar revocaciones en internet).
"""
from __future__ import annotations

import ctypes
import os
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path

from . import rastreo

WINDIR = os.environ.get("WINDIR", r"C:\Windows")

# ---------------------------------------------------------------- WinVerifyTrust


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                ("d", ctypes.c_ubyte * 8)]


def _guid(a, b, c, d: bytes) -> _GUID:
    g = _GUID(a, b, c)
    g.d[:] = list(d)
    return g


GENERICO = _guid(0x00AAC56B, 0xCD44, 0x11D0, bytes([0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE]))
DRIVER = _guid(0xF750E6C3, 0x38EE, 0x11D1, bytes([0x85, 0xE5, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE]))


class _ArchivoWT(ctypes.Structure):
    _fields_ = [("cbStruct", wintypes.DWORD), ("pcwszFilePath", wintypes.LPCWSTR),
                ("hFile", wintypes.HANDLE), ("pgKnownSubject", ctypes.c_void_p)]


class _CatalogoWT(ctypes.Structure):
    _fields_ = [("cbStruct", wintypes.DWORD), ("dwCatalogVersion", wintypes.DWORD),
                ("pcwszCatalogFilePath", wintypes.LPCWSTR), ("pcwszMemberTag", wintypes.LPCWSTR),
                ("pcwszMemberFilePath", wintypes.LPCWSTR), ("hMemberFile", wintypes.HANDLE),
                ("pbCalculatedFileHash", ctypes.c_void_p), ("cbCalculatedFileHash", wintypes.DWORD),
                ("pcCatalogContext", ctypes.c_void_p), ("hCatAdmin", wintypes.HANDLE)]


class _DatosWT(ctypes.Structure):
    _fields_ = [("cbStruct", wintypes.DWORD), ("pPolicyCallbackData", ctypes.c_void_p),
                ("pSIPClientData", ctypes.c_void_p), ("dwUIChoice", wintypes.DWORD),
                ("fdwRevocationChecks", wintypes.DWORD), ("dwUnionChoice", wintypes.DWORD),
                ("pInfo", ctypes.c_void_p), ("dwStateAction", wintypes.DWORD),
                ("hWVTStateData", wintypes.HANDLE), ("pwszURLReference", wintypes.LPWSTR),
                ("dwProvFlags", wintypes.DWORD), ("dwUIContext", wintypes.DWORD),
                ("pSignatureSettings", ctypes.c_void_p)]


class _InfoCatalogo(ctypes.Structure):
    _fields_ = [("cbStruct", wintypes.DWORD), ("wszCatalogFile", wintypes.WCHAR * 260)]


class _CertProv(ctypes.Structure):          # CRYPT_PROVIDER_CERT: solo lo que se usa
    _fields_ = [("cbStruct", wintypes.DWORD), ("pCert", ctypes.c_void_p)]


_wt = ctypes.WinDLL("wintrust")
_c32 = ctypes.WinDLL("crypt32")
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_wt.WinVerifyTrust.argtypes = [wintypes.HWND, ctypes.POINTER(_GUID), ctypes.c_void_p]
_wt.WinVerifyTrust.restype = ctypes.c_long
_wt.WTHelperProvDataFromStateData.argtypes = [wintypes.HANDLE]
_wt.WTHelperProvDataFromStateData.restype = ctypes.c_void_p
_wt.WTHelperGetProvSignerFromChain.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_wt.WTHelperGetProvSignerFromChain.restype = ctypes.c_void_p
_wt.WTHelperGetProvCertFromChain.argtypes = [ctypes.c_void_p, wintypes.DWORD]
_wt.WTHelperGetProvCertFromChain.restype = ctypes.POINTER(_CertProv)
_wt.CryptCATAdminAcquireContext2.argtypes = [ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p,
                                             wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD]
_wt.CryptCATAdminAcquireContext2.restype = wintypes.BOOL
_wt.CryptCATAdminCalcHashFromFileHandle2.argtypes = [wintypes.HANDLE, wintypes.HANDLE,
                                                     ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
                                                     wintypes.DWORD]
_wt.CryptCATAdminCalcHashFromFileHandle2.restype = wintypes.BOOL
_wt.CryptCATAdminEnumCatalogFromHash.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                                 wintypes.DWORD, ctypes.c_void_p]
_wt.CryptCATAdminEnumCatalogFromHash.restype = wintypes.HANDLE
_wt.CryptCATCatalogInfoFromContext.argtypes = [wintypes.HANDLE, ctypes.POINTER(_InfoCatalogo), wintypes.DWORD]
_wt.CryptCATCatalogInfoFromContext.restype = wintypes.BOOL
_wt.CryptCATAdminReleaseCatalogContext.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.DWORD]
_wt.CryptCATAdminReleaseContext.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_c32.CertGetNameStringW.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                    wintypes.LPWSTR, wintypes.DWORD]
_c32.CertGetNameStringW.restype = wintypes.DWORD
_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.CloseHandle.argtypes = [wintypes.HANDLE]

SIN_FIRMA = (0x800B0100, 0x800B0003, 0x80092009)   # sin firma / forma no reconocida
VENCIDA = 0x800B0101
MALA = {0x80096010: "el archivo fue modificado después de firmarlo",
        0x800B0109: "firmado con un certificado en el que Windows no confía",
        0x800B010C: "el certificado fue anulado (revocado)", 0x800B0111: "el firmante está bloqueado en esta PC",
        0x80096019: "la firma está dañada",
        0x800B010A: "falta parte de la firma para comprobarla (cadena de certificados incompleta)"}


def _firmante(estado) -> str:
    try:
        prov = _wt.WTHelperProvDataFromStateData(estado)
        sgnr = _wt.WTHelperGetProvSignerFromChain(prov, 0, False, 0) if prov else None
        cert = _wt.WTHelperGetProvCertFromChain(sgnr, 0) if sgnr else None
        if not cert or not cert.contents.pCert:
            return ""
        buf = ctypes.create_unicode_buffer(256)
        _c32.CertGetNameStringW(cert.contents.pCert, 4, 0, None, buf, 256)   # SIMPLE_DISPLAY
        return buf.value
    except (OSError, ValueError):
        return ""


def _verificar(union: int, info, accion: _GUID) -> tuple[int, str]:
    datos = _DatosWT()
    datos.cbStruct = ctypes.sizeof(datos)
    datos.dwUIChoice = 2                          # sin ventanas
    datos.fdwRevocationChecks = 0
    datos.dwUnionChoice = union
    datos.pInfo = ctypes.cast(ctypes.pointer(info), ctypes.c_void_p)
    datos.dwStateAction = 1                       # VERIFY
    datos.dwProvFlags = 0x10 | 0x1000             # sin revocacion, sin bajar nada de internet
    r = _wt.WinVerifyTrust(None, ctypes.byref(accion), ctypes.byref(datos)) & 0xFFFFFFFF
    quien = _firmante(datos.hWVTStateData) if r in (0, VENCIDA) else ""
    datos.dwStateAction = 2                       # CLOSE
    _wt.WinVerifyTrust(None, ctypes.byref(accion), ctypes.byref(datos))
    return r, quien


def _catalogo(ruta: str) -> tuple[int, str] | None:
    """Firma por catalogo (asi vienen casi todos los archivos de Windows). None si no hay."""
    h = _k32.CreateFileW(ruta, 0x80000000, 7, None, 3, 0, None)       # GENERIC_READ, compartido
    if not h or h == wintypes.HANDLE(-1).value:
        return None
    try:
        for algoritmo in ("SHA256", "SHA1"):
            admin = wintypes.HANDLE()
            if not _wt.CryptCATAdminAcquireContext2(ctypes.byref(admin), None, algoritmo, None, 0):
                continue
            try:
                n = wintypes.DWORD(64)
                hash_ = (ctypes.c_ubyte * 64)()
                if not _wt.CryptCATAdminCalcHashFromFileHandle2(admin, h, ctypes.byref(n), hash_, 0):
                    continue
                cat = _wt.CryptCATAdminEnumCatalogFromHash(admin, hash_, n.value, 0, None)
                if not cat:
                    continue
                try:
                    ci = _InfoCatalogo()
                    ci.cbStruct = ctypes.sizeof(ci)
                    if not _wt.CryptCATCatalogInfoFromContext(cat, ctypes.byref(ci), 0):
                        continue
                    etiqueta = "".join(f"{b:02X}" for b in hash_[:n.value])
                    info = _CatalogoWT()
                    info.cbStruct = ctypes.sizeof(info)
                    info.pcwszCatalogFilePath = ci.wszCatalogFile
                    info.pcwszMemberTag = etiqueta
                    info.pcwszMemberFilePath = ruta
                    info.hMemberFile = h
                    info.pbCalculatedFileHash = ctypes.cast(hash_, ctypes.c_void_p)
                    info.cbCalculatedFileHash = n.value
                    info.hCatAdmin = admin
                    r = _verificar(2, info, GENERICO)
                    if r[0]:
                        r = _verificar(2, info, DRIVER)
                    return r
                finally:
                    _wt.CryptCATAdminReleaseCatalogContext(admin, cat, 0)
            finally:
                _wt.CryptCATAdminReleaseContext(admin, 0)
    finally:
        _k32.CloseHandle(h)
    return None


@dataclass
class Firma:
    estado: str            # "valida", "vencida", "sin firma", "invalida", "no existe"
    firmante: str = ""
    detalle: str = ""

    @property
    def microsoft(self) -> bool:
        return self.estado == "valida" and self.firmante.lower().startswith("microsoft")


def firma(ruta: str) -> Firma:
    """Verifica la firma de un archivo: la de adentro y, si no tiene, la de los catalogos."""
    if not ruta or not os.path.isfile(ruta):
        return Firma("no existe", detalle="el archivo ya no existe")
    info = _ArchivoWT()
    info.cbStruct = ctypes.sizeof(info)
    info.pcwszFilePath = ruta
    try:
        r, quien = _verificar(1, info, GENERICO)
        if r in SIN_FIRMA:
            cat = _catalogo(ruta)
            if cat is not None:
                r, quien = cat
    except OSError as e:
        return Firma("invalida", detalle=f"no se pudo verificar ({e})")
    if r == 0:
        return Firma("valida", quien)
    if r == VENCIDA:
        return Firma("vencida", quien, "el certificado venció y la firma no tiene fecha comprobable (sello de tiempo)")
    if r in SIN_FIRMA:
        return Firma("sin firma")
    return Firma("invalida", quien, MALA.get(r, f"la firma no es válida (0x{r:08X})"))


# ---------------------------------------------------------------- que corre solo
HOSTS = {"powershell.exe", "pwsh.exe", "cmd.exe", "wscript.exe", "cscript.exe", "mshta.exe",
         "rundll32.exe", "regsvr32.exe", "conhost.exe"}
SOSPECHOSAS = re.compile(r"(?i)\\appdata\\|\\temp\\|\\users\\public\\|\\programdata\\[^\\]+\.(?:exe|dll|ps1|vbs|js|bat|cmd)|"
                         r"\\downloads\\|-enc(?:odedcommand)?\s|frombase64string|downloadstring|iex\s*\(")
ARCHIVO_EN_ARGS = re.compile(r'(?i)"?([a-z]:\\[^"]+?\.(?:exe|dll|ps1|vbs|vbe|js|jse|bat|cmd|hta|wsf))\b')


@dataclass
class Elemento:
    tipo: str              # "Servicio", "Driver", "Tarea"
    nombre: str            # nombre visible
    clave: str             # nombre del servicio o ruta de la tarea
    ruta: str              # archivo que corre
    comando: str = ""      # linea completa (tareas) o ImagePath
    activo: bool = True
    firma: Firma = field(default_factory=lambda: Firma("no existe"))
    aviso: str = ""        # por que conviene mirarlo ("" = nada raro)

    @property
    def de_windows_sin_archivo(self) -> bool:
        """Tarea de Windows que apunta a un archivo que el propio Windows ya quito: no hace nada."""
        return (self.firma.estado == "no existe" and self.tipo == "Tarea"
                and self.clave.lower().startswith("\\microsoft\\")
                and self.ruta.lower().startswith(WINDIR.lower()))

    @property
    def gravedad(self) -> int:
        """0 = nada, 1 = mirar, 2 = sospechoso."""
        if self.de_windows_sin_archivo:
            return 0
        if self.firma.estado in ("invalida",) or (self.aviso and self.firma.estado != "valida"):
            return 2
        if self.firma.estado in ("sin firma", "no existe", "vencida") or self.aviso:
            return 1
        return 0


def _ruta(cmd: str) -> str:
    r = rastreo.ruta_de_comando(cmd)
    if r:
        return r
    c = os.path.expandvars((cmd or "").strip().strip('"'))
    if c and not re.match(r"^[A-Za-z]:\\", c) and "\\" not in c:        # «svchost.exe»
        for base in ("System32", "SysWOW64"):
            p = os.path.join(WINDIR, base, c if c.lower().endswith(".exe") else c + ".exe")
            if os.path.isfile(p):
                return p.lower()
    return ""


def servicios() -> list[Elemento]:
    """Servicios y drivers (todo lo de HKLM\\SYSTEM\\CurrentControlSet\\Services con archivo)."""
    import winreg
    base = r"SYSTEM\CurrentControlSet\Services"
    salida = []
    for s in rastreo._subclaves(rastreo.HKLM, base):
        clave = f"{base}\\{s}"
        try:
            with rastreo._abrir(rastreo.HKLM, clave) as k:
                tipo = int(winreg.QueryValueEx(k, "Type")[0])
                try:
                    inicio = int(winreg.QueryValueEx(k, "Start")[0])
                except OSError:
                    inicio = 3
        except (OSError, ValueError):
            continue
        imagen = rastreo._leer(rastreo.HKLM, clave, "ImagePath")
        dll = rastreo._leer(rastreo.HKLM, f"{clave}\\Parameters", "ServiceDll")
        driver = bool(tipo & 0x3)                    # 1 kernel, 2 sistema de archivos
        if not (tipo & 0x3 or tipo & 0x30):
            continue
        if driver and not imagen:
            imagen = os.path.join(WINDIR, "System32", "drivers", s + ".sys")
        if not imagen:
            continue
        visible = rastreo._leer(rastreo.HKLM, clave, "DisplayName")
        if not visible or visible.startswith("@"):
            visible = s
        ruta = _ruta(dll) if dll else _ruta(imagen)
        salida.append(Elemento("Driver" if driver else "Servicio", visible, s, ruta,
                               dll or imagen, inicio != 4))
    return salida


def tareas() -> list[Elemento]:
    """Todas las tareas programadas con un programa que correr (incluidas las de \\Microsoft)."""
    raiz = Path(WINDIR) / "System32" / "Tasks"
    salida = []
    for actual, _, archivos in os.walk(raiz):
        for a in archivos:
            f = Path(actual) / a
            try:
                datos = f.read_bytes()
                texto = datos.decode("utf-16") if datos[:2] in (b"\xff\xfe", b"\xfe\xff") else \
                    datos.decode("utf-8", errors="replace")
                arbol = ET.fromstring(texto.lstrip("\ufeff"))
            except (OSError, ET.ParseError, UnicodeDecodeError):
                continue
            comando, argumentos, activa = "", "", True
            for nodo in arbol.iter():
                fin = nodo.tag.rsplit("}", 1)[-1]
                if fin == "Command" and nodo.text and not comando:
                    comando = nodo.text.strip()
                elif fin == "Arguments" and nodo.text and not argumentos:
                    argumentos = nodo.text.strip()
                elif fin == "Enabled" and (nodo.text or "").strip().lower() == "false":
                    padre = [p for p in arbol.iter() if nodo in list(p)]
                    if padre and padre[0].tag.rsplit("}", 1)[-1] == "Settings":
                        activa = False
            if not comando:
                continue                                # tareas COM (sin programa)
            ruta_tarea = "\\" + str(f.relative_to(raiz))
            salida.append(Elemento("Tarea", ruta_tarea, ruta_tarea, _ruta(comando),
                                   f"{comando} {argumentos}".strip(), activa))
    return salida


def aviso(e: Elemento) -> str:
    """Patrones de malware: un programa de Windows firmado que corre algo de una carpeta
    donde cualquiera escribe, o un servicio cuyo archivo vive ahi."""
    nombre = os.path.basename(e.ruta)
    if e.tipo == "Tarea" and nombre in HOSTS:
        args = e.comando[len(e.comando.split(" ")[0]):] if e.comando else ""
        if SOSPECHOSAS.search(args):
            return f"usa {nombre} para abrir algo desde una carpeta personal o temporal, como hacen muchos virus"
    if e.tipo != "Tarea" and SOSPECHOSAS.search(e.ruta + "\\"):
        return "el archivo está en una carpeta donde cualquier programa puede escribir"
    return ""


def objetivo_real(e: Elemento) -> str:
    """Si una tarea usa un programa de Windows para correr otro archivo, ese archivo."""
    if e.tipo == "Tarea" and os.path.basename(e.ruta) in HOSTS:
        m = ARCHIVO_EN_ARGS.search(os.path.expandvars(e.comando[len(e.comando.split(" ")[0]):]))
        if m and not m.group(1).lower().startswith(WINDIR.lower()):
            return m.group(1)
    return ""


def revisar(avisar=lambda _: None) -> list[Elemento]:
    """Todo lo que corre solo, con su firma. Ordenado: lo mas raro primero."""
    avisar("Leyendo servicios, drivers y tareas…")
    lista = servicios() + tareas()
    for e in lista:
        otro = objetivo_real(e)
        if otro:                      # se verifica el script/DLL, no powershell.exe
            e.ruta = otro.lower()
    rutas = sorted({e.ruta for e in lista})
    hechas = [0]

    def una(r):
        f = firma(r)
        hechas[0] += 1
        if hechas[0] % 50 == 0:
            avisar(f"Verificando firmas… {hechas[0]} de {len(rutas)}")
        return r, f

    with ThreadPoolExecutor(8) as ex:
        firmas = dict(ex.map(una, rutas))
    for e in lista:
        e.firma = firmas.get(e.ruta, Firma("no existe", detalle="no se pudo saber qué archivo corre"))
        e.aviso = aviso(e)
    lista.sort(key=lambda e: (-e.gravedad, e.firma.microsoft, e.tipo, e.nombre.lower()))
    return lista


def describir(e: Elemento) -> str:
    f = e.firma
    if f.estado == "valida":
        texto = f"Firmado por {f.firmante or 'un fabricante'}"
    elif f.estado == "vencida":
        texto = f"Firma vencida ({f.firmante})" if f.firmante else "Firma vencida"
    elif f.estado == "sin firma":
        texto = "Sin firma digital"
    elif e.de_windows_sin_archivo:
        texto = "Tarea de Windows sin efecto: Windows ya no trae ese archivo"
    elif f.estado == "no existe":
        texto = "El archivo no existe" + (f" ({f.detalle})" if "no se pudo" in f.detalle else
                                          " (resto de un programa desinstalado)")
    else:
        texto = f"Firma no válida: {f.detalle}"
    if e.aviso:
        texto += f" · {e.aviso}"
    if not e.activo:
        texto += " · desactivado"
    return texto
