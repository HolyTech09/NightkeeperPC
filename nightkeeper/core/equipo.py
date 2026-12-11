"""Mi equipo: la ficha de la PC (Windows, CPU, RAM, graficas, placa, discos), la salud de la
bateria y el estado de Windows Update. Todo es de solo lectura.

La ficha sale de una sola llamada a PowerShell (`leer_ficha`, unos 3-6 s). Incluye las
actualizaciones pendientes segun la ultima revision que hizo Windows (busqueda sin internet,
1-2 s). `buscar_pendientes(en_linea=True)` pregunta a los servidores de Microsoft: tarda minutos.
Nada de aqui pausa, reanuda ni instala actualizaciones.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import sistema
from .fechas import MESES, en_frase
from .fechas import fecha as fecha_app      # el formato de la app; `fecha()` de aqui lee ISO

# ---------------------------------------------------------------- datos


@dataclass
class Modulo:
    capacidad: int = 0          # bytes
    velocidad: int = 0          # MT/s
    tipo: str = ""              # DDR4, DDR5…
    ranura: str = ""
    fabricante: str = ""


@dataclass
class Grafica:
    nombre: str
    driver: str = ""
    fecha_driver: str = ""      # yyyy-mm-dd


@dataclass
class Disco:
    modelo: str
    tipo: str = ""              # «SSD», «HDD» o «»
    bus: str = ""               # «NVMe», «SATA», «USB»…
    tamano: int = 0             # bytes
    salud: str = ""             # «Healthy», «Warning»… (Get-PhysicalDisk)


@dataclass
class Bateria:
    diseno: int = 0             # mWh de fabrica
    completa: int = 0           # mWh que hoy carga al 100 %
    ciclos: int | None = None
    carga: int | None = None    # % de carga ahora
    nombre: str = ""
    fuente: str = ""            # «wmi» o «powercfg»

    @property
    def salud(self) -> int | None:
        return salud_bateria(self.diseno, self.completa)


@dataclass
class EstadoWU:
    reinicio: bool = False
    pausa_hasta: datetime | None = None     # solo si la pausa sigue vigente
    pausa_de: str = ""                      # «todas» o «calidad»
    solo_funciones_hasta: datetime | None = None   # pausa solo de las versiones nuevas
    politica_apagado: bool = False          # NoAutoUpdate = 1
    servicio: str = ""                      # Manual, Automatic, Disabled…
    ultima_instalacion: datetime | None = None
    ultima_busqueda: datetime | None = None


@dataclass
class Pendiente:
    titulo: str
    kb: str = ""
    categoria: str = ""         # ya en español
    tamano: int = 0
    severidad: str = ""         # Critical, Important… (solo las de seguridad)
    descargada: bool = False


@dataclass
class Ficha:
    windows: str = ""           # «Windows 11 Pro»
    version: str = ""           # «25H2»
    build: str = ""             # «26200.8655»
    arquitectura: str = ""
    fabricante: str = ""
    modelo: str = ""
    portatil: bool = False
    cpu: str = ""
    nucleos: int = 0
    hilos: int = 0
    mhz: int = 0
    ram_total: int = 0          # bytes
    ram_libre: int = 0
    modulos: list[Modulo] = field(default_factory=list)
    ranuras: int = 0
    graficas: list[Grafica] = field(default_factory=list)
    placa: str = ""
    bios: str = ""
    bios_fecha: str = ""
    discos: list[Disco] = field(default_factory=list)
    encendido_desde: datetime | None = None
    bateria: Bateria | None = None
    wu: EstadoWU = field(default_factory=EstadoWU)
    pendientes: list[Pendiente] | None = None   # None = no se pudo leer
    leida: datetime | None = None


# ---------------------------------------------------------------- PowerShell
# Una sola llamada. Las fechas salen como texto ISO para no depender del idioma de Windows.
# Cada parte va en su propio try: si una falla (por ejemplo root\wmi sin bateria) el resto sigue.
SCRIPT_FICHA = r"""
function F($d) { if ($d) { ([datetime]$d).ToString('yyyy-MM-ddTHH:mm:ss') } else { '' } }
function U($d) { if ($d) { [datetime]::SpecifyKind([datetime]$d, 'Utc').ToLocalTime().ToString('yyyy-MM-ddTHH:mm:ss') } else { '' } }
$r = [ordered]@{}
try {
  $os = Get-CimInstance Win32_OperatingSystem
  $r.Os = [ordered]@{ N=$os.Caption; V=$os.Version; A=$os.OSArchitecture; Ar=(F $os.LastBootUpTime);
    T=[int64]$os.TotalVisibleMemorySize * 1024; L=[int64]$os.FreePhysicalMemory * 1024 }
} catch {}
try {
  $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
  $r.Cv = [ordered]@{ D=[string]$cv.DisplayVersion; U=[string]$cv.UBR; B=[string]$cv.CurrentBuild; R=[string]$cv.ReleaseId }
} catch {}
try {
  $cs = Get-CimInstance Win32_ComputerSystem
  $r.Cs = [ordered]@{ F=$cs.Manufacturer; M=$cs.Model; P=[int]$cs.PCSystemType; T=[int64]$cs.TotalPhysicalMemory }
} catch {}
try {
  $r.Cpu = @(Get-CimInstance Win32_Processor | ForEach-Object {
    [ordered]@{ N=([string]$_.Name).Trim(); C=[int]$_.NumberOfCores; H=[int]$_.NumberOfLogicalProcessors; M=[int]$_.MaxClockSpeed } })
} catch {}
try {
  $r.Ram = @(Get-CimInstance Win32_PhysicalMemory | ForEach-Object {
    $v = [int]$_.ConfiguredClockSpeed; if (-not $v) { $v = [int]$_.Speed }
    [ordered]@{ C=[int64]$_.Capacity; V=$v; T=[int]$_.SMBIOSMemoryType; S=[string]$_.DeviceLocator; F=([string]$_.Manufacturer).Trim() } })
  $r.Ranuras = [int](@(Get-CimInstance Win32_PhysicalMemoryArray | Where-Object { $_.Use -eq 3 } | Measure-Object MemoryDevices -Sum).Sum)
} catch {}
try {
  $r.Gpu = @(Get-CimInstance Win32_VideoController | Where-Object { $_.Name } | ForEach-Object {
    [ordered]@{ N=$_.Name; D=[string]$_.DriverVersion; F=(F $_.DriverDate) } })
} catch {}
try { $b = Get-CimInstance Win32_BaseBoard; $r.Placa = (([string]$b.Manufacturer).Trim() + ' ' + ([string]$b.Product).Trim()).Trim() } catch {}
try { $b = Get-CimInstance Win32_BIOS; $r.Bios = [ordered]@{ F=([string]$b.Manufacturer).Trim(); V=[string]$b.SMBIOSBIOSVersion; D=(F $b.ReleaseDate) } } catch {}
try {
  $r.Discos = @(Get-PhysicalDisk | Sort-Object { [int]$_.DeviceId } | ForEach-Object {
    [ordered]@{ N=([string]$_.FriendlyName).Trim(); M=[string]$_.MediaType; B=[string]$_.BusType; T=[int64]$_.Size; S=[string]$_.HealthStatus } })
} catch {
  try {
    $r.Discos = @(Get-CimInstance Win32_DiskDrive | ForEach-Object {
      [ordered]@{ N=([string]$_.Model).Trim(); M=''; B=[string]$_.InterfaceType; T=[int64]$_.Size; S='' } })
  } catch {}
}
# ---- bateria: solo si Windows ve una
try {
  $bat = @(Get-CimInstance Win32_Battery)
  if ($bat.Count -gt 0) {
    $x = [ordered]@{ N=[string]$bat[0].Name; P=$bat[0].EstimatedChargeRemaining; D=0; C=0; Y=$null; O='wmi' }
    try { $x.D = [int64](@(Get-CimInstance -Namespace root\wmi -ClassName BatteryStaticData)[0].DesignedCapacity) } catch {}
    try { $x.C = [int64](@(Get-CimInstance -Namespace root\wmi -ClassName BatteryFullChargedCapacity)[0].FullChargedCapacity) } catch {}
    try { $x.Y = [int](@(Get-CimInstance -Namespace root\wmi -ClassName BatteryCycleCount)[0].CycleCount) } catch {}
    if (-not $x.D -or -not $x.C) {
      # el informe de bateria de Windows (solo escribe un archivo temporal, que luego se borra)
      $tmp = Join-Path $env:TEMP ('nk_bateria_' + [guid]::NewGuid().ToString('N') + '.xml')
      try {
        & powercfg.exe /batteryreport /xml /output $tmp | Out-Null
        if (Test-Path $tmp) {
          [xml]$xml = Get-Content -LiteralPath $tmp -Raw
          $b1 = @($xml.BatteryReport.Batteries.Battery)[0]
          if ($b1) { $x.D = [int64]$b1.DesignCapacity; $x.C = [int64]$b1.FullChargeCapacity
                     if ($b1.CycleCount -ne $null -and $b1.CycleCount -ne '') { $x.Y = [int]$b1.CycleCount }
                     $x.O = 'powercfg' }
        }
      } catch {} finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
    }
    $r.Bat = $x
  }
} catch {}
# ---- Windows Update (solo lectura)
$w = [ordered]@{}
$w.R = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired')
try {
  $ux = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' -ErrorAction SilentlyContinue
  if ($ux) { $w.PE = [string]$ux.PauseUpdatesExpiryTime; $w.PQ = [string]$ux.PauseQualityUpdatesEndTime; $w.PF = [string]$ux.PauseFeatureUpdatesEndTime }
} catch {}
try { $p = Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -ErrorAction SilentlyContinue; $w.NA = [int]$p.NoAutoUpdate } catch {}
try { $w.S = [string](Get-Service wuauserv).StartType } catch {}
try {
  $res = (New-Object -ComObject Microsoft.Update.AutoUpdate).Results
  $w.UI = (U $res.LastInstallationSuccessDate); $w.UB = (U $res.LastSearchSuccessDate)
} catch {}
if (-not $w.UI) { try { $h = Get-HotFix | Where-Object { $_.InstalledOn } | Sort-Object InstalledOn -Descending | Select-Object -First 1; $w.UI = (F $h.InstalledOn) } catch {} }
# pendientes segun la ultima revision de Windows (sin internet: 1-2 s)
try {
  $s = New-Object -ComObject Microsoft.Update.Session
  $s.ClientApplicationID = 'NightkeeperPC'
  $bu = $s.CreateUpdateSearcher(); $bu.Online = $false
  $res = $bu.Search("IsInstalled=0 and IsHidden=0 and Type='Software'")
  $w.Pend = @($res.Updates | ForEach-Object {
    [ordered]@{ T=$_.Title; K=(@($_.KBArticleIDs) -join ','); C=(@($_.Categories | ForEach-Object { $_.Name }) -join '|');
      B=[int64]$_.MaxDownloadSize; S=[string]$_.MsrcSeverity; D=[bool]$_.IsDownloaded } })
} catch { $w.Pend = $null }
$r.Wu = $w
$r.Ahora = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss')
[pscustomobject]$r | ConvertTo-Json -Depth 5 -Compress
"""

SCRIPT_PENDIENTES = r"""
$s = New-Object -ComObject Microsoft.Update.Session
$s.ClientApplicationID = 'NightkeeperPC'
$b = $s.CreateUpdateSearcher()
$b.Online = $true
$r = $b.Search("IsInstalled=0 and IsHidden=0 and Type='Software'")
@($r.Updates | ForEach-Object {
  [pscustomobject]@{ T=$_.Title; K=(@($_.KBArticleIDs) -join ','); C=(@($_.Categories | ForEach-Object { $_.Name }) -join '|');
    B=[int64]$_.MaxDownloadSize; S=[string]$_.MsrcSeverity; D=[bool]$_.IsDownloaded }
}) | ConvertTo-Json -Compress
"""


def leer_ficha() -> Ficha:
    """Lee todo de una vez (unos segundos). Lanza RuntimeError si PowerShell no responde."""
    try:
        datos = sistema.powershell_json(SCRIPT_FICHA, tiempo=180)
    except Exception as e:     # noqa: BLE001
        raise RuntimeError("No se pudieron leer los datos del equipo.\n\nDetalle: " + str(e)) from e
    if not datos:
        raise RuntimeError("Windows no devolvió datos del equipo.")
    return interpretar(datos[0])


def buscar_pendientes(avisar=lambda _: None) -> list[Pendiente]:
    """Pregunta a Windows Update por actualizaciones de Windows sin instalar. Tarda de 30 s a varios
    minutos. Solo busca: no descarga ni instala nada."""
    avisar("Consultando Windows Update…")
    try:
        datos = sistema.powershell_json(SCRIPT_PENDIENTES, tiempo=900)
    except Exception as e:     # noqa: BLE001
        raise RuntimeError("Windows Update no respondió. Revisa la conexión a internet y que el "
                           f"servicio Windows Update no esté deshabilitado.\n\nDetalle: {e}") from e
    return [pendiente(d) for d in datos if isinstance(d, dict)]


# ---------------------------------------------------------------- interpretar (logica pura)
TIPOS_RAM = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 27: "LPDDR", 28: "LPDDR2", 29: "LPDDR3",
             30: "LPDDR4", 34: "DDR5", 35: "LPDDR5"}

# Win32_ComputerSystem.PCSystemType: 2 = portatil (tambien 8 = slate, 9/10 = convertibles)
_PORTATILES = {2, 8, 9, 10}

CATEGORIAS = {
    "security updates": "Seguridad", "critical updates": "Crítica", "definition updates": "Antivirus",
    "update rollups": "Acumulativa", "feature packs": "Funciones nuevas", "upgrades": "Versión nueva de Windows",
    "updates": "Actualización", "drivers": "Driver", "service packs": "Service pack", "tools": "Herramienta",
}

SEVERIDADES = {"critical": "crítica", "important": "importante", "moderate": "moderada", "low": "baja"}


def _texto(v) -> str:
    return "" if v is None else str(v).strip()


def _entero(v, defecto: int = 0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return defecto


def fecha(texto) -> datetime | None:
    """ISO (con o sin zona) -> fecha local sin zona. «» o basura -> None."""
    t = _texto(texto)
    if not t:
        return None
    try:
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is not None:
        try:
            d = d.astimezone().replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            d = d.replace(tzinfo=None)
    return d


def tipo_ram(codigo) -> str:
    return TIPOS_RAM.get(_entero(codigo), "")


def tipo_disco(media, bus="") -> str:
    """MediaType de Get-PhysicalDisk (texto o número) -> «SSD», «HDD» o «». Un NVMe siempre es SSD."""
    m = _texto(media).upper()
    if m in ("SSD", "4", "SCM", "5"):
        return "SSD"
    if m in ("HDD", "3"):
        return "HDD"
    if _texto(bus).upper() in ("NVME", "17"):
        return "SSD"
    return ""


_BUSES = {"17": "NVMe", "11": "SATA", "7": "USB", "8": "RAID", "10": "SAS", "3": "ATA", "15": "Virtual",
          "12": "SD", "13": "MMC", "6": "Fibre Channel", "1": "SCSI", "9": "iSCSI"}


def bus_disco(bus) -> str:
    b = _texto(bus)
    return _BUSES.get(b, "" if b in ("", "0", "Unknown") else b)


def salud_bateria(diseno, completa) -> int | None:
    """% de la capacidad de fabrica que le queda (100 = como nueva). Las nuevas a veces pasan de
    100: se deja en 100. Sin datos -> None."""
    d, c = _entero(diseno), _entero(completa)
    if d <= 0 or c <= 0:
        return None
    return max(0, min(100, round(c * 100 / d)))


def nivel_bateria(salud: int | None) -> str:
    """«bien» (80 % o más), «gastada» (50-79) o «cambiar» (menos de 50)."""
    if salud is None:
        return ""
    if salud >= 80:
        return "bien"
    return "gastada" if salud >= 50 else "cambiar"


def pausa(ux: dict, ahora: datetime) -> tuple[datetime | None, str, datetime | None]:
    """(hasta, de_que, solo_funciones_hasta) segun HKLM\\...\\WindowsUpdate\\UX\\Settings.
    Una pausa vencida no cuenta. «todas» = Pausar actualizaciones de Configuracion; «calidad» = solo
    las mensuales. La pausa de solo funciones (versiones nuevas) se devuelve aparte."""
    todas = fecha(ux.get("PE"))
    calidad = fecha(ux.get("PQ"))
    funciones = fecha(ux.get("PF"))
    vigentes = [(d, n) for d, n in ((todas, "todas"), (calidad, "calidad")) if d and d > ahora]
    hasta, de = max(vigentes, key=lambda x: x[0]) if vigentes else (None, "")
    solo_f = funciones if funciones and funciones > ahora and not hasta else None
    return hasta, de, solo_f


def texto_pausa(hasta: datetime | None, ahora: datetime) -> str:
    if not hasta:
        return "No"
    if (hasta - ahora).days > 5 * 365:
        return f"Sí, sin fecha de fin (hasta {hasta.year})"
    return f"Sí, hasta {en_frase(fecha_corta(hasta, ahora))}"


def fecha_corta(d: datetime | None, ahora: datetime | None = None) -> str:
    """El dia, con el formato de toda la app (fechas.fecha sin hora): «hoy», «20 dic», «5 ene 2025»."""
    return fecha_app(d, hora=False, ahora=ahora) if d else "—"


def fecha_absoluta(d: datetime | None) -> str:
    """«5 ene 2026» siempre con año: para textos que se copian fuera de la app (la ficha)."""
    return f"{d.day} {MESES[d.month - 1]} {d.year}" if d else "—"


def hace(d: datetime | None, ahora: datetime) -> str:
    """«hoy», «ayer», «hace 5 días», «hace 3 meses»."""
    if not d:
        return ""
    dias = (ahora.date() - d.date()).days
    if dias <= 0:
        return "hoy"
    if dias == 1:
        return "ayer"
    if dias < 45:
        return f"hace {dias} días"
    meses = round(dias / 30.4)
    if meses < 18:
        return f"hace {meses} meses"
    return f"hace {round(dias / 365.25)} años"


def tiempo_encendido(desde: datetime | None, ahora: datetime) -> str:
    """«3 d 4 h», «5 h 12 min», «8 min»."""
    if not desde:
        return "—"
    s = max(0, int((ahora - desde).total_seconds()))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    if d:
        return f"{d} d {h} h"
    if h:
        return f"{h} h {m} min"
    return f"{m} min"


def categoria(texto: str) -> str:
    """«Security Updates|Windows 11» -> «Seguridad» (la primera que se conozca)."""
    for c in _texto(texto).split("|"):
        es = CATEGORIAS.get(c.strip().lower())
        if es:
            return es
    return "Actualización"


def pendiente(d: dict) -> Pendiente:
    return Pendiente(titulo=_texto(d.get("T")), kb=_texto(d.get("K")), categoria=categoria(d.get("C")),
                     tamano=_entero(d.get("B")), severidad=SEVERIDADES.get(_texto(d.get("S")).lower(), ""),
                     descargada=bool(d.get("D")))


def tamano_ram(n: int) -> str:
    """La RAM se dice en GB redondos (16 GB, no 15.9 GB)."""
    gb = n / 1024 ** 3
    if gb >= 1:
        return f"{gb:.0f} GB" if abs(gb - round(gb)) < 0.15 else f"{gb:.1f} GB"
    return sistema.tamano_legible(n)


def tamano_disco(n: int) -> str:
    """Como lo dice el fabricante (1 TB, 512 GB): en potencias de 1000."""
    if n >= 10 ** 12:
        return f"{n / 10 ** 12:.1f} TB".replace(".0 TB", " TB")
    return f"{n / 10 ** 9:.0f} GB"


def _lista(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def interpretar(d: dict, ahora: datetime | None = None) -> Ficha:
    """Convierte el JSON de SCRIPT_FICHA en una Ficha. Cualquier parte puede faltar."""
    ahora = ahora or fecha(d.get("Ahora")) or datetime.now()
    f = Ficha(leida=ahora)
    os_ = d.get("Os") or {}
    cv = d.get("Cv") or {}
    nombre = _texto(os_.get("N"))
    f.windows = nombre[len("Microsoft "):] if nombre.startswith("Microsoft ") else nombre
    f.version = _texto(cv.get("D")) or _texto(cv.get("R"))
    base = _texto(cv.get("B")) or _texto(os_.get("V")).split(".")[-1]
    ubr = _texto(cv.get("U"))
    f.build = f"{base}.{ubr}" if base and ubr and ubr != "0" else base
    f.arquitectura = _texto(os_.get("A"))
    f.encendido_desde = fecha(os_.get("Ar"))
    f.ram_libre = _entero(os_.get("L"))

    cs = d.get("Cs") or {}
    f.fabricante, f.modelo = _texto(cs.get("F")), _texto(cs.get("M"))
    f.portatil = _entero(cs.get("P")) in _PORTATILES

    cpus = [c for c in _lista(d.get("Cpu")) if isinstance(c, dict)]
    if cpus:
        f.cpu = " ".join(_texto(cpus[0].get("N")).split())
        f.nucleos = sum(_entero(c.get("C")) for c in cpus)
        f.hilos = sum(_entero(c.get("H")) for c in cpus)
        f.mhz = _entero(cpus[0].get("M"))
        if len(cpus) > 1:
            f.cpu = f"{len(cpus)} × {f.cpu}"

    f.modulos = [Modulo(capacidad=_entero(m.get("C")), velocidad=_entero(m.get("V")), tipo=tipo_ram(m.get("T")),
                        ranura=_texto(m.get("S")), fabricante=_texto(m.get("F")))
                 for m in _lista(d.get("Ram")) if isinstance(m, dict)]
    f.ranuras = _entero(d.get("Ranuras"))
    f.ram_total = sum(m.capacidad for m in f.modulos) or _entero(cs.get("T")) or _entero(os_.get("T"))

    f.graficas = [Grafica(nombre=_texto(g.get("N")), driver=_texto(g.get("D")),
                          fecha_driver=_texto(g.get("F"))[:10])
                  for g in _lista(d.get("Gpu")) if isinstance(g, dict) and _texto(g.get("N"))]
    f.placa = _texto(d.get("Placa"))
    bios = d.get("Bios") or {}
    f.bios = " ".join(x for x in (_texto(bios.get("F")), _texto(bios.get("V"))) if x)
    f.bios_fecha = _texto(bios.get("D"))[:10]
    f.discos = [Disco(modelo=_texto(x.get("N")) or "Disco", tipo=tipo_disco(x.get("M"), x.get("B")),
                      bus=bus_disco(x.get("B")), tamano=_entero(x.get("T")), salud=_texto(x.get("S")))
                for x in _lista(d.get("Discos")) if isinstance(x, dict)]

    b = d.get("Bat")
    if isinstance(b, dict):
        ciclos = b.get("Y")
        carga = b.get("P")
        f.bateria = Bateria(diseno=_entero(b.get("D")), completa=_entero(b.get("C")),
                            ciclos=_entero(ciclos) if ciclos not in (None, "") else None,
                            carga=_entero(carga) if carga not in (None, "") else None,
                            nombre=_texto(b.get("N")), fuente=_texto(b.get("O")))
        if f.bateria.ciclos == 0 and f.bateria.fuente == "wmi":
            f.bateria.ciclos = None     # muchas baterias reportan 0: no se sabe

    w = d.get("Wu") or {}
    hasta, de, solo_f = pausa(w, ahora)
    f.wu = EstadoWU(reinicio=bool(w.get("R")), pausa_hasta=hasta, pausa_de=de, solo_funciones_hasta=solo_f,
                    politica_apagado=_entero(w.get("NA")) == 1, servicio=_texto(w.get("S")),
                    ultima_instalacion=fecha(w.get("UI")), ultima_busqueda=fecha(w.get("UB")))
    pend = w.get("Pend", None) if "Pend" in w else None
    f.pendientes = None if pend is None else [pendiente(p) for p in _lista(pend) if isinstance(p, dict)]
    return f


# ---------------------------------------------------------------- textos para la pagina y para copiar
def texto_windows(f: Ficha) -> str:
    partes = [f.windows or "Windows"]
    if f.version:
        partes.append(f.version)
    t = " ".join(partes)
    if f.build:
        t += f" (compilación {f.build})"
    if f.arquitectura:
        t += f", {f.arquitectura}"
    return t


def texto_cpu(f: Ficha) -> str:
    if not f.cpu:
        return "—"
    extra = []
    if f.nucleos:
        extra.append(f"{f.nucleos} núcleos")
    if f.hilos and f.hilos != f.nucleos:
        extra.append(f"{f.hilos} hilos")
    if f.mhz:
        extra.append(f"{f.mhz / 1000:.1f} GHz")
    return f.cpu + (f" · {', '.join(extra)}" if extra else "")


def texto_ram(f: Ficha) -> str:
    if not f.ram_total:
        return "—"
    t = tamano_ram(f.ram_total)
    tipos = sorted({m.tipo for m in f.modulos if m.tipo})
    vel = sorted({m.velocidad for m in f.modulos if m.velocidad})
    if tipos:
        t += " " + "/".join(tipos)
    if vel:
        t += f" a {vel[0]} MT/s" if len(vel) == 1 else f" a {vel[0]}-{vel[-1]} MT/s"
    if f.modulos:
        n = len(f.modulos)
        caps = {m.capacidad for m in f.modulos}
        modulos = f"{n} × {tamano_ram(caps.pop())}" if len(caps) == 1 else f"{n} módulos"
        if f.ranuras >= n:
            libres = f.ranuras - n
            modulos += f", {f.ranuras} ranuras" + (f" ({libres} libre{'s' if libres != 1 else ''})" if libres
                                                    else " (todas ocupadas)")
        t += f" · {modulos}"
    return t


def texto_grafica(g: Grafica) -> str:
    t = g.nombre
    if g.driver:
        t += f" · driver {g.driver}"
        if g.fecha_driver:
            t += f" ({fecha_app(g.fecha_driver, hora=False)})"
    return t


def texto_disco(x: Disco) -> str:
    partes = [x.modelo]
    detalle = " ".join(p for p in (x.tipo, x.bus) if p)
    if x.tamano:
        detalle = f"{tamano_disco(x.tamano)} {detalle}".strip()
    if detalle:
        partes.append(detalle)
    if x.salud and x.salud.lower() not in ("healthy", "0"):
        estado = {"warning": "advertencia", "unhealthy": "mal estado"}.get(x.salud.lower(), x.salud)
        partes.append(f"estado: {estado}")
    return " · ".join(partes)


def texto_equipo(f: Ficha) -> str:
    t = " ".join(p for p in (f.fabricante, f.modelo) if p and p.lower() not in ("to be filled by o.e.m.",
                                                                              "system product name"))
    return t or "—"


def texto_bios(f: Ficha) -> str:
    if not f.bios:
        return "—"
    return f.bios + (f" ({fecha_app(f.bios_fecha, hora=False)})" if f.bios_fecha else "")


def texto_bateria(b: Bateria, con_mwh: bool = True) -> str:
    """`con_mwh=False`: sin la cifra en mWh (en la pagina va en el tooltip; en la ficha copiada si)."""
    s = b.salud
    if s is None:
        return "Windows no reporta la capacidad de esta batería."
    t = f"{s} % de su capacidad original"
    if con_mwh:
        t += f" ({b.completa:,} de {b.diseno:,} mWh)".replace(",", " ")
    if b.ciclos is not None:
        t += f" · {b.ciclos} ciclos de carga"
    return t


def avisos_wu(w: EstadoWU, ahora: datetime) -> list[tuple[str, str]]:
    """Lo que conviene decir del estado de Windows Update: [(nivel, texto)], nivel «aviso» o «info».
    Solo informa: NightkeeperPC no pausa, reanuda ni cambia politicas."""
    avisos: list[tuple[str, str]] = []
    if w.reinicio:
        avisos.append(("aviso", "Actualizaciones instaladas en espera de reinicio."))
    if w.pausa_hasta:
        que = "Las actualizaciones" if w.pausa_de == "todas" else "Las actualizaciones mensuales"
        if (w.pausa_hasta - ahora).days > 5 * 365:
            avisos.append(("aviso", f"{que} están en pausa hasta {w.pausa_hasta.year}, desde el registro u "
                                    "otro programa. Se quita con «Reanudar actualizaciones» en Windows "
                                    "Update."))
        else:
            avisos.append(("info", f"{que} están en pausa hasta {en_frase(fecha_corta(w.pausa_hasta, ahora))}. "
                                   "Después se reanudan solas."))
    elif w.solo_funciones_hasta:
        avisos.append(("info", "Versiones nuevas de Windows en pausa. Las de seguridad siguen llegando."))
    if w.politica_apagado:
        avisos.append(("aviso", "Una regla de administración del equipo apaga las actualizaciones "
                                "automáticas (directiva de grupo NoAutoUpdate)."))
    if w.servicio.lower() == "disabled":
        avisos.append(("aviso", "Windows Update está desactivado (su servicio está deshabilitado): "
                                "Windows no puede buscar ni instalar actualizaciones."))
    if w.ultima_instalacion and (ahora - w.ultima_instalacion).days > 60 and not w.pausa_hasta:
        avisos.append(("aviso", f"La última actualización se instaló {hace(w.ultima_instalacion, ahora)}. "
                                "Windows suele instalar algo cada mes."))
    return avisos


def ficha_texto(f: Ficha) -> str:
    """La ficha en texto plano, para pegarla en un foro o un correo de soporte."""
    ahora = f.leida or datetime.now()
    lineas = ["Ficha del equipo (NightkeeperPC)",
              f"Equipo: {texto_equipo(f)}",
              f"Windows: {texto_windows(f)}",
              f"Procesador: {texto_cpu(f)}",
              f"Memoria: {texto_ram(f)}"]
    for i, g in enumerate(f.graficas or [], 1):
        lineas.append(f"Gráfica{f' {i}' if len(f.graficas) > 1 else ''}: {texto_grafica(g)}")
    if not f.graficas:
        lineas.append("Gráfica: —")
    lineas.append(f"Tarjeta madre: {f.placa or '—'}")
    lineas.append(f"BIOS: {texto_bios(f)}")
    for i, x in enumerate(f.discos or [], 1):
        lineas.append(f"Disco {i}: {texto_disco(x)}")
    if f.bateria:
        lineas.append(f"Batería: {texto_bateria(f.bateria)}")
    lineas.append(f"Encendida: {tiempo_encendido(f.encendido_desde, ahora)}")
    w = f.wu
    wu = [f"reinicio pendiente: {'sí' if w.reinicio else 'no'}",
          f"en pausa: {texto_pausa(w.pausa_hasta, ahora).lower()}"]
    if f.pendientes is not None:
        wu.append(f"pendientes: {len(f.pendientes)}")
    if w.ultima_instalacion:
        wu.append(f"última instalación: {fecha_absoluta(w.ultima_instalacion)}")
    lineas.append("Windows Update: " + "; ".join(wu))
    return "\n".join(lineas)
