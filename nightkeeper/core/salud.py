"""Salud de los discos: SMART crudo, historial y alertas por cambio.

Windows da dos fuentes:
  * Get-StorageReliabilityCounter (todos los discos, NVMe incluido): temperatura, desgaste,
    horas, errores sin corregir. Ya normalizado, pero sin los atributos que avisan antes.
  * root\\wmi MSStorageDriver_FailurePredictData (solo SATA/ATA): la tabla SMART cruda de 512
    bytes: 2 de version + 30 atributos de 12 bytes (id, banderas[2], actual, peor, crudo[6],
    reservado). MSStorageDriver_FailureThresholds trae los umbrales con el mismo formato
    (id, umbral, reservado[10]).

Lo valioso no es el valor sino el CAMBIO (idea de CrystalDiskInfo): un disco con 8 sectores
reasignados desde hace 3 años puede seguir asi 3 anos mas; uno que paso de 0 a 8 esta semana se
esta muriendo. Por eso cada revision se guarda en `salud_discos.jsonl` y se compara.
"""
from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field

from . import sistema
from .fechas import en_frase, fecha

# en palabras de todos los dias; el nombre SMART va entre parentesis para quien lo busque asi
ATRIBUTOS = {5: "zonas dañadas reemplazadas (sectores reasignados)", 9: "horas encendido",
             12: "encendidos", 187: "errores de lectura sin corregir",
             194: "temperatura", 197: "zonas dudosas por revisar (sectores pendientes)",
             198: "zonas ilegibles (sectores irrecuperables)", 199: "errores de cable (CRC)"}
GRAVES = (5, 187, 197, 198)          # cualquier valor > 0 ya es aviso; si sube, es alarma
ARCHIVO = "salud_discos.jsonl"


def parsear_smart(datos: bytes, umbrales: bytes = b"") -> dict[int, dict]:
    """Tabla SMART cruda -> {id: {actual, peor, crudo, umbral}}."""
    lim = {}
    for k in range(30):
        o = 2 + 12 * k
        if o + 2 <= len(umbrales) and umbrales[o]:
            lim[umbrales[o]] = umbrales[o + 1]
    salida = {}
    for k in range(30):
        o = 2 + 12 * k
        if o + 12 > len(datos):
            break
        ident = datos[o]
        if not ident:
            continue
        crudo = int.from_bytes(datos[o + 5:o + 11], "little")
        # varios fabricantes empaquetan otros datos en los bytes altos
        crudo &= 0xFF if ident == 194 else 0xFFFFFFFF
        salida[ident] = {"actual": datos[o + 3], "peor": datos[o + 4], "crudo": crudo,
                         "umbral": lim.get(ident, 0)}
    return salida


@dataclass
class Disco:
    clave: str                       # numero de serie (o nombre si no hay)
    nombre: str
    tipo: str
    tamano: int
    salud: str                       # Sano, Advertencia, Mal estado
    temperatura: int | None = None
    temperatura_max: int | None = None
    desgaste: int | None = None
    horas: int | None = None
    errores: int = 0
    smart: dict[int, int] = field(default_factory=dict)     # id -> valor crudo
    bajo_umbral: list[int] = field(default_factory=list)    # atributos por debajo del umbral
    predice_falla: bool = False
    # calculados al comparar con el historial
    detalle: str = ""
    cambios: list[str] = field(default_factory=list)
    alerta: bool = False

    def foto(self) -> dict:
        return {k: getattr(self, k) for k in ("nombre", "tipo", "salud", "temperatura", "desgaste",
                                               "horas", "errores", "predice_falla")} | {
            "smart": {str(i): v for i, v in self.smart.items()}, "bajo_umbral": self.bajo_umbral}


def _normal(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def leer() -> list[Disco]:
    script = r"""
$fp = @{}; $um = @{}; $pr = @{}
Get-CimInstance -Namespace root\wmi MSStorageDriver_FailurePredictData -ErrorAction SilentlyContinue | ForEach-Object { $fp[$_.InstanceName] = [Convert]::ToBase64String([byte[]]$_.VendorSpecific) }
Get-CimInstance -Namespace root\wmi MSStorageDriver_FailureThresholds -ErrorAction SilentlyContinue | ForEach-Object { $um[$_.InstanceName] = [Convert]::ToBase64String([byte[]]$_.VendorSpecific) }
Get-CimInstance -Namespace root\wmi MSStorageDriver_FailurePredictStatus -ErrorAction SilentlyContinue | ForEach-Object { $pr[$_.InstanceName] = [bool]$_.PredictFailure }
$d = @(Get-PhysicalDisk | ForEach-Object { $r = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue
  [pscustomobject]@{N=$_.FriendlyName; SN=[string]$_.SerialNumber; M=[string]$_.MediaType; B=[string]$_.BusType;
  S=[int64]$_.Size; H=[string]$_.HealthStatus; T=$r.Temperature; TM=$r.TemperatureMax; W=$r.Wear;
  P=$r.PowerOnHours; RE=$r.ReadErrorsUncorrected; WE=$r.WriteErrorsUncorrected} })
$s = @($fp.Keys | ForEach-Object { [pscustomobject]@{I=$_; D=$fp[$_]; U=$um[$_]; F=$pr[$_]} })
[pscustomobject]@{D=$d; S=$s} | ConvertTo-Json -Compress -Depth 4
"""
    datos = sistema.powershell_json(script, 120)[0]
    smart = []
    for s in datos.get("S") or []:
        m = re.search(r"Prod_([^\\]+)", s.get("I") or "", re.I)
        smart.append((_normal(m.group(1)) if m else "",
                      parsear_smart(base64.b64decode(s.get("D") or ""), base64.b64decode(s.get("U") or "")),
                      bool(s.get("F"))))
    discos = []
    for d in datos.get("D") or []:
        nombre = d.get("N") or "Disco"
        tipo = {"SSD": "SSD", "HDD": "Disco duro", "SCM": "Memoria"}.get(d.get("M"), "Disco")
        if d.get("B") == "NVMe":
            tipo = "SSD NVMe"
        elif d.get("B") == "USB":
            tipo += " USB"
        disco = Disco(
            clave=(d.get("SN") or "").strip(" .") or nombre, nombre=nombre, tipo=tipo,
            tamano=d.get("S") or 0,
            salud={"Healthy": "Sano", "Warning": "Advertencia", "Unhealthy": "Mal estado"}.get(
                d.get("H"), d.get("H") or "?"),
            temperatura=d.get("T") or None, temperatura_max=d.get("TM") or None,
            desgaste=d.get("W") if tipo.startswith("SSD") else None, horas=d.get("P") or None,
            errores=(d.get("RE") or 0) + (d.get("WE") or 0))
        # la instancia WMI trae el modelo cortado a 16 caracteres
        for prod, tabla, predice in smart:
            if prod and _normal(nombre).startswith(prod):
                disco.smart = {i: a["crudo"] for i, a in tabla.items() if i in ATRIBUTOS}
                disco.bajo_umbral = [i for i, a in tabla.items() if a["umbral"] and a["actual"] <= a["umbral"]]
                disco.predice_falla = predice
                disco.horas = disco.horas or disco.smart.get(9)
                disco.temperatura = disco.temperatura or disco.smart.get(194)
                break
        discos.append(disco)
    return discos


# ---------------------------------------------------------------- historial
def historial() -> list[dict]:
    try:
        with open(sistema.carpeta_datos() / ARCHIVO, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError):
        return []


def evaluar(d: Disco, anteriores: list[dict]) -> None:
    """Llena detalle, cambios y alerta comparando con las fotos anteriores del mismo disco.
    Pura (sin E/S) para poder probarla."""
    previas = [h["discos"][d.clave] | {"fecha": h["fecha"]} for h in anteriores if d.clave in h.get("discos", {})]
    partes, cambios = [], []
    alerta = d.salud != "Sano" or d.predice_falla or bool(d.bajo_umbral)
    if d.temperatura:
        partes.append(f"{d.temperatura} °C")
        alerta |= d.temperatura >= 60
    if d.desgaste is not None:
        partes.append(f"desgaste {d.desgaste} %")
        alerta |= d.desgaste >= 80
    if d.horas:
        partes.append(f"{d.horas:,} horas encendido".replace(",", " "))
    if d.errores:
        partes.append(f"{d.errores} errores de lectura o escritura sin corregir")
        alerta = True
    for i in GRAVES:
        v = d.smart.get(i, 0)
        if v:
            partes.append(f"{v} {ATRIBUTOS[i]}")
            alerta = True
    if d.smart.get(199):
        partes.append(f"{d.smart[199]} {ATRIBUTOS[199]}")
    if d.predice_falla:
        partes.append("el propio disco avisa que puede fallar pronto (SMART)")
    if d.bajo_umbral:
        partes.append("valores por debajo del mínimo que marca el fabricante: " + ", ".join(
            ATRIBUTOS.get(i, f"#{i}") for i in d.bajo_umbral))
    if previas:
        ultima, primera = previas[-1], previas[0]
        smart_u = {int(k): v for k, v in (ultima.get("smart") or {}).items()}
        for i in (*GRAVES, 199):
            antes, ahora = smart_u.get(i), d.smart.get(i)
            if antes is not None and ahora is not None and ahora > antes:
                cambios.append(f"{ATRIBUTOS[i]}: {antes} → {ahora} desde {en_frase(fecha(ultima['fecha'], hora=False))}")
                alerta |= i in GRAVES
        if ultima.get("errores") is not None and d.errores > ultima["errores"]:
            cambios.append(f"errores sin corregir: {ultima['errores']} → {d.errores}")
            alerta = True
        if d.desgaste is not None and primera.get("desgaste") is not None and d.desgaste > primera["desgaste"]:
            dias = max(1, (time.time() - time.mktime(time.strptime(primera["fecha"][:10], "%Y-%m-%d"))) / 86400)
            ritmo = (d.desgaste - primera["desgaste"]) / dias * 365
            cambios.append(f"desgaste: {primera['desgaste']} % → {d.desgaste} % desde "
                           f"{en_frase(fecha(primera['fecha'], hora=False))} (~{ritmo:.0f} % al año)")
            if ritmo > 0 and d.desgaste < 100:
                años = (100 - d.desgaste) / ritmo
                alerta |= años < 1
        if ultima.get("salud") and ultima["salud"] != d.salud:
            cambios.append(f"estado: {ultima['salud']} → {d.salud}")
    d.detalle = ", ".join(partes) or "Windows no reporta más datos de este disco"
    d.cambios = cambios
    d.alerta = alerta


def revisar(guardar: bool = True) -> list[Disco]:
    """Lee, compara con el historial y guarda la foto (una por dia como maximo)."""
    discos = leer()
    previas = historial()
    for d in discos:
        evaluar(d, previas)
    if guardar and discos:
        hoy = time.strftime("%Y-%m-%d")
        if not previas or previas[-1].get("fecha", "")[:10] != hoy:
            try:
                with open(sistema.carpeta_datos() / ARCHIVO, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"fecha": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                        "discos": {d.clave: d.foto() for d in discos}},
                                       ensure_ascii=False) + "\n")
            except OSError:
                pass
    return discos


def ultima_alerta() -> list[str]:
    """Discos con aviso en la ultima revision guardada (para el panel), sin volver a leer."""
    h = historial()
    if not h:
        return []
    salida = []
    for clave, f in h[-1].get("discos", {}).items():
        d = Disco(clave, f.get("nombre", clave), f.get("tipo", ""), 0, f.get("salud", "Sano"),
                  f.get("temperatura"), None, f.get("desgaste"), f.get("horas"), f.get("errores") or 0,
                  {int(k): v for k, v in (f.get("smart") or {}).items()}, f.get("bajo_umbral") or [],
                  bool(f.get("predice_falla")))
        evaluar(d, h[:-1])
        if d.alerta:
            salida.append(d.nombre)
    return salida
