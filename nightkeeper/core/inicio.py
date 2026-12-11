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
from functools import lru_cache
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
    subclave: str            # «Run», «Run32», «StartupFolder», «Retrasado» o «Tarea»
    ruta_archivo: str = ""   # para los accesos de la carpeta Inicio
    retraso: int = 0         # segundos, solo los de «Retrasado»
    tarea: str = ""          # ruta completa de la tarea («\Carpeta\Nombre»), solo las «Tarea»
    disparo: str = ""        # «sesion» o «arranque», solo las «Tarea»
    editor: str = ""         # quien firma el programa (o el autor de la tarea), solo las «Tarea»
    # los llena completar(): nombre para el usuario, por que conviene dejarlo y su peso tipico
    amigable: str = ""       # «Seguridad de Windows» en lugar de «SecurityHealth»
    dejar: str = ""          # motivo para no deshabilitarlo («Protege la PC»); vacio si da igual
    tipico: str = ""         # «alto», «medio» o «bajo» segun el tipo de programa; vacio si no se sabe

    @property
    def visible(self) -> str:
        """Nombre para mostrar: el amigable si se conoce, si no el de Windows."""
        return self.amigable or self.nombre

    @property
    def es_tarea(self) -> bool:
        """Tarea programada de otro programa (no las de inicio retrasado de NightkeeperPC)."""
        return self.subclave == "Tarea"

    @property
    def fuente_icono(self) -> str:
        """De donde sacar su icono (ver gui/iconos_app.py): el programa que arranca, o el acceso
        directo de la carpeta Inicio (Windows ya le pone el icono de su destino)."""
        return self.ejecutable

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


def listar(tareas: bool = True, editores: bool = False) -> list[Elemento]:
    """Todo lo que arranca solo. `tareas`: incluye las tareas programadas de otros programas que
    corren al iniciar sesion o al arrancar. `editores`: verifica la firma de esas tareas para
    decir quien las publica (lee los archivos: solo para la pagina, no para el Panel)."""
    elementos = []
    for colmena, ruta, sub, origen in ((HKCU, RUN, "Run", "Registro (tu usuario)"),
                                       (HKLM, RUN, "Run", "Registro (todos los usuarios)"),
                                       (HKLM, RUN32, "Run32", "Registro (todos los usuarios, 32 bits)")):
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
    if tareas:
        try:
            elementos += tareas_al_iniciar(editores)
        except Exception:     # noqa: BLE001 - si no se pueden leer, el resto de la lista sirve igual
            pass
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
    if e.es_tarea:
        cambiar_tarea(e, activar)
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
        salida.append(Elemento(d["N"], comando, f"NightkeeperPC, {texto_retraso(segundos)} después",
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
    if e.es_tarea:
        raise ValueError(f"«{e.nombre}» es una tarea programada: no se puede retrasar, solo "
                         "habilitar o deshabilitar.")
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
    if e.subclave != "Retrasado":
        raise ValueError(f"«{e.nombre}» no tiene inicio retrasado.")   # nunca borrar tareas ajenas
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


# ---------------------------------------------------------------- tareas de otros programas
# Muchos actualizadores (Google, Brave, Edge, Adobe) y launchers no usan «Run»: se instalan como
# tareas programadas que corren al iniciar sesion o al arrancar Windows. Se muestran en la misma
# lista y se desactivan con Disable-ScheduledTask, que es reversible y no borra nada.
DISPAROS = {"LogonTrigger": "sesion", "BootTrigger": "arranque"}
TEXTO_DISPARO = {"sesion": "al iniciar sesión", "arranque": "al encender la PC"}
# las de Windows y las propias (inicio retrasado, limpieza programada) no se muestran aqui
EXCLUIDAS = ("\\microsoft\\", "\\nightkeeperpc\\", "\\cleanpc\\")
SISTEMA = ("s-1-5-18", "system", "nt authority\\system")
_GUID = re.compile(r"[_ ]?\{?[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
                   r"[0-9A-Fa-f]{12}\}?")
_SID = re.compile(r"[-_ ]?S-1-5-21(?:-\d+)+", re.I)
_HEX = re.compile(r" [0-9A-F]{16}$")


def excluida(ruta_tarea: str) -> bool:
    """True para las tareas de Windows (\\Microsoft\\…) y las de NightkeeperPC."""
    r = ruta_tarea.lower()
    if not r.startswith("\\"):
        r = "\\" + r
    return r.startswith(EXCLUIDAS)


def nombre_visible(ruta_tarea: str) -> str:
    """«\\Google\\GoogleUpdaterTaskSystem{GUID}» -> «GoogleUpdaterTaskSystem». Quita GUID, SID y
    sufijos hexadecimales, que solo sirven para que el nombre no se repita."""
    hoja = ruta_tarea.rstrip("\\").rsplit("\\", 1)[-1]
    limpio = _HEX.sub("", _SID.sub("", _GUID.sub("", hoja))).strip(" -_")
    if limpio and " " not in limpio:          # «BraveSoftwareUpdate» -> «Brave Software Update»
        limpio = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[a-z])(?=\d)", " ", limpio)
    return limpio or hoja


def partir_ruta(ruta_tarea: str) -> tuple[str, str]:
    """«\\A\\B\\Nombre» -> («\\A\\B\\», «Nombre»), como lo piden -TaskPath y -TaskName."""
    r = ruta_tarea if ruta_tarea.startswith("\\") else "\\" + ruta_tarea
    carpeta, _, nombre = r.rpartition("\\")
    return carpeta + "\\", nombre


def _fin(nodo) -> str:
    return nodo.tag.rsplit("}", 1)[-1]


def _hijo(nodo, nombre: str):
    if nodo is None:
        return None
    return next((h for h in nodo if _fin(h) == nombre), None)


def _texto(nodo, nombre: str) -> str:
    h = _hijo(nodo, nombre)
    return (h.text or "").strip() if h is not None else ""


def leer_tarea_xml(texto: str) -> dict | None:
    """Lee el XML de una tarea. None si no corre al iniciar sesion ni al arrancar (o con ese
    disparador apagado), o si no corre un programa (las tareas COM no tienen ejecutable).
    Devuelve {disparo, activa, comando, argumentos, autor, descripcion, sistema}."""
    import xml.etree.ElementTree as ET
    try:
        raiz = ET.fromstring(texto.lstrip("\ufeff"))
    except ET.ParseError:
        return None
    disparadores = _hijo(raiz, "Triggers")
    disparos = [DISPAROS[_fin(t)] for t in (disparadores if disparadores is not None else [])
                if _fin(t) in DISPAROS and _texto(t, "Enabled").lower() != "false"]
    if not disparos:
        return None
    acciones = _hijo(raiz, "Actions")
    exe = next((a for a in (acciones if acciones is not None else []) if _fin(a) == "Exec"), None)
    comando = _texto(exe, "Command").strip('"')
    if not comando:
        return None
    principales = _hijo(raiz, "Principals")
    principal = principales[0] if principales is not None and len(principales) else None
    info = _hijo(raiz, "RegistrationInfo")
    return {"disparo": "arranque" if "arranque" in disparos else "sesion",
            "activa": _texto(_hijo(raiz, "Settings"), "Enabled").lower() != "false",
            "comando": comando, "argumentos": _texto(exe, "Arguments"),
            "autor": _texto(info, "Author"), "descripcion": _texto(info, "Description"),
            "sistema": _texto(principal, "UserId").lower() in SISTEMA}


def _decodificar(datos: bytes) -> str:
    if datos[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return datos.decode("utf-16")
    return datos.decode("utf-8", errors="replace")


def _carpeta_tareas() -> Path:
    return Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "Tasks"


def _tareas_xml() -> list[tuple[str, dict]]:
    """(ruta, datos) de las tareas de otros programas leyendo System32\\Tasks: rapido, pero pide
    administrador (asi corre la app). PermissionError si no se puede leer la carpeta."""
    raiz = _carpeta_tareas()
    os.listdir(raiz)                     # sin permiso: lanza y lo intenta PowerShell
    salida = []
    for actual, carpetas, archivos in os.walk(raiz):
        base = Path(actual)
        rel = "" if base == raiz else "\\" + str(base.relative_to(raiz))
        carpetas[:] = [c for c in carpetas if not excluida(f"{rel}\\{c}\\")]
        for a in archivos:
            ruta = f"{rel}\\{a}"
            if excluida(ruta):
                continue
            try:
                d = leer_tarea_xml(_decodificar((base / a).read_bytes()))
            except (OSError, UnicodeDecodeError):
                continue
            if d:
                salida.append((ruta, d))
    return salida


def _tareas_ps() -> list[tuple[str, dict]]:
    """Lo mismo con Get-ScheduledTask, por si no se puede leer la carpeta (sin administrador)."""
    from . import sistema
    datos = sistema.powershell_json(
        "Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskPath -notlike "
        "'\\Microsoft\\*' } | ForEach-Object { $t = $_; "
        "$d = @($t.Triggers | Where-Object { $_ -and $_.Enabled -ne $false } | ForEach-Object "
        "{ $_.CimClass.CimClassName }); $x = @($t.Actions | Where-Object { $_.Execute })[0]; "
        "if ($x -and ($d -match 'Logon|Boot')) { [pscustomobject]@{R=$t.TaskPath + $t.TaskName; "
        "B=[bool]($d -match 'Boot'); E=$x.Execute; A=$x.Arguments; On=($t.State -ne 'Disabled'); "
        "Au=$t.Author; De=$t.Description; U=[string]$t.Principal.UserId} } } | ConvertTo-Json -Compress",
        tiempo=90)
    salida = []
    for d in datos:
        ruta = d.get("R") or ""
        if not ruta or excluida(ruta) or not d.get("E"):
            continue
        salida.append((ruta, {"disparo": "arranque" if d.get("B") else "sesion",
                              "activa": bool(d.get("On")), "comando": d["E"].strip('"'),
                              "argumentos": d.get("A") or "", "autor": d.get("Au") or "",
                              "descripcion": d.get("De") or "",
                              "sistema": (d.get("U") or "").lower() in SISTEMA}))
    return salida


def _editor(exe: str, autor: str) -> str:
    """Quien firma el programa; si no tiene firma valida, lo que dice la tarea de su autor."""
    try:
        from . import firmas
        f = firmas.firma(exe)
    except Exception:     # noqa: BLE001
        return autor
    if f.estado == "valida" and f.firmante:
        return f.firmante
    if f.estado == "no existe":
        return "el programa ya no existe"
    if f.estado == "sin firma":
        return "sin firma" + (f" · {autor}" if autor else "")
    return autor


def elemento_tarea(ruta: str, d: dict, editor: str = "") -> Elemento:
    exe = os.path.expandvars(d["comando"])
    args = d.get("argumentos") or ""
    comando = (f'"{exe}" {args}' if " " in exe else f"{exe} {args}").strip()
    quien = editor or d.get("autor") or ""
    origen = f"Tarea {TEXTO_DISPARO[d['disparo']]}" + (f" · {quien}" if quien else "")
    return Elemento(nombre_visible(ruta), comando, origen, bool(d["activa"]), HKLM, "Tarea",
                    tarea=ruta, disparo=d["disparo"], editor=quien)


def tareas_al_iniciar(editores: bool = False) -> list[Elemento]:
    """Tareas de otros programas que corren al iniciar sesion o al arrancar Windows.
    `editores`: verifica la firma de cada programa para decir quien lo publica."""
    try:
        crudas = _tareas_xml()
    except OSError:
        crudas = _tareas_ps()
    quienes: dict[str, str] = {}
    if editores and crudas:
        from concurrent.futures import ThreadPoolExecutor
        autor = {os.path.expandvars(d["comando"]): d.get("autor", "") for _, d in crudas}
        with ThreadPoolExecutor(min(8, len(autor))) as ex:
            quienes = dict(zip(autor, ex.map(lambda x: _editor(x, autor[x]), autor)))
    return [elemento_tarea(r, d, quienes.get(os.path.expandvars(d["comando"]), ""))
            for r, d in crudas]


def cambiar_tarea(e: Elemento, activar: bool) -> None:
    """Activa o desactiva una tarea de otro programa. No la borra: se puede volver a activar."""
    carpeta, nombre = partir_ruta(e.tarea)
    accion = "Enable" if activar else "Disable"
    try:
        _ps(f"{accion}-ScheduledTask -TaskPath {_q(carpeta)} -TaskName {_q(nombre)} | Out-Null")
    except Exception as err:     # noqa: BLE001 - el texto de PowerShell es largo y en ingles
        primera = next((ln.strip() for ln in str(err).splitlines() if ln.strip()), "")
        raise OSError(f"Windows no dejó {'habilitar' if activar else 'deshabilitar'} la tarea."
                      + (f" ({primera[:160]})" if primera else "")) from err
    e.activo = activar


# ---------------------------------------------------------------- nombre amigable e impacto
# Programas conocidos: (patron, nombre amigable, motivo para dejarlo, impacto tipico). El patron se
# busca en el nombre y en el ejecutable sin espacios ni signos. Los mas especificos van primero.
# Con «=» delante, el nombre o el ejecutable deben ser exactamente eso (patrones cortos).
SEGURIDAD = "Protege la PC. Si lo deshabilitas, puedes quedar sin avisos de virus."
AUDIO = "Controla el sonido. Sin él pueden fallar las bocinas o el micrófono."
TOUCHPAD = "Controla el touchpad. Sin él pueden dejar de servir los gestos."
GRAFICOS = "Es parte del driver de video. Sin él pueden fallar las pantallas o el brillo."
CONOCIDOS: list[tuple[str, str, str, str]] = [
    ("securityhealth", "Seguridad de Windows", SEGURIDAD, "bajo"),
    ("msascui", "Seguridad de Windows", SEGURIDAD, "bajo"),
    ("windowsdefender", "Seguridad de Windows", SEGURIDAD, "bajo"),
    ("avastui", "Antivirus Avast", SEGURIDAD, "medio"),
    ("avgui", "Antivirus AVG", SEGURIDAD, "medio"),
    ("bdagent", "Antivirus Bitdefender", SEGURIDAD, "medio"),
    ("=egui", "Antivirus ESET", SEGURIDAD, "medio"),
    ("avpui", "Antivirus Kaspersky", SEGURIDAD, "medio"),
    ("mcuicnt", "Antivirus McAfee", SEGURIDAD, "medio"),
    ("nortonui", "Antivirus Norton", SEGURIDAD, "medio"),
    ("mbamtray", "Malwarebytes", SEGURIDAD, "medio"),
    ("rtkaudu", "Audio Realtek", AUDIO, "bajo"),
    ("rtkngui", "Audio Realtek", AUDIO, "bajo"),
    ("rthdvcpl", "Audio Realtek", AUDIO, "bajo"),
    ("realtekaudio", "Audio Realtek", AUDIO, "bajo"),
    ("waveslivesvc", "Audio Waves MaxxAudio", AUDIO, "bajo"),
    ("maxxaudio", "Audio Waves MaxxAudio", AUDIO, "bajo"),
    ("nahimic", "Audio Nahimic", AUDIO, "bajo"),
    ("dolby", "Audio Dolby", AUDIO, "bajo"),
    ("syntp", "Touchpad Synaptics", TOUCHPAD, "bajo"),
    ("synaptics", "Touchpad Synaptics", TOUCHPAD, "bajo"),
    ("etdctrl", "Touchpad ELAN", TOUCHPAD, "bajo"),
    ("elantech", "Touchpad ELAN", TOUCHPAD, "bajo"),
    ("igfx", "Gráficos Intel", GRAFICOS, "bajo"),
    ("igcc", "Gráficos Intel", GRAFICOS, "bajo"),
    ("nvdisplaycontainer", "Gráficos NVIDIA", GRAFICOS, "bajo"),
    ("nvcontainer", "Gráficos NVIDIA", GRAFICOS, "bajo"),
    ("amdrsserv", "Gráficos AMD", GRAFICOS, "bajo"),
    ("radeonsoftware", "Gráficos AMD", GRAFICOS, "medio"),
    ("microsoftedgeupdate", "Actualizador de Microsoft Edge", "", "bajo"),
    ("edgeupdate", "Actualizador de Microsoft Edge", "", "bajo"),
    ("googleupdate", "Actualizador de Google", "", "bajo"),
    ("braveupdate", "Actualizador de Brave", "", "bajo"),
    ("bravesoftwareupdate", "Actualizador de Brave", "", "bajo"),
    ("adobearm", "Actualizador de Adobe", "", "bajo"),
    ("ccxprocess", "Adobe Creative Cloud", "", "alto"),
    ("creativecloud", "Adobe Creative Cloud", "", "alto"),
    ("bitwarden", "Bitwarden", "", "medio"),
    ("onedrive", "OneDrive", "", "medio"),
    ("steam", "Steam", "", "alto"),          # antes que «teams»: «SteamService» lo contiene
    ("msteams", "Microsoft Teams", "", "alto"),
    ("teams", "Microsoft Teams", "", "alto"),
    ("msedge", "Microsoft Edge", "", "medio"),
    ("discord", "Discord", "", "alto"),
    ("epicgameslauncher", "Epic Games", "", "alto"),
    ("spotify", "Spotify", "", "medio"),
    ("dropbox", "Dropbox", "", "alto"),
    ("googledrivefs", "Google Drive", "", "alto"),
    ("whatsapp", "WhatsApp", "", "medio"),
    ("=zoom", "Zoom", "", "medio"),
    ("lightshot", "Lightshot", "", "bajo"),
    ("ctfmon", "Teclado de Windows", "Hace funcionar el teclado en pantalla y el cambio de idioma.",
     "bajo"),
]
DRIVER = "Viene con un driver. Sin él puede fallar el dispositivo."
WINDOWS = "Es parte de Windows."

# impacto medido por «Calcular turnos» (escalonado): segundos de procesador y MB de disco en los
# primeros 20 s. A partir de aqui es «alto» o «medio».
IMPACTO_ALTO = (4.0, 60.0)
IMPACTO_MEDIO = (1.0, 15.0)


def _plano(texto: str) -> str:
    return re.sub(r"[^a-z0-9]", "", texto.lower())


def conocido(nombre: str, exe: str = "") -> tuple[str, str, str] | None:
    """(nombre amigable, motivo para dejarlo, impacto tipico) si es un programa conocido."""
    partes = (_plano(nombre), _plano(Path(exe).stem if exe else ""))
    for patron, amigable, dejar, tipico in CONOCIDOS:
        if patron.startswith("="):
            if patron[1:] in partes:
                return amigable, dejar, tipico
        elif any(patron in p for p in partes):
            return amigable, dejar, tipico
    return None


_GENERICAS = {"", "electron", "launcher", "update", "updater", "setup", "application", "app",
              "host", "service", "tray", "helper"}


def _descripcion_util(texto: str, exe: str) -> str:
    """La descripcion del archivo solo sirve si dice algo mas que el nombre del archivo."""
    t = " ".join((texto or "").split())
    if t.lower() in _GENERICAS or t.lower().endswith((".exe", ".dll")) or len(t) > 60:
        return ""
    if _plano(t) == _plano(Path(exe).stem) or tecnico(t):     # «LMMStartUpApp» no aclara nada
        return ""
    return t


def tecnico(nombre: str) -> bool:
    """«SecurityHealth», «electron.app.Bitwarden» o «RtkAudUService»: un nombre pensado para
    Windows, no para la gente. «Discord» o «OnScreen Control» ya se entienden."""
    n = nombre.strip()
    if not n or " " in n:
        return False
    return bool(re.search(r"[._]", n) or re.search(r"[a-z][A-Z]", n))


@lru_cache(maxsize=512)
def descripcion_archivo(ruta: str) -> str:
    """«Descripción del archivo» (o «Nombre del producto») de un .exe, como la muestra el
    Explorador en Propiedades > Detalles. Vacio si no tiene o no se puede leer."""
    if not ruta or not os.path.isfile(ruta):
        return ""
    try:
        import ctypes
        from ctypes import wintypes
        ver = ctypes.WinDLL("version")
        ver.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
        ver.GetFileVersionInfoSizeW.restype = wintypes.DWORD
        ver.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                            ctypes.c_void_p]
        ver.GetFileVersionInfoW.restype = wintypes.BOOL
        ver.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                       ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
        ver.VerQueryValueW.restype = wintypes.BOOL
        tam = ver.GetFileVersionInfoSizeW(ruta, None)
        if not tam:
            return ""
        buf = ctypes.create_string_buffer(tam)
        if not ver.GetFileVersionInfoW(ruta, 0, tam, buf):
            return ""
        ptr, largo = ctypes.c_void_p(), wintypes.UINT()
        idiomas = []
        if ver.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr),
                              ctypes.byref(largo)) and ptr.value:
            pares = (ctypes.c_uint16 * (largo.value // 2)).from_address(ptr.value)
            idiomas = [f"{pares[i]:04x}{pares[i + 1]:04x}" for i in range(0, len(pares) - 1, 2)]
        for idioma in idiomas + ["040904b0", "040904e4", "080a04b0"]:
            for campo in ("FileDescription", "ProductName"):
                if ver.VerQueryValueW(buf, f"\\StringFileInfo\\{idioma}\\{campo}", ctypes.byref(ptr),
                                      ctypes.byref(largo)) and ptr.value and largo.value:
                    texto = ctypes.wstring_at(ptr.value, largo.value).rstrip("\x00").strip()
                    if texto:
                        return texto
    except (OSError, AttributeError, ValueError):
        return ""
    return ""


def completar(elementos: list[Elemento], leer_archivos: bool = True) -> list[Elemento]:
    """Llena amigable, dejar y tipico. Primero la tabla de conocidos (en español); si no esta, la
    descripcion del ejecutable. `leer_archivos`: False para no abrir los .exe (pruebas)."""
    windir = os.path.normcase(os.environ.get("WINDIR", r"C:\Windows"))
    for e in elementos:
        exe = e.ejecutable
        c = conocido(e.nombre, exe)
        if c:
            e.amigable, e.dejar, e.tipico = c
        elif leer_archivos and tecnico(e.nombre):
            e.amigable = _descripcion_util(descripcion_archivo(exe), exe)
        else:
            e.amigable = ""
        if not e.dejar:
            ruta = os.path.normcase(exe)
            if ruta.startswith(os.path.join(windir, "system32", "driverstore")):
                e.dejar = DRIVER
            elif ruta.startswith(windir + os.sep) and not e.es_tarea:
                e.dejar = WINDOWS
        if e.amigable.lower() == e.nombre.lower():
            e.amigable = ""
    return elementos


def impacto(e: Elemento, perfil: dict | None = None) -> tuple[str, str]:
    """(nivel, fuente). nivel: «alto», «medio», «bajo», «ninguno» (no arranca) o «» (no se sabe).
    fuente: «medido» (con el perfil de «Calcular turnos»), «aprox» (por el tipo de programa) o «»."""
    if not e.activo:
        return "ninguno", ""
    if perfil and perfil.get("cpu") is not None:
        cpu, disco = sum(perfil.get("cpu") or []), sum(perfil.get("disco") or [])
        if cpu >= IMPACTO_ALTO[0] or disco >= IMPACTO_ALTO[1]:
            return "alto", "medido"
        if cpu >= IMPACTO_MEDIO[0] or disco >= IMPACTO_MEDIO[1]:
            return "medio", "medido"
        return "bajo", "medido"
    if e.tipico:
        return e.tipico, "aprox"
    return "", ""
