"""Usuario real de la sesion y sus carpetas.

En PCs donde el administrador es OTRA cuenta (laptops de empresa), al abrir NightkeeperPC elevado
Windows lo corre con el perfil del administrador: %USERPROFILE%, %TEMP%, HKCU... apuntan al
perfil equivocado. `ajustar()` detecta al usuario que tiene la sesion abierta y hace que todo
el programa trabaje sobre sus carpetas y su parte del registro. Debe llamarse ANTES de importar
los demas modulos, porque algunos guardan winreg.HKEY_CURRENT_USER al importarse.

Tambien resuelve carpetas como Escritorio o Documentos, que pueden estar en OneDrive u otra unidad.
"""
from __future__ import annotations

import ctypes
import os
import winreg
from ctypes import wintypes
from pathlib import Path

SID_REAL: str | None = None          # SID del usuario de la sesion si es distinto del proceso
USUARIO_REAL: str = ""
_clave_hkcu = None                    # se guarda para que el handle no se cierre

_CARPETAS = {"Desktop": "Desktop", "Personal": "Documents", "{374DE290-123F-4565-9164-39C4925E467B}":
             "Downloads", "My Pictures": "Pictures", "My Music": "Music", "My Video": "Videos"}


def _usuario_sesion() -> tuple[str, str]:
    """(dominio, usuario) de la sesion de Windows donde corre este proceso."""
    wts = ctypes.WinDLL("wtsapi32")
    WTS_USERNAME, WTS_DOMAIN = 5, 7
    res = []
    for clase in (WTS_DOMAIN, WTS_USERNAME):
        buf, n = wintypes.LPWSTR(), wintypes.DWORD()
        if not wts.WTSQuerySessionInformationW(None, wintypes.DWORD(-1 & 0xFFFFFFFF), clase,
                                               ctypes.byref(buf), ctypes.byref(n)):
            return "", ""
        res.append(buf.value or "")
        wts.WTSFreeMemory(buf)
    return res[0], res[1]


def _sid_de(cuenta: str) -> str:
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    sid = ctypes.create_string_buffer(256)
    tam_sid, tam_dom = wintypes.DWORD(256), wintypes.DWORD(256)
    dominio = ctypes.create_unicode_buffer(256)
    uso = wintypes.DWORD()
    if not adv.LookupAccountNameW(None, cuenta, sid, ctypes.byref(tam_sid), dominio,
                                  ctypes.byref(tam_dom), ctypes.byref(uso)):
        return ""
    texto = wintypes.LPWSTR()
    if not adv.ConvertSidToStringSidW(sid, ctypes.byref(texto)):
        return ""
    valor = texto.value or ""
    ctypes.windll.kernel32.LocalFree(texto)
    return valor


def _usuario_proceso() -> str:
    buf, n = ctypes.create_unicode_buffer(257), wintypes.DWORD(257)
    ctypes.windll.advapi32.GetUserNameW(buf, ctypes.byref(n))
    return buf.value


def _perfil_de(sid: str) -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            rf"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\{sid}") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "ProfileImagePath")[0])
    except OSError:
        return ""


def ajustar() -> str:
    """Si el proceso corre con otra cuenta que la de la sesion, cambia al perfil de la sesion.

    Devuelve un texto para mostrar (vacio si no hizo falta)."""
    global SID_REAL, USUARIO_REAL, _clave_hkcu
    try:
        dominio, usuario = _usuario_sesion()
        if not usuario or usuario.lower() == _usuario_proceso().lower():
            return ""
        sid = _sid_de(f"{dominio}\\{usuario}" if dominio else usuario)
        perfil = _perfil_de(sid) if sid else ""
        if not perfil or not os.path.isdir(perfil):
            return ""
        _clave_hkcu = winreg.OpenKey(winreg.HKEY_USERS, sid, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return ""          # la colmena no esta cargada o no hay permiso: se queda como estaba
    except Exception:     # noqa: BLE001
        return ""
    SID_REAL, USUARIO_REAL = sid, usuario
    winreg.HKEY_CURRENT_USER = _clave_hkcu
    local = os.path.join(perfil, "AppData", "Local")
    os.environ.update({
        "USERPROFILE": perfil, "USERNAME": usuario,
        "HOMEDRIVE": perfil[:2], "HOMEPATH": perfil[2:],
        "APPDATA": os.path.join(perfil, "AppData", "Roaming"),
        "LOCALAPPDATA": local,
        "TEMP": os.path.join(local, "Temp"), "TMP": os.path.join(local, "Temp"),
    })
    return (f"NightkeeperPC se abrió con otra cuenta de administrador; trabaja con las carpetas de "
            f"{usuario}.")


def ruta_reg(ruta: str) -> str:
    """Traduce HKCU\\... a HKU\\<sid>\\... para reg.exe cuando se cambio de perfil."""
    if SID_REAL:
        for prefijo in ("HKCU\\", "HKEY_CURRENT_USER\\"):
            if ruta.upper().startswith(prefijo):
                return f"HKU\\{SID_REAL}\\" + ruta[len(prefijo):]
    return ruta


def carpeta(nombre: str) -> Path:
    """Carpeta real del usuario: 'Desktop', 'Documents' o 'Downloads' (puede estar en OneDrive)."""
    perfil = os.environ.get("USERPROFILE", str(Path.home()))
    for valor, corto in _CARPETAS.items():
        if corto != nombre:
            continue
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                ruta = winreg.QueryValueEx(k, valor)[0]
            ruta = ruta.replace("%USERPROFILE%", perfil).replace("%userprofile%", perfil)
            ruta = os.path.expandvars(ruta)
            if os.path.isdir(ruta):
                return Path(ruta)
        except OSError:
            pass
    return Path(perfil) / nombre
