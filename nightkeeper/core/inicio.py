"""Programas de inicio: los que arrancan con Windows. Se activan o desactivan igual que lo hace
el Administrador de tareas (claves «StartupApproved»), asi que nada se borra y todo se revierte.

Inicio retrasado: el programa sale del inicio normal y lo abre una tarea de Windows unos segundos
despues de entrar a la sesion, para que el escritorio responda antes. Lo que habia antes se guarda
en «inicio_retrasado.json» para devolverlo tal cual."""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

HKCU, HKLM = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
RUN = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APROBADO = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
VISTA64 = winreg.KEY_WOW64_64KEY


@dataclass
class Elemento:
    nombre: str
    comando: str
    origen: str              # texto para el usuario
    activo: bool
    colmena: int             # donde vive su aprobacion
    subclave: str            # «Run», «Run32» o «StartupFolder»
    ruta_archivo: str = ""   # para los accesos de la carpeta Inicio
    retraso: int = 0         # segundos, solo los de «Retrasado»

    @property
    def ejecutable(self) -> str:
        """Ruta del programa que se ejecuta (para abrir su ubicacion)."""
        if self.ruta_archivo:
            return self.ruta_archivo
        c = os.path.expandvars(self.comando.strip())
        if c.startswith('"'):
            return c[1:].split('"', 1)[0]
        partes = c.split(" ")
        for i in range(len(partes), 0, -1):
            candidato = " ".join(partes[:i])
            if os.path.exists(candidato):
                return candidato
        return partes[0]


def _valores(colmena, ruta) -> list[tuple[str, object]]:
    try:
        with winreg.OpenKey(colmena, ruta, 0, winreg.KEY_READ | VISTA64) as k:
            salida, i = [], 0
            while True:
                try:
                    nombre, dato, _ = winreg.EnumValue(k, i)
                except OSError:
                    return salida
                salida.append((nombre, dato))
                i += 1
    except OSError:
        return []


def _aprobaciones(colmena, subclave) -> dict[str, bool]:
    """nombre -> activo. Byte 0 par = activo (02/06), impar = desactivado (03/07)."""
    return {n.lower(): not (bytes(d)[0] & 1)
            for n, d in _valores(colmena, f"{APROBADO}\\{subclave}")
            if isinstance(d, (bytes, bytearray)) and len(d) >= 1}


def _carpetas_inicio() -> list[tuple[Path, int, str]]:
    env = os.environ
    return [(Path(env.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup", HKCU,
             "Carpeta Inicio (tu usuario)"),
            (Path(env.get("ProgramData", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup", HKLM,
             "Carpeta Inicio (todos los usuarios)")]


def listar() -> list[Elemento]:
    elementos = []
    for colmena, ruta, sub, origen in ((HKCU, RUN, "Run", "Registro (tu usuario)"),
                                       (HKLM, RUN, "Run", "Registro (todos los usuarios)"),
                                       (HKLM, RUN32, "Run32", "Registro (todos, 32 bits)")):
        aprob = _aprobaciones(colmena, sub)
        for nombre, dato in _valores(colmena, ruta):
            if not nombre or not isinstance(dato, str):
                continue
            elementos.append(Elemento(nombre, dato, origen, aprob.get(nombre.lower(), True),
                                      colmena, sub))
    for carpeta, colmena, origen in _carpetas_inicio():
        if not carpeta.is_dir():
            continue
        aprob = _aprobaciones(colmena, "StartupFolder")
        for f in carpeta.iterdir():
            if f.is_file() and f.name.lower() != "desktop.ini":
                elementos.append(Elemento(f.stem, str(f), origen, aprob.get(f.name.lower(), True),
                                          colmena, "StartupFolder", str(f)))
    elementos += _retrasados()
    return sorted(elementos, key=lambda e: e.nombre.lower())


def _filetime_ahora() -> int:
    return int(time.time() * 10_000_000) + 116444736000000000


def cambiar(e: Elemento, activar: bool) -> None:
    """Activa o desactiva un programa de inicio (como el Administrador de tareas)."""
    if e.subclave == "Retrasado":
        accion = "Enable" if activar else "Disable"
        _ps(f"{accion}-ScheduledTask -TaskPath {_q(TAREAS)} -TaskName {_q(e.nombre)} | Out-Null")
        e.activo = activar
        return
    nombre_valor = Path(e.ruta_archivo).name if e.ruta_archivo else e.nombre
    dato = (b"\x02" + b"\x00" * 11) if activar else (b"\x03" + b"\x00" * 3
                                                     + struct.pack("<Q", _filetime_ahora()))
    with winreg.CreateKeyEx(e.colmena, f"{APROBADO}\\{e.subclave}", 0,
                            winreg.KEY_SET_VALUE | VISTA64) as k:
        winreg.SetValueEx(k, nombre_valor, 0, winreg.REG_BINARY, dato)
    e.activo = activar


# ---------------------------------------------------------------- inicio retrasado
TAREAS = "\\NightkeeperPC\\Inicio retrasado\\"
RETRASOS = [(30, "30 segundos"), (60, "1 minuto"), (120, "2 minutos"), (300, "5 minutos")]


def _q(s: str) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def _ps(script: str) -> str:
    from . import sistema
    return sistema.powershell(script, tiempo=90)


def _guardado_ruta() -> Path:
    from . import sistema
    return sistema.carpeta_datos() / "inicio_retrasado.json"


def _guardados() -> dict:
    try:
        with open(_guardado_ruta(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _guardar(d: dict) -> None:
    with open(_guardado_ruta(), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)


def texto_retraso(segundos: int) -> str:
    return next((t for s, t in RETRASOS if s == segundos), f"{segundos} s")


def _retrasados(ruta: str = TAREAS) -> list[Elemento]:
    from . import sistema
    try:
        datos = sistema.powershell_json(
            f"Get-ScheduledTask -TaskPath {_q(ruta)} -ErrorAction SilentlyContinue | ForEach-Object {{ "
            "[pscustomobject]@{N=$_.TaskName; E=$_.Actions[0].Execute; A=$_.Actions[0].Arguments; "
            "D=[string]$_.Triggers[0].Delay; On=($_.State -ne 'Disabled')} } | ConvertTo-Json -Compress",
            tiempo=60)
    except Exception:     # noqa: BLE001
        return []
    salida = []
    for d in datos:
        exe, args = d.get("E") or "", d.get("A") or ""
        comando = (f'"{exe}" {args}' if " " in exe else f"{exe} {args}").strip()
        segundos = segundos_iso(d.get("D") or "")
        salida.append(Elemento(d["N"], comando, f"Retrasado {texto_retraso(segundos)} (NightkeeperPC)",
                               bool(d.get("On")), HKCU, "Retrasado", retraso=segundos))
    return salida


TAREAS_VIEJAS = "\\CleanPC\\Inicio retrasado\\"     # cuando la app se llamaba CleanPC


def migrar_de_cleanpc() -> int:
    """Pasa las tareas de inicio retrasado de la carpeta vieja (\\CleanPC\\) a la nueva. Las rutas
    dentro de Documentos\\CleanPC (accesos guardados) apuntan ahora a Documentos\\NightkeeperPC."""
    from . import sistema
    viejos = _retrasados(TAREAS_VIEJAS)
    if not viejos:
        return 0
    from .perfil import carpeta
    datos = str(sistema.carpeta_datos())          # ya movio la carpeta de datos
    antes = [str(carpeta("Documents") / "CleanPC"),
             str(Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "CleanPC")]

    def nueva(ruta: str) -> str:
        for a in antes:
            ruta = re.sub(re.escape(a), lambda _: datos, ruta, flags=re.I)
        return ruta

    g = _guardados()
    for o in g.values():
        if o.get("guardado"):
            o["guardado"] = nueva(o["guardado"])
    _guardar(g)
    n = 0
    for e in viejos:
        try:
            crear_retrasado(e.nombre, nueva(e.comando), e.retraso)
            if not e.activo:
                _ps(f"Disable-ScheduledTask -TaskPath {_q(TAREAS)} -TaskName {_q(e.nombre)} | Out-Null")
            _ps(f"Unregister-ScheduledTask -TaskPath {_q(TAREAS_VIEJAS)} -TaskName {_q(e.nombre)} "
                "-Confirm:$false")
            n += 1
        except Exception:     # noqa: BLE001 - la que falle se queda donde estaba y sigue sirviendo
            continue
    return n


def segundos_iso(iso: str) -> int:
    """PT1M30S -> 90."""
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso.strip())
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def partir(comando: str) -> tuple[str, str]:
    """Comando -> (programa, argumentos)."""
    c = os.path.expandvars(comando.strip())
    if c.startswith('"'):
        exe, _, resto = c[1:].partition('"')
        return exe, resto.strip()
    partes = c.split(" ")
    for i in range(len(partes), 0, -1):
        candidato = " ".join(partes[:i])
        if os.path.exists(candidato):
            return candidato, " ".join(partes[i:]).strip()
    return partes[0], " ".join(partes[1:]).strip()


def _nombre_tarea(nombre: str) -> str:
    limpio = "".join("_" if ch in '\\/:*?"<>|' else ch for ch in nombre).strip() or "Programa"
    return limpio[:100]


def crear_retrasado(nombre: str, comando: str, segundos: int, original: dict | None = None) -> str:
    """Crea (o reemplaza) la tarea que abre `comando` `segundos` despues de entrar a la sesion."""
    from .programada import _cuenta
    exe, args = partir(comando)
    if exe.lower().endswith(".lnk"):          # accesos de la carpeta Inicio
        exe, args = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "explorer.exe"), f'"{exe}"'
    tarea = _nombre_tarea(nombre)
    usuario = _cuenta()
    accion = f"New-ScheduledTaskAction -Execute {_q(exe)}" + (f" -Argument {_q(args)}" if args else "")
    _ps(f"$a = {accion}; "
        f"$t = New-ScheduledTaskTrigger -AtLogOn -User {_q(usuario)}; $t.Delay = 'PT{int(segundos)}S'; "
        f"$p = New-ScheduledTaskPrincipal -UserId {_q(usuario)} -LogonType Interactive -RunLevel Limited; "
        "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew; "
        f"Register-ScheduledTask -TaskPath {_q(TAREAS)} -TaskName {_q(tarea)} -Action $a -Trigger $t "
        "-Principal $p -Settings $s -Description 'Inicio retrasado de NightkeeperPC' -Force | Out-Null")
    if not any(e.nombre == tarea for e in _retrasados()):
        raise OSError(f"Windows no dejó crear la tarea de «{nombre}».")
    if original is not None:
        g = _guardados()
        g[tarea] = original
        _guardar(g)
    return tarea


def _ruta_run(e: Elemento) -> str:
    return RUN32 if e.subclave == "Run32" else RUN


def retrasar(e: Elemento, segundos: int) -> None:
    """Saca `e` del inicio normal y lo abre una tarea `segundos` despues de entrar."""
    from . import sistema
    if e.subclave == "Retrasado":
        crear_retrasado(e.nombre, e.comando, segundos)            # solo cambia el tiempo
        return
    if e.ruta_archivo:
        guardado = sistema.carpeta_datos() / "Inicio retrasado"
        guardado.mkdir(exist_ok=True)
        destino = guardado / Path(e.ruta_archivo).name
        original = {"tipo": "archivo", "ruta": e.ruta_archivo, "guardado": str(destino)}
        tarea = crear_retrasado(e.nombre, str(destino), segundos, original)
        try:
            shutil.move(e.ruta_archivo, destino)
        except OSError:
            quitar_retraso(Elemento(tarea, "", "", True, HKCU, "Retrasado"))
            raise
        return
    original = {"tipo": "registro", "colmena": "HKLM" if e.colmena == HKLM else "HKCU",
                "ruta": _ruta_run(e), "nombre": e.nombre, "dato": e.comando}
    tarea = crear_retrasado(e.nombre, e.comando, segundos, original)
    try:
        with winreg.OpenKey(e.colmena, _ruta_run(e), 0, winreg.KEY_SET_VALUE | VISTA64) as k:
            winreg.DeleteValue(k, e.nombre)
    except FileNotFoundError:
        pass
    except OSError:
        quitar_retraso(Elemento(tarea, "", "", True, HKCU, "Retrasado"))
        raise


def quitar_retraso(e: Elemento) -> None:
    """Devuelve el programa al inicio normal y borra la tarea."""
    g = _guardados()
    o = g.get(e.nombre)
    if o and o.get("tipo") == "registro":
        colmena = HKLM if o["colmena"] == "HKLM" else HKCU
        with winreg.CreateKeyEx(colmena, o["ruta"], 0, winreg.KEY_SET_VALUE | VISTA64) as k:
            winreg.SetValueEx(k, o["nombre"], 0, winreg.REG_SZ, o["dato"])
    elif o and o.get("tipo") == "archivo" and os.path.exists(o["guardado"]):
        shutil.move(o["guardado"], o["ruta"])
    _ps(f"Unregister-ScheduledTask -TaskPath {_q(TAREAS)} -TaskName {_q(e.nombre)} -Confirm:$false "
        "-ErrorAction SilentlyContinue")
    g.pop(e.nombre, None)
    _guardar(g)
