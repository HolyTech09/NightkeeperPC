"""Puntos de restauracion: verlos, crear uno, abrir «Restaurar sistema» y borrar los viejos.

Todo lo de leer va en una sola llamada a PowerShell (Get-ComputerRestorePoint, Win32_ShadowStorage
y Win32_ShadowCopy). Se usa WMI y no `vssadmin list`, porque vssadmin escribe en el idioma de
Windows y las fechas con el formato regional. Si «Protección del sistema» esta encendida en C: se
lee del registro (SPP\\Clients), que es donde Windows guarda los discos protegidos.

Cada punto de restauracion es una instantanea (shadow copy) del disco. Borrar los viejos = borrar
las instantaneas de C: menos la mas reciente; se identifican por su ID y se vuelven a leer justo
antes de borrar, para no borrar nunca la mas nueva aunque se haya creado otra mientras tanto.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import sistema
from .fechas import en_frase, fecha, fecha_y_hora

# valor de HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SPP\Clients con los discos protegidos
_CLAVE_SPP = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\SPP\Clients"
_VALOR_SPP = "{09F7EDC5-294E-4180-AF6A-FB0E6A0E9513}"

# RestorePointType de Win32 (SRSetRestorePoint)
TIPOS = {
    0: "Programa instalado",
    1: "Programa desinstalado",
    6: "Restauración",
    7: "Automático",
    10: "Driver instalado",
    11: "Primer arranque",
    12: "Cambio de configuración",
    13: "Operación cancelada",
    14: "Copia de seguridad",
    18: "Actualización de Windows",
}

_ID = re.compile(r"^\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\}$")


@dataclass
class Punto:
    numero: int
    fecha: datetime | None          # con zona horaria (UTC); para mostrar usa fecha_texto
    descripcion: str
    tipo: int

    @property
    def tipo_texto(self) -> str:
        return TIPOS.get(self.tipo, f"Tipo {self.tipo}")

    @property
    def fecha_texto(self) -> str:
        return fecha_local(self.fecha)


@dataclass
class Instantanea:
    id: str
    fecha: datetime | None
    volumen: str


@dataclass
class Estado:
    puntos: list[Punto] = field(default_factory=list)       # del mas nuevo al mas viejo
    instantaneas: list[Instantanea] = field(default_factory=list)
    volumen: str = ""               # \\?\Volume{…}\ del disco de Windows
    protegido: bool | None = None   # None = no se pudo saber
    usado: int = 0                  # bytes que ocupan las instantaneas de C:
    reservado: int = 0
    maximo: int = 0                 # tope que Windows les deja usar (0 = sin dato o sin limite)
    error_puntos: str = ""          # por que no se pudo leer la lista (sin admin, servicio apagado…)
    error_espacio: str = ""

    @property
    def viejas(self) -> list[Instantanea]:
        """Instantaneas de C: que se borrarian con «Borrar los viejos» (todas menos la mas nueva)."""
        return plan_borrado(self.instantaneas, self.volumen)

    @property
    def mas_reciente(self) -> Punto | None:
        return self.puntos[0] if self.puntos else None


# ---------------------------------------------------------------- fechas
def fecha_wmi(texto: str) -> datetime | None:
    """«20261202052429.291840-000» (formato CIM_DATETIME: el final son minutos respecto a UTC)."""
    m = re.match(r"^(\d{14})(?:\.(\d{1,6}))?([+-])(\d{3})", (texto or "").strip())
    if not m:
        return None
    try:
        base = datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    except ValueError:
        return None
    micro = int((m.group(2) or "0").ljust(6, "0"))
    minutos = int(m.group(4)) * (1 if m.group(3) == "+" else -1)
    return base.replace(microsecond=micro, tzinfo=timezone(timedelta(minutes=minutos)))


def fecha_utc(texto: str) -> datetime | None:
    """«20261202052429» en UTC (como lo escribe el script de leer())."""
    try:
        return datetime.strptime((texto or "").strip(), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fecha_local(f: datetime | None) -> str:
    """El dia del punto con el formato de la app («hoy, 14:30», «8 dic»); la hora exacta, en
    `fecha_exacta`."""
    return fecha(f) if f is not None else "—"


def fecha_exacta(f: datetime | None) -> str:
    """Siempre con hora («8 dic, 21:48»): para tooltips y mensajes de error."""
    return fecha_y_hora(f) if f is not None else "—"


def _orden(f: datetime | None) -> datetime:
    return f if f is not None else datetime.min.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- lectura
_SCRIPT_LEER = r"""
$r = [ordered]@{ volumen = ''; puntos = @(); almacen = @(); copias = @(); error_puntos = ''; error_espacio = '' }
try { $r.volumen = [string](Get-CimInstance Win32_Volume -Filter "DriveLetter='$($env:SystemDrive)'").DeviceID } catch { }
try {
  $r.puntos = @(Get-ComputerRestorePoint | ForEach-Object {
    [pscustomobject]@{ numero = [int]$_.SequenceNumber; fecha = [string]$_.CreationTime;
                       descripcion = [string]$_.Description; tipo = [int]$_.RestorePointType } })
} catch { $r.error_puntos = $_.Exception.Message }
try {
  $r.almacen = @(Get-CimInstance Win32_ShadowStorage | ForEach-Object {
    [pscustomobject]@{ volumen = [string]$_.Volume.DeviceID; usado = [int64]$_.UsedSpace;
                       reservado = [int64]$_.AllocatedSpace; maximo = [int64]$_.MaxSpace } })
  $r.copias = @(Get-CimInstance Win32_ShadowCopy | ForEach-Object {
    $f = ''; if ($_.InstallDate) { $f = $_.InstallDate.ToUniversalTime().ToString('yyyyMMddHHmmss') }
    [pscustomobject]@{ id = [string]$_.ID; fecha = $f; volumen = [string]$_.VolumeName;
                       cliente = [bool]$_.ClientAccessible } })
} catch { $r.error_espacio = $_.Exception.Message }
[pscustomobject]$r | ConvertTo-Json -Depth 4 -Compress
"""


def _lista(x) -> list:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def _mismo_volumen(a: str, b: str) -> bool:
    return bool(a) and bool(b) and a.strip().rstrip("\\").lower() == b.strip().rstrip("\\").lower()


def interpretar(datos: dict) -> Estado:
    """Arma el Estado con lo que devolvio el script (sin la proteccion: eso va aparte)."""
    e = Estado(volumen=str(datos.get("volumen") or ""),
               error_puntos=str(datos.get("error_puntos") or "").strip(),
               error_espacio=str(datos.get("error_espacio") or "").strip())
    for p in _lista(datos.get("puntos")):
        if not isinstance(p, dict):
            continue
        e.puntos.append(Punto(int(p.get("numero") or 0), fecha_wmi(str(p.get("fecha") or "")),
                              str(p.get("descripcion") or "").strip() or "(sin descripción)",
                              int(p.get("tipo") or 0)))
    e.puntos.sort(key=lambda p: (_orden(p.fecha), p.numero), reverse=True)
    for c in _lista(datos.get("copias")):
        if not isinstance(c, dict) or not c.get("cliente", True):
            continue        # las que no son «accesibles para el cliente» no son puntos de restauracion
        e.instantaneas.append(Instantanea(str(c.get("id") or ""), fecha_utc(str(c.get("fecha") or "")),
                                          str(c.get("volumen") or "")))
    for a in _lista(datos.get("almacen")):
        if isinstance(a, dict) and (_mismo_volumen(str(a.get("volumen") or ""), e.volumen) or not e.volumen):
            e.usado += int(a.get("usado") or 0)
            e.reservado += int(a.get("reservado") or 0)
            e.maximo += int(a.get("maximo") or 0)
    return e


def plan_borrado(instantaneas: list[Instantanea], volumen: str) -> list[Instantanea]:
    """Las instantaneas del disco `volumen` menos la mas reciente. Si alguna no tiene fecha no se
    sabe cual es la mas nueva: no se propone borrar nada."""
    delvol = [i for i in instantaneas if _mismo_volumen(i.volumen, volumen) and _ID.match(i.id)]
    if len(delvol) < 2 or any(i.fecha is None for i in delvol):
        return []
    delvol.sort(key=lambda i: i.fecha)
    return delvol[:-1]


def protegido_en(entradas: list[str], volumen: str, letra: str = "C:") -> bool:
    """¿El disco aparece en la lista de SPP\\Clients? Cada entrada es como
    «\\\\?\\Volume{guid}\\:(C%3A)»."""
    guid = re.search(r"\{[0-9A-Fa-f-]{36}\}", volumen or "")
    marca = "(" + letra.upper().replace(":", "%3A") + ")"
    for e in entradas or []:
        e = str(e)
        if guid and guid.group(0).lower() in e.lower():
            return True
        if marca in e.upper():
            return True
    return False


def _entradas_spp() -> list[str] | None:
    """Discos con «Protección del sistema» segun el registro (solo lectura). None = no se pudo leer."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CLAVE_SPP, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            try:
                valor, _ = winreg.QueryValueEx(k, _VALOR_SPP)
            except FileNotFoundError:
                return []           # la clave existe pero ningun disco esta protegido
    except FileNotFoundError:
        return []
    except OSError:
        return None
    if isinstance(valor, str):
        return [valor]
    return [str(v) for v in (valor or [])]


def proteccion(volumen: str) -> bool | None:
    entradas = _entradas_spp()
    if entradas is None:
        return None
    return protegido_en(entradas, volumen, os.environ.get("SystemDrive", "C:"))


def leer() -> Estado:
    """Puntos, espacio de las instantaneas de C: y si la proteccion esta encendida. Solo lee."""
    texto = sistema.powershell(_SCRIPT_LEER, tiempo=120).strip()
    datos = json.loads(texto) if texto else {}
    if isinstance(datos, list):
        datos = datos[0] if datos else {}
    e = interpretar(datos)
    e.protegido = proteccion(e.volumen)
    return e


# ---------------------------------------------------------------- acciones
DESCRIPCION_MANUAL = "NightkeeperPC: punto manual"


def _ultimo_numero() -> int:
    t = sistema.powershell("(Get-ComputerRestorePoint | Measure-Object SequenceNumber -Maximum).Maximum",
                           tiempo=120).strip()
    try:
        return int(t or 0)
    except ValueError:
        return 0


def crear_ahora(descripcion: str = DESCRIPCION_MANUAL) -> tuple[bool, str]:
    """Crea un punto y dice si de verdad hay uno nuevo: Windows solo deja crear uno cada 24 horas
    y, si ya hay uno reciente, Checkpoint-Computer no falla, solo no lo crea."""
    try:
        antes = _ultimo_numero()
    except Exception:     # noqa: BLE001 - si no se puede comparar, se confia en Checkpoint-Computer
        antes = -1
    ok, mensaje = sistema.crear_punto_restauracion(descripcion)
    if not ok:
        return False, mensaje
    if antes < 0:
        return True, mensaje
    try:
        despues = _ultimo_numero()
    except Exception:     # noqa: BLE001
        return True, mensaje
    if despues > antes:
        return True, "Punto de restauración creado."
    return True, ("Windows no creó uno nuevo: ya hay uno de las últimas 24 horas y solo permite uno "
                  "al día.")


def activar_proteccion() -> tuple[bool, str]:
    """Enciende «Protección del sistema» en el disco de Windows (Enable-ComputerRestore)."""
    unidad = os.environ.get("SystemDrive", "C:").rstrip("\\") + "\\"
    try:
        sistema.powershell(f"Enable-ComputerRestore -Drive '{unidad}'", tiempo=120)
        return True, f"Protección del sistema activada en {unidad[:2]}."
    except Exception as e:     # noqa: BLE001
        return False, f"No se pudo activar la protección del sistema.\n\nDetalle: {e}"


def abrir_restaurar_sistema() -> None:
    """Abre el asistente de Windows «Restaurar sistema» (rstrui.exe), sin esperar a que se cierre."""
    ruta = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "rstrui.exe")
    if not os.path.exists(ruta):
        raise FileNotFoundError("Este Windows no tiene «Restaurar sistema» (rstrui.exe).")
    # con ShellExecute (startfile) y no con Popen: rstrui pide administrador y, sin él, CreateProcess
    # falla con «se requiere elevación» en vez de mostrar el aviso de Windows
    os.startfile(ruta)       # noqa: S606


def borrar_viejos(ids_esperados: list[str], avisar=lambda _t: None) -> tuple[int, list[str]]:
    """Borra las instantaneas viejas de C: (todas menos la mas reciente). `ids_esperados` son las
    que se le mostraron al usuario: si al volver a leer ya no coinciden (se creo un punto nuevo,
    Windows borro alguno), no se borra nada. Devuelve (borradas, errores)."""
    if not sistema.es_admin():
        raise PermissionError("Para borrar puntos de restauración, abre NightkeeperPC como "
                              "administrador.")
    actual = leer()
    plan = actual.viejas
    if not plan or {i.id.lower() for i in plan} != {i.lower() for i in ids_esperados}:
        raise RuntimeError("La lista de puntos de restauración cambió desde la última lectura. "
                           "No se borró nada.")
    borradas, errores = 0, []
    for n, inst in enumerate(plan, 1):
        if not _ID.match(inst.id):          # nunca deberia pasar: plan_borrado ya filtra
            errores.append(f"{inst.id}: identificador no válido, no se tocó.")
            continue
        avisar(f"Borrando punto viejo {n} de {len(plan)}…")
        try:
            sistema.powershell(f"Get-CimInstance Win32_ShadowCopy -Filter \"ID='{inst.id}'\" | "
                               "Remove-CimInstance", tiempo=300)
            borradas += 1
        except Exception as e:     # noqa: BLE001
            errores.append(f"{fecha_exacta(inst.fecha)}: {e}")
    return borradas, errores


# ---------------------------------------------------------------- textos para la ventana
def texto_espacio(e: Estado) -> str:
    """«Ocupan 6.6 GB de un máximo de 10.0 GB.»"""
    if e.error_espacio and not e.usado:
        return "No se pudo leer cuánto espacio ocupan."
    usado = sistema.tamano_legible(e.usado)
    if e.maximo <= 0 or e.maximo >= 2**62:          # sin tope (vssadmin dice «UNBOUNDED»)
        return f"Ocupan {usado} del disco (sin límite)."
    return f"Ocupan {usado} de un máximo de {sistema.tamano_legible(e.maximo)}."


def texto_cantidad(n: int) -> str:
    return "1 punto" if n == 1 else f"{n} puntos"


def texto_confirmar_borrado(e: Estado) -> str:
    """Lo que se pregunta antes de borrar: cuantos exactamente y cual se queda."""
    n = len(e.viejas)
    previos = max(0, len(e.puntos) - 1)
    if n == previos:
        que = f"los {n} puntos de restauración viejos" if n != 1 else "el punto de restauración viejo"
    else:       # hay instantaneas que no salen en la lista (de otros programas o de copias de seguridad)
        incluye = ("el punto de restauración anterior al más reciente" if previos == 1 else
                   f"los {previos} puntos de restauración anteriores al más reciente" if previos else
                   "copias de otros programas que no salen en la lista")
        que = f"{n} copias viejas del disco (incluyen {incluye})"
    queda = e.mas_reciente
    conserva = (f"Se conserva solo el más reciente: «{queda.descripcion}», {en_frase(queda.fecha_texto, de=True)}."
                if queda else "Se conserva solo la copia más reciente.")
    return (f"Se borrarán {que}.\n\n{conserva}\n\nEsto no se puede deshacer.\n\n¿Borrarlos?")
