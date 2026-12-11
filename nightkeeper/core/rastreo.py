"""Rastreo profundo: todo lo que en Windows apunta a un programa aunque no lleve su nombre.

Se arma un indice una sola vez (servicios, tareas programadas, programas de inicio, App Paths,
componentes COM, tipos de archivo y reglas del firewall) con la ruta del .exe/.dll al que
apunta cada cosa. Despues, para cada programa, basta ver que referencias caen dentro de su
carpeta. El mismo indice sirve para encontrar restos de programas desinstalados hace tiempo:
cosas que apuntan a archivos que ya no existen.
"""
from __future__ import annotations

import os
import re
import winreg
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

HKLM, HKCU = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
VISTA64 = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
WINDIR = os.environ.get("WINDIR", r"C:\Windows")
NOMBRE = {HKLM: "HKLM", HKCU: "HKCU"}
REGLAS_FIREWALL = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\FirewallRules"


@dataclass
class Referencia:
    tipo: str          # servicio, tarea, valor, registro, firewall
    ruta: str          # nombre del servicio, ruta de la tarea, clave del registro o id de la regla
    extra: str         # nombre del valor (tipo «valor») o nombre visible de la regla
    objetivo: str      # ruta del archivo al que apunta, en minusculas ("" si no se sabe)
    nombre: str        # nombre que se muestra / con el que se compara
    donde: str         # explicacion para el usuario


# ---------------------------------------------------------------- utilidades
def ruta_de_comando(cmd: str) -> str:
    """De «"C:\\X\\a.exe" -b» o «C:\\X\\a.exe -b» saca «c:\\x\\a.exe». "" si no es ruta absoluta."""
    if not cmd:
        return ""
    c = os.path.expandvars(str(cmd)).strip()
    c = re.sub(r"^\\\?\?\\", "", c)
    c = re.sub(r"(?i)^\\systemroot\\", lambda _: WINDIR + "\\", c)
    if c.startswith('"'):
        c = c[1:].split('"', 1)[0]
    else:
        m = re.match(r"(?i)^(.*?\.(exe|dll|ocx|sys|cpl|com|bat|cmd|scr|msc|ax|jar))\b", c)
        c = m.group(1) if m else c.split(" ")[0]
    if re.match(r"(?i)^system32\\", c):
        c = os.path.join(WINDIR, c)
    if not re.match(r"^[A-Za-z]:\\", c):
        return ""
    return os.path.normpath(c).lower()


def _abrir(colmena, ruta, vista=VISTA64):
    return winreg.OpenKey(colmena, ruta, 0, vista)


def _subclaves(colmena, ruta) -> list[str]:
    try:
        with _abrir(colmena, ruta) as k:
            n = winreg.QueryInfoKey(k)[0]
            salida = []
            for i in range(n):
                try:
                    salida.append(winreg.EnumKey(k, i))
                except OSError:
                    break
            return salida
    except OSError:
        return []


def _valores(colmena, ruta) -> list[tuple[str, object]]:
    try:
        with _abrir(colmena, ruta) as k:
            n = winreg.QueryInfoKey(k)[1]
            salida = []
            for i in range(n):
                try:
                    nombre, dato, _ = winreg.EnumValue(k, i)
                    salida.append((nombre, dato))
                except OSError:
                    break
            return salida
    except OSError:
        return []


def _leer(colmena, ruta, valor="") -> str:
    try:
        with _abrir(colmena, ruta) as k:
            return str(winreg.QueryValueEx(k, valor)[0])
    except OSError:
        return ""


# ---------------------------------------------------------------- fuentes
def _servicios() -> list[Referencia]:
    base = r"SYSTEM\CurrentControlSet\Services"
    refs = []
    for s in _subclaves(HKLM, base):
        imagen = _leer(HKLM, f"{base}\\{s}", "ImagePath")
        dll = _leer(HKLM, f"{base}\\{s}\\Parameters", "ServiceDll")
        if not imagen:
            continue
        visible = _leer(HKLM, f"{base}\\{s}", "DisplayName")
        if visible.startswith("@"):
            visible = s
        objetivo = ruta_de_comando(dll) if dll else ruta_de_comando(imagen)
        refs.append(Referencia("servicio", s, visible or s, objetivo, visible or s,
                               f"Servicio en segundo plano «{visible or s}»"))
    return refs


def _tareas() -> list[Referencia]:
    raiz = Path(WINDIR) / "System32" / "Tasks"
    refs = []
    for actual, carpetas, archivos in os.walk(raiz):
        if Path(actual) == raiz and "Microsoft" in carpetas:
            carpetas.remove("Microsoft")            # las de Windows no se tocan
        for a in archivos:
            f = Path(actual) / a
            try:
                datos = f.read_bytes()
                texto = datos.decode("utf-16") if datos[:2] in (b"\xff\xfe", b"\xfe\xff") else \
                    datos.decode("utf-8", errors="replace")
                arbol = ET.fromstring(texto.lstrip("\ufeff"))
            except (OSError, ET.ParseError, UnicodeDecodeError):
                continue
            comando = ""
            for nodo in arbol.iter():
                if nodo.tag.endswith("Command") and nodo.text:
                    comando = nodo.text.strip()
                    break
            ruta_tarea = "\\" + str(f.relative_to(raiz))
            refs.append(Referencia("tarea", ruta_tarea, "", ruta_de_comando(comando), f.name,
                                   f"Tarea programada «{ruta_tarea}»"))
    return refs


def _inicio() -> list[Referencia]:
    refs = []
    for colmena in (HKCU, HKLM):
        for ruta in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
                     r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run",
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\RunOnce"):
            for nombre, dato in _valores(colmena, ruta):
                if nombre and isinstance(dato, str):
                    refs.append(Referencia("valor", f"{NOMBRE[colmena]}\\{ruta}", nombre,
                                           ruta_de_comando(dato), nombre,
                                           "Inicio automático con Windows"))
    return refs


def _app_paths() -> list[Referencia]:
    refs = []
    for colmena in (HKCU, HKLM):
        for ruta in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"):
            for exe in _subclaves(colmena, ruta):
                destino = _leer(colmena, f"{ruta}\\{exe}")
                refs.append(Referencia("registro", f"{NOMBRE[colmena]}\\{ruta}\\{exe}", "",
                                       ruta_de_comando(destino), Path(exe).stem,
                                       "Atajo para abrirlo desde Ejecutar (App Paths)"))
    return refs


def _clases() -> list[Referencia]:
    """Componentes COM (CLSID) y tipos de archivo (ProgID) que apuntan a un .exe/.dll."""
    refs = []
    for colmena, ruta in ((HKLM, r"SOFTWARE\Classes"), (HKLM, r"SOFTWARE\WOW6432Node\Classes"),
                          (HKCU, r"Software\Classes")):
        for clsid in _subclaves(colmena, ruta + r"\CLSID"):
            base = f"{ruta}\\CLSID\\{clsid}"
            destino = _leer(colmena, base + r"\InprocServer32") or _leer(colmena, base + r"\LocalServer32")
            objetivo = ruta_de_comando(destino)
            if objetivo:
                refs.append(Referencia("registro", f"{NOMBRE[colmena]}\\{base}", "", objetivo,
                                       _leer(colmena, base) or clsid, "Componente que usan otros programas (COM)"))
        if "WOW6432Node" in ruta:
            continue
        for progid in _subclaves(colmena, ruta):
            if progid.startswith((".", "*")) or progid in ("CLSID", "Interface", "TypeLib",
                                                           "AppID", "Installer", "Local Settings"):
                continue
            destino = _leer(colmena, f"{ruta}\\{progid}\\shell\\open\\command")
            objetivo = ruta_de_comando(destino)
            if objetivo:
                refs.append(Referencia("registro", f"{NOMBRE[colmena]}\\{ruta}\\{progid}", "",
                                       objetivo, progid, "Tipo de archivo que abre (Abrir con)"))
    return refs


def _firewall() -> list[Referencia]:
    refs = []
    for id_regla, dato in _valores(HKLM, REGLAS_FIREWALL):
        if not isinstance(dato, str):
            continue
        campos = dict(p.split("=", 1) for p in dato.split("|") if "=" in p)
        app = campos.get("App", "")
        if not app:
            continue
        nombre = campos.get("Name", id_regla)
        if nombre.startswith("@"):
            nombre = Path(app).stem
        refs.append(Referencia("firewall", id_regla, nombre, ruta_de_comando(app), nombre,
                               f"Permiso de red «{nombre}»"))
    return refs


def indice() -> list[Referencia]:
    refs: list[Referencia] = []
    for fuente in (_servicios, _tareas, _inicio, _app_paths, _clases, _firewall):
        try:
            refs.extend(fuente())
        except Exception:     # noqa: BLE001 - una fuente rota no tumba las demas
            continue
    return refs


# ---------------------------------------------------------------- consultas
def dentro_de(objetivo: str, carpetas: list[str]) -> bool:
    return bool(objetivo) and any(objetivo.startswith(c.lower().rstrip("\\") + "\\") for c in carpetas)


def unidad_presente(ruta: str) -> bool:
    return len(ruta) >= 3 and os.path.exists(ruta[:3])


def apunta_a_nada(r: Referencia) -> bool:
    """La referencia apunta a un archivo que ya no existe (en un disco que si esta conectado)."""
    if not r.objetivo or not unidad_presente(r.objetivo):
        return False
    if r.objetivo.startswith(WINDIR.lower() + "\\"):
        return False          # cosas de Windows: no se juzgan
    return not os.path.exists(r.objetivo)
