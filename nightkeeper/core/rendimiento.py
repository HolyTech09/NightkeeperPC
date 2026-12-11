"""Rendimiento: liberar RAM (como RAMMap de Microsoft) y perfiles Normal / Trabajo / Gamer.

Liberar RAM vacia la memoria de trabajo de todos los procesos y la lista «en espera». Windows
vuelve a cargar lo que haga falta; sirve sobre todo cuando un programa dejo la memoria llena.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import winreg
from ctypes import wintypes
from dataclasses import asdict, dataclass, field

from . import sistema

# ---------------------------------------------------------------- memoria
class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


@dataclass
class Memoria:
    total: int
    disponible: int

    @property
    def en_uso(self) -> int:
        return self.total - self.disponible

    @property
    def porcentaje(self) -> int:
        return round(self.en_uso * 100 / self.total) if self.total else 0


def memoria() -> Memoria:
    m = _MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return Memoria(int(m.ullTotalPhys), int(m.ullAvailPhys))


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Luid", _LUID), ("Attributes", wintypes.DWORD)]


def _activar_privilegio(nombre: str) -> bool:
    return _cambiar_privilegio(nombre, True)


def _cambiar_privilegio(nombre: str, activar: bool = True) -> bool:
    """Activa o apaga un privilegio del proceso. False si la cuenta no lo tiene."""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32 = ctypes.windll.kernel32
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.c_void_p,
                                          wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    token = wintypes.HANDLE()
    TOKEN_ADJUST_PRIVILEGES, TOKEN_QUERY, SE_PRIVILEGE_ENABLED = 0x20, 0x8, 0x2
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
                                ctypes.byref(token)):
        return False
    try:
        tp = _TOKEN_PRIVILEGES()
        tp.PrivilegeCount = 1
        tp.Attributes = SE_PRIVILEGE_ENABLED if activar else 0
        if not adv.LookupPrivilegeValueW(None, nombre, ctypes.byref(tp.Luid)):
            return False
        ctypes.set_last_error(0)
        if not adv.AdjustTokenPrivileges(token, False, ctypes.byref(tp), 0, None, None):
            return False
        return ctypes.get_last_error() == 0          # 1300 = no se tiene ese privilegio
    finally:
        k32.CloseHandle(token)


def liberar_ram() -> tuple[int, str]:
    """Devuelve (bytes liberados, aviso). Necesita administrador."""
    antes = memoria().disponible
    ntdll = ctypes.windll.ntdll
    SystemMemoryListInformation = 80
    MemoryEmptyWorkingSets, MemoryPurgeLowPriorityStandbyList = 2, 5
    aviso = ""
    if not _activar_privilegio("SeProfileSingleProcessPrivilege"):
        aviso = "Sin permisos de administrador solo se liberó una parte."
    for orden in (MemoryEmptyWorkingSets, MemoryPurgeLowPriorityStandbyList):
        valor = ctypes.c_int(orden)
        estado = ntdll.NtSetSystemInformation(SystemMemoryListInformation, ctypes.byref(valor),
                                              ctypes.sizeof(valor))
        if estado != 0 and orden == MemoryEmptyWorkingSets:
            _vaciar_proceso_por_proceso()
    despues = memoria().disponible
    return max(0, despues - antes), aviso


def _vaciar_proceso_por_proceso() -> None:
    """Plan B sin privilegio: vaciar la memoria de los procesos que se dejen abrir."""
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    pids = (wintypes.DWORD * 4096)()
    usados = wintypes.DWORD()
    if not psapi.EnumProcesses(ctypes.byref(pids), ctypes.sizeof(pids), ctypes.byref(usados)):
        return
    PROCESS_SET_QUOTA, PROCESS_QUERY_LIMITED_INFORMATION = 0x0100, 0x1000
    for pid in pids[: usados.value // ctypes.sizeof(wintypes.DWORD)]:
        h = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if h:
            psapi.EmptyWorkingSet(h)
            k32.CloseHandle(h)


# ---------------------------------------------------------------- planes de energia
PLAN_EQUILIBRADO = "381b4222-f694-41f0-9685-ff5bb260df2e"
PLAN_ALTO = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
PLAN_MAXIMO = "e9a42b02-d5df-448d-aa00-03f14749eb61"      # «Máximo rendimiento» (Ultimate)
PLAN_AHORRO = "a1841308-3541-4fab-bc81-f71556f20b4a"
PLANES = {"equilibrado": ("Equilibrado", PLAN_EQUILIBRADO),
          "alto": ("Alto rendimiento", PLAN_ALTO),
          "maximo": ("Máximo rendimiento", PLAN_MAXIMO),
          "ahorro": ("Ahorro de energía", PLAN_AHORRO)}


def _planes_instalados() -> dict[str, str]:
    """guid -> nombre de los planes que existen en esta PC."""
    _, salida = sistema.ejecutar(["powercfg", "/list"], 30)
    return {m.group(1).lower(): m.group(2).strip()
            for m in re.finditer(r"([0-9a-fA-F-]{36})\s+\((.*?)\)", salida)}


def plan_activo() -> str:
    _, salida = sistema.ejecutar(["powercfg", "/getactivescheme"], 30)
    m = re.search(r"([0-9a-fA-F-]{36})", salida)
    return m.group(1).lower() if m else ""


def activar_plan(clave: str) -> str:
    """Activa un plan; si Windows lo tiene escondido (pasa en laptops), crea una copia."""
    nombre, guid = PLANES[clave]
    instalados = _planes_instalados()
    if guid not in instalados:
        # ¿ya hay una copia creada antes con el mismo nombre?
        copia = next((g for g, n in instalados.items() if n.lower() == nombre.lower()), "")
        if not copia:
            _, salida = sistema.ejecutar(["powercfg", "-duplicatescheme", guid], 30)
            m = re.search(r"([0-9a-fA-F-]{36})", salida)
            copia = m.group(1).lower() if m else ""
            if copia:
                sistema.ejecutar(["powercfg", "-changename", copia, nombre], 30)
        guid = copia or guid
    codigo, salida = sistema.ejecutar(["powercfg", "/setactive", guid], 30)
    if codigo != 0:
        raise RuntimeError(f"No se pudo activar el plan «{nombre}»: {salida.strip()}")
    return guid


# ---------------------------------------------------------------- perfiles
SERVICIOS = {
    "WSearch": "Búsqueda de Windows (índice)",
    "SysMain": "Precarga de programas (SysMain)",
    "DiagTrack": "Envío de datos a Microsoft",
    "Spooler": "Impresoras (cola de impresión)",
    "wuauserv": "Windows Update",
}


@dataclass
class Perfil:
    clave: str
    nombre: str
    descripcion: str
    plan: str = "equilibrado"
    cerrar: list[str] = field(default_factory=list)      # «steam.exe», ...
    pausar_servicios: list[str] = field(default_factory=list)
    silenciar_notificaciones: bool = False
    liberar_ram: bool = False
    modo_juego: bool = False
    apagar_wsl: bool = False                              # WSL, Docker y Podman
    reabrir: bool = True                                  # al volver a Normal, abrir lo que se cerro


# Nunca se cierran aunque esten en la lista de un perfil: seguridad, agentes de TI y lo que
# usan otras apps por dentro. El usuario puede agregar mas en «nunca_cerrar».
NUNCA_CERRAR = {
    "csfalconservice.exe", "csfalconcontainer.exe",              # CrowdStrike
    "pangpa.exe", "pangps.exe",                                  # GlobalProtect
    "taniumclient.exe", "intunemanagementextension.exe",
    "microsoft.management.services.intunewindowsagent.exe", "clickshare.exe",
    "msedgewebview2.exe", "explorer.exe", "msmpeng.exe", "securityhealthsystray.exe",
    "windowsterminal.exe", "pwsh.exe", "powershell.exe", "cmd.exe", "conhost.exe",
    "nightkeeperpc.exe","python.exe", "pythonw.exe", "claude.exe",
}


def perfiles_por_defecto() -> list[Perfil]:
    return [
        Perfil("normal", "Normal", "Deshace los cambios de los otros perfiles.",
               plan="equilibrado"),
        Perfil("trabajo", "Trabajo", "Cierra los lanzadores de juegos (Steam, Epic, Battle.net, EA, "
               "GOG). Plan de energía Equilibrado.",
               plan="equilibrado",
               cerrar=["steam.exe", "EpicGamesLauncher.exe", "Battle.net.exe", "EADesktop.exe",
                       "GalaxyClient.exe"]),
        Perfil("gamer", "Gamer", "Plan de energía Alto rendimiento. Cierra Teams y OneDrive, pausa "
               "tareas de Windows en segundo plano, silencia notificaciones y libera memoria.",
               plan="alto", cerrar=["OneDrive.exe", "ms-teams.exe", "Teams.exe"],
               pausar_servicios=["WSearch", "SysMain", "DiagTrack"],
               silenciar_notificaciones=True, liberar_ram=True, modo_juego=True),
    ]


def _archivo():
    return sistema.carpeta_datos() / "perfiles.json"


def cargar_config() -> dict:
    """{'perfiles': [Perfil...], 'activo': clave, 'estado': {...}, 'auto_ram': {...}}"""
    datos = {}
    try:
        datos = json.loads(_archivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    perfiles = perfiles_por_defecto()
    guardados = {p.get("clave"): p for p in datos.get("perfiles", []) if isinstance(p, dict)}
    for p in perfiles:
        for k, v in guardados.get(p.clave, {}).items():
            if hasattr(p, k) and k not in ("clave", "nombre", "descripcion"):
                setattr(p, k, v)
    return {"perfiles": perfiles, "activo": datos.get("activo", "normal"),
            "estado": datos.get("estado", {}),
            "auto_ram": {"activo": False, "limite": 80, **datos.get("auto_ram", {})},
            "vigilar": datos.get("vigilar", True),
            "nunca_cerrar": datos.get("nunca_cerrar", [])}


def guardar_config(cfg: dict) -> None:
    datos = {**cfg, "perfiles": [asdict(p) for p in cfg["perfiles"]]}
    _archivo().write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


def _notificaciones(activar: bool) -> None:
    ruta = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ruta) as k:
        winreg.SetValueEx(k, "ToastEnabled", 0, winreg.REG_DWORD, 1 if activar else 0)


def _leer_notificaciones() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\PushNotifications") as k:
            return winreg.QueryValueEx(k, "ToastEnabled")[0] != 0
    except OSError:
        return True


def _leer_modo_juego() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as k:
            return winreg.QueryValueEx(k, "AutoGameModeEnabled")[0] != 0
    except OSError:
        return True          # sin el valor, Windows lo tiene encendido de fabrica


def _modo_juego(activar: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as k:
        winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1 if activar else 0)
        winreg.SetValueEx(k, "AllowAutoGameMode", 0, winreg.REG_DWORD, 1 if activar else 0)


def _servicio_corriendo(nombre: str) -> bool:
    _, salida = sistema.ejecutar(["sc", "query", nombre], 30)
    return "RUNNING" in salida.upper()


def _cerrar_programa(exe: str) -> bool:
    codigo, _ = sistema.ejecutar(["taskkill", "/IM", exe, "/T"], 30)    # le pide que se cierre
    if codigo != 0:
        return False
    import time
    time.sleep(1.5)
    sistema.ejecutar(["taskkill", "/IM", exe, "/T", "/F"], 30)          # si no hizo caso
    return True


def abiertos(cfg: dict, clave: str) -> list[str]:
    """Programas de la lista «cerrar» del perfil que estan abiertos ahora (sin los protegidos),
    para avisar antes de cerrarlos."""
    perfil = next(p for p in cfg["perfiles"] if p.clave == clave)
    protegidos = NUNCA_CERRAR | {x.strip().lower() for x in cfg.get("nunca_cerrar", [])}
    lista = {e.strip().lower(): e.strip() for e in perfil.cerrar
             if e.strip() and e.strip().lower() not in protegidos}
    if not lista:
        return []
    try:
        import psutil
        corriendo = {(p.info.get("name") or "").lower() for p in psutil.process_iter(["name"])}
    except Exception:     # noqa: BLE001
        return []
    return [nombre for clave_exe, nombre in lista.items() if clave_exe in corriendo]


def _rutas(exes: list[str]) -> dict[str, str]:
    """exe -> ruta completa de los que estan abiertos (para poder reabrirlos)."""
    if not exes:
        return {}
    nombres = ",".join("'" + e.lower().removesuffix(".exe").replace("'", "''") + "'" for e in exes)
    try:
        datos = sistema.powershell_json(
            f"Get-Process -Name {nombres} -ErrorAction SilentlyContinue | Where-Object Path | "
            "Group-Object Name | ForEach-Object { $_.Group[0] | Select-Object Name, Path } | "
            "ConvertTo-Json -Compress; exit 0", tiempo=60)
    except Exception:     # noqa: BLE001
        return {}
    return {d["Name"].lower() + ".exe": d["Path"] for d in datos if d.get("Path")}


def _reabrir(rutas: list[str], pasos: list[str]) -> None:
    import subprocess
    abiertos = []
    for r in rutas:
        if "\\windowsapps\\" in r.lower() or not os.path.exists(r):
            continue          # las apps de la Tienda no se dejan abrir por su ruta
        try:
            args = [r, "/background"] if os.path.basename(r).lower() == "onedrive.exe" else [r]
            subprocess.Popen(args, creationflags=0x00000008)     # DETACHED_PROCESS
            abiertos.append(os.path.basename(r))
        except OSError:
            continue
    if abiertos:
        pasos.append("Programas reabiertos: " + ", ".join(abiertos))


def apagar_wsl() -> str:
    import shutil
    if not shutil.which("wsl"):
        return ""
    podman = shutil.which("podman") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                                                    "Podman", "podman.exe")
    if os.path.exists(podman):
        sistema.ejecutar([podman, "machine", "stop"], 120)
    sistema.ejecutar(["wsl", "--shutdown"], 120)
    return "Linux para Windows (WSL), Docker y Podman apagados. Vuelven a arrancar al abrirlos"


def _restaurar(cfg: dict, pasos: list[str]) -> None:
    """Deshace lo que hizo el perfil anterior (servicios, plan, notificaciones, modo de juego,
    programas)."""
    est = cfg.get("estado", {})
    if est.get("reabrir"):
        _reabrir(est["reabrir"], pasos)
    for s in est.get("servicios_pausados", []):
        codigo, _ = sistema.ejecutar(["net", "start", s], 120)
        if codigo == 0:
            pasos.append(f"Reanudado: {SERVICIOS.get(s, s)}")
    if est.get("plan_anterior"):
        sistema.ejecutar(["powercfg", "/setactive", est["plan_anterior"]], 30)
        pasos.append("Plan de energía restaurado")
    if "notificaciones_antes" in est:
        _notificaciones(bool(est["notificaciones_antes"]))
        pasos.append("Notificaciones restauradas")
    if "modo_juego_antes" in est:
        _modo_juego(bool(est["modo_juego_antes"]))
        pasos.append("Modo de juego restaurado")
    cfg["estado"] = {}


def aplicar_perfil(cfg: dict, clave: str, avisar=lambda _: None) -> list[str]:
    """Activa un perfil. Devuelve la lista de lo que se hizo, para mostrarla."""
    pasos: list[str] = []
    perfil = next(p for p in cfg["perfiles"] if p.clave == clave)
    avisar("Restaurando el perfil anterior…")
    estado_previo = dict(cfg.get("estado", {}))
    _restaurar(cfg, pasos)
    if clave == "normal":
        cfg["activo"] = "normal"
        guardar_config(cfg)
        return pasos or ["No había cambios que deshacer."]

    est = {"plan_anterior": estado_previo.get("plan_anterior") or plan_activo()}
    avisar("Cambiando el plan de energía…")
    try:
        activar_plan(perfil.plan)
        pasos.append(f"Plan de energía: {PLANES[perfil.plan][0]}")
    except Exception as e:     # noqa: BLE001
        pasos.append(str(e))
    if perfil.cerrar:
        avisar("Cerrando programas…")
        protegidos = NUNCA_CERRAR | {x.strip().lower() for x in cfg.get("nunca_cerrar", [])}
        lista = [e.strip() for e in perfil.cerrar if e.strip()]
        saltados = [e for e in lista if e.lower() in protegidos]
        lista = [e for e in lista if e.lower() not in protegidos]
        rutas = _rutas(lista) if perfil.reabrir else {}
        cerrados = [exe for exe in lista if _cerrar_programa(exe)]
        if cerrados:
            pasos.append("Programas cerrados: " + ", ".join(cerrados))
            est["reabrir"] = [rutas[e.lower()] for e in cerrados if e.lower() in rutas]
        if saltados:
            pasos.append("Protegidos, no se cerraron: " + ", ".join(saltados))
    pausados = []
    for s in perfil.pausar_servicios:
        if _servicio_corriendo(s):
            avisar(f"Pausando {SERVICIOS.get(s, s)}…")
            codigo, _ = sistema.ejecutar(["net", "stop", s, "/y"], 120)
            if codigo == 0:
                pausados.append(s)
                pasos.append(f"Pausado: {SERVICIOS.get(s, s)}")
    est["servicios_pausados"] = pausados
    if perfil.silenciar_notificaciones:
        est["notificaciones_antes"] = _leer_notificaciones()
        _notificaciones(False)
        pasos.append("Notificaciones silenciadas")
    if perfil.modo_juego:
        est["modo_juego_antes"] = _leer_modo_juego()
        _modo_juego(True)
        pasos.append("Modo de juego activado")
    if perfil.apagar_wsl:
        avisar("Apagando Linux para Windows (WSL), Docker y Podman…")
        texto = apagar_wsl()
        if texto:
            pasos.append(texto)
    if perfil.liberar_ram:
        avisar("Liberando memoria…")
        liberado, _ = liberar_ram()
        pasos.append(f"Memoria liberada: {sistema.tamano_legible(liberado).replace('.', ',')}")
    cfg["estado"] = est
    cfg["activo"] = clave
    guardar_config(cfg)
    return pasos


# ---------------------------------------------------------------- hibernacion
# hiberfil.sys guarda la RAM al hibernar y al apagar con «Inicio rápido». Completo ocupa ~40 %
# de la RAM; reducido (~20 %) solo sirve para el Inicio rápido (quita «Hibernar» del menú);
# apagado lo borra, pero se pierden la hibernación y el Inicio rápido. Todo se deshace con
# powercfg. Nunca entra en «Arreglar todo» ni en el mantenimiento automático.
_CLAVE_ENERGIA = r"SYSTEM\CurrentControlSet\Control\Power"
_CLAVE_ARRANQUE = r"SYSTEM\CurrentControlSet\Control\Session Manager\Power"
HIBER_COMPLETO, HIBER_REDUCIDO = 2, 1         # valores de HiberFileType

# accion -> comandos (en orden). «reducir» la enciende primero por si estaba apagada.
COMANDOS_HIBERNACION = {
    "reducir": [["powercfg", "/hibernate", "on"], ["powercfg", "/hibernate", "/type", "reduced"]],
    "completo": [["powercfg", "/hibernate", "on"], ["powercfg", "/hibernate", "/type", "full"]],
    "apagar": [["powercfg", "/hibernate", "off"]],
    "encender": [["powercfg", "/hibernate", "on"]],
}


@dataclass
class Hibernacion:
    encendida: bool
    tipo: str               # "completo", "reducido" o "" (apagada)
    tamano: int             # bytes de hiberfil.sys (0 si no existe)
    ruta: str
    inicio_rapido: bool     # el Inicio rapido esta activo de verdad (necesita hibernacion)
    bateria: bool           # laptop o tableta: tiene bateria

    @property
    def texto(self) -> str:
        if not self.encendida:
            return "Desactivada"
        return "Reducida" if self.tipo == "reducido" else "Completa"


def _leer_dword(ruta: str, valor: str) -> int | None:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return int(winreg.QueryValueEx(k, valor)[0])
    except (OSError, ValueError, TypeError):
        return None


def _tamano_en_raiz(nombre: str) -> tuple[int, str]:
    """Tamano de un archivo de la raiz del disco del sistema leido del listado de la carpeta
    (hiberfil.sys esta siempre abierto por Windows: no se puede abrir para medirlo)."""
    unidad = os.environ.get("SystemDrive", "C:") or "C:"
    if not re.fullmatch(r"[A-Za-z]:", unidad):
        unidad = "C:"
    ruta = unidad + "\\" + nombre
    try:
        with os.scandir(unidad + "\\") as it:
            for e in it:
                if e.name.lower() == nombre.lower():
                    return e.stat(follow_symlinks=False).st_size, ruta
    except OSError:
        pass
    return 0, ruta


def tiene_bateria() -> bool:
    class _Estado(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("bandera", ctypes.c_ubyte), ("pct", ctypes.c_ubyte),
                    ("ahorro", ctypes.c_ubyte), ("seg", wintypes.DWORD), ("total", wintypes.DWORD)]
    e = _Estado()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(e)):
            return False
    except Exception:     # noqa: BLE001
        return False
    return e.bandera not in (128, 255)      # 128 = sin bateria; 255 = desconocido


def interpretar_hibernacion(habilitada: int | None, tipo: int | None, tamano: int,
                            ram_total: int, hiberboot: int | None) -> tuple[bool, str, bool]:
    """(encendida, tipo, inicio_rapido) a partir del registro y del tamano del archivo.
    Si el registro no dice el tipo, se deduce del tamano (reducido ~20 % de la RAM)."""
    encendida = bool(habilitada) if habilitada is not None else tamano > 0
    if not encendida:
        return False, "", False
    if tipo == HIBER_REDUCIDO:
        clase = "reducido"
    elif tipo == HIBER_COMPLETO:
        clase = "completo"
    elif tamano and ram_total and tamano < ram_total * 0.3:
        clase = "reducido"
    else:
        clase = "completo"
    return True, clase, hiberboot != 0          # sin el valor, Windows lo trae encendido


def hibernacion() -> Hibernacion:
    """Estado actual. Solo lee (el registro y el listado de la raiz del disco)."""
    tamano, ruta = _tamano_en_raiz("hiberfil.sys")
    encendida, tipo, rapido = interpretar_hibernacion(
        _leer_dword(_CLAVE_ENERGIA, "HibernateEnabled"), _leer_dword(_CLAVE_ENERGIA, "HiberFileType"),
        tamano, memoria().total, _leer_dword(_CLAVE_ARRANQUE, "HiberbootEnabled"))
    return Hibernacion(encendida, tipo, tamano if encendida else 0, ruta, rapido, tiene_bateria())


def acciones_hibernacion(h: Hibernacion) -> list[str]:
    """Que se puede hacer desde el estado actual, en el orden en que se muestran."""
    if not h.encendida:
        return ["encender", "reducir"]
    if h.tipo == "reducido":
        return ["completo", "apagar"]
    return ["reducir", "apagar"]


def cambiar_hibernacion(accion: str) -> Hibernacion:
    """Corre powercfg para `accion` (ver COMANDOS_HIBERNACION). Necesita administrador."""
    if accion not in COMANDOS_HIBERNACION:
        raise ValueError(f"Acción desconocida: {accion}")
    for comando in COMANDOS_HIBERNACION[accion]:
        codigo, salida = sistema.ejecutar(comando, 60)
        if codigo != 0:
            detalle = salida.strip() or f"powercfg terminó con código {codigo}"
            raise RuntimeError(f"Windows rechazó el cambio de hibernación.\n\n{detalle}")
    return hibernacion()
