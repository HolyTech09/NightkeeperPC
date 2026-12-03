"""Drivers: lista los instalados, busca e instala actualizaciones de Windows Update (la fuente
oficial; nada de bases de datos de terceros) y respalda o restaura todos los drivers."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import sistema


@dataclass
class Driver:
    dispositivo: str
    clase: str = ""
    fabricante: str = ""
    proveedor: str = ""
    version: str = ""
    fecha: str = ""
    inf: str = ""
    firmado: bool = True
    problema: str = ""          # vacio = funciona bien


@dataclass
class Actualizacion:
    id: str
    titulo: str
    modelo: str = ""
    fabricante: str = ""
    clase: str = ""
    fecha: str = ""
    tamano: int = 0


@dataclass
class ResultadoInstalacion:
    instaladas: list[str]
    fallidas: list[str]
    reiniciar: bool


# Codigos de Win32_PnPEntity.ConfigManagerErrorCode mas comunes.
PROBLEMAS = {
    1: "Mal configurado", 3: "Driver dañado", 10: "No puede iniciar", 18: "Hay que reinstalar el driver",
    22: "Desactivado", 24: "No está presente o falta driver", 28: "Sin driver instalado",
    31: "No funciona bien", 43: "Windows lo detuvo por un fallo", 45: "Desconectado",
}


def listar_drivers() -> list[Driver]:
    script = r"""
$prob = @{}
Get-CimInstance Win32_PnPEntity | Where-Object { $_.ConfigManagerErrorCode -ne 0 } | ForEach-Object { $prob[$_.PNPDeviceID] = [int]$_.ConfigManagerErrorCode }
$lista = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceName } | ForEach-Object {
  $f = ''; if ($_.DriverDate) { $f = $_.DriverDate.ToString('yyyy-MM-dd') }
  $c = 0; if ($prob.ContainsKey($_.DeviceID)) { $c = $prob[$_.DeviceID]; $prob.Remove($_.DeviceID) }
  [pscustomobject]@{ D=$_.DeviceName; C=$_.DeviceClass; M=$_.Manufacturer; P=$_.DriverProviderName;
    V=$_.DriverVersion; F=$f; I=$_.InfName; S=[bool]$_.IsSigned; E=$c }
})
foreach ($id in $prob.Keys) {
  $e = Get-CimInstance Win32_PnPEntity -Filter ("PNPDeviceID='" + $id.Replace('\','\\') + "'")
  $n = $e.Name; if (-not $n) { $n = $id }
  $lista += [pscustomobject]@{ D=$n; C=$e.PNPClass; M=$e.Manufacturer; P=''; V=''; F=''; I=''; S=$true; E=$prob[$id] }
}
$lista | ConvertTo-Json -Compress
"""
    drivers = []
    for d in sistema.powershell_json(script, tiempo=300):
        codigo = int(d.get("E") or 0)
        drivers.append(Driver(
            dispositivo=str(d.get("D") or ""), clase=str(d.get("C") or ""),
            fabricante=str(d.get("M") or ""), proveedor=str(d.get("P") or ""),
            version=str(d.get("V") or ""), fecha=str(d.get("F") or ""),
            inf=str(d.get("I") or ""), firmado=bool(d.get("S", True)),
            problema=PROBLEMAS.get(codigo, f"Problema (código {codigo})") if codigo else ""))
    drivers.sort(key=lambda x: (not x.problema, x.clase.lower(), x.dispositivo.lower()))
    return drivers


def buscar_actualizaciones() -> list[Actualizacion]:
    """Pregunta a Windows Update por drivers nuevos para este equipo. Tarda de 30 s a 3 min."""
    script = r"""
$s = New-Object -ComObject Microsoft.Update.Session
$s.ClientApplicationID = 'NightkeeperPC'
$b = $s.CreateUpdateSearcher()
$b.Online = $true
$r = $b.Search("IsInstalled=0 and IsHidden=0 and Type='Driver'")
@($r.Updates | ForEach-Object {
  $f = ''; if ($_.DriverVerDate) { $f = ([datetime]$_.DriverVerDate).ToString('yyyy-MM-dd') }
  [pscustomobject]@{ I=$_.Identity.UpdateID; T=$_.Title; Mo=$_.DriverModel; Fa=$_.DriverManufacturer;
    C=$_.DriverClass; F=$f; B=[int64]$_.MaxDownloadSize }
}) | ConvertTo-Json -Compress
"""
    try:
        datos = sistema.powershell_json(script, tiempo=900)
    except sistema.ErrorPowerShell as e:
        raise RuntimeError("Windows Update no respondió. Revisa que tengas internet y que el "
                           f"servicio «Windows Update» no esté desactivado.\n\nDetalle: {e}") from e
    return [Actualizacion(id=str(d.get("I")), titulo=str(d.get("T") or ""),
                          modelo=str(d.get("Mo") or ""), fabricante=str(d.get("Fa") or ""),
                          clase=str(d.get("C") or ""), fecha=str(d.get("F") or ""),
                          tamano=int(d.get("B") or 0)) for d in datos]


def instalar_actualizaciones(ids: list[str]) -> ResultadoInstalacion:
    lista = ",".join(f"'{i}'" for i in ids if all(c in "0123456789abcdefABCDEF-" for c in i))
    script = rf"""
$ids = @({lista})
$s = New-Object -ComObject Microsoft.Update.Session
$s.ClientApplicationID = 'NightkeeperPC'
$b = $s.CreateUpdateSearcher()
$r = $b.Search("IsInstalled=0 and Type='Driver'")
$col = New-Object -ComObject Microsoft.Update.UpdateColl
foreach ($u in $r.Updates) {{ if ($ids -contains $u.Identity.UpdateID) {{ if (-not $u.EulaAccepted) {{ $u.AcceptEula() }}; [void]$col.Add($u) }} }}
$salida = @()
if ($col.Count -gt 0) {{
  $d = $s.CreateUpdateDownloader(); $d.Updates = $col; [void]$d.Download()
  $i = $s.CreateUpdateInstaller(); $i.Updates = $col; $res = $i.Install()
  for ($k = 0; $k -lt $col.Count; $k++) {{
    $salida += [pscustomobject]@{{ T=$col.Item($k).Title; R=[int]$res.GetUpdateResult($k).ResultCode; X=[bool]$res.RebootRequired }}
  }}
}}
$salida | ConvertTo-Json -Compress
"""
    datos = sistema.powershell_json(script, tiempo=3600)
    ok = [d["T"] for d in datos if int(d.get("R", 0)) in (2, 3)]
    mal = [d["T"] for d in datos if int(d.get("R", 0)) not in (2, 3)]
    return ResultadoInstalacion(ok, mal, any(d.get("X") for d in datos))


# ---------------------------------------------------------------- versiones viejas (DriverStore)
# Cada actualizacion de un driver deja la version anterior guardada en
# C:\Windows\System32\DriverStore\FileRepository. Los de video (NVIDIA, AMD, Intel) pesan de
# 0.5 a 1.5 GB cada uno. Idea de Driver Store Explorer (lostindark), con dos candados mas:
# se respalda antes de quitar y nunca se toca la version mas nueva ni una que este en uso.
NUNCA_CLASES = {"printer", "printqueue"}      # las impresoras no aparecen como dispositivo en uso


@dataclass
class PaqueteViejo:
    inf: str                  # oem33.inf (nombre publicado)
    original: str             # mtkbtfilter.inf
    proveedor: str
    clase: str
    version: str
    fecha: str
    tamano: int
    queda: str                # version que se conserva


def _version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def elegir_viejos(paquetes: list[dict], usados: set[str]) -> list[dict]:
    """De la lista de paquetes de terceros (I=oemN.inf, O=nombre original, P=proveedor, C=clase,
    V=version, F=fecha) devuelve los que sobran: versiones anteriores de un mismo driver que no
    esten en uso. Siempre se queda la mas nueva de cada grupo y todas las que esten en uso."""
    grupos: dict[tuple, list[dict]] = {}
    for p in paquetes:
        if (p.get("C") or "").lower() in NUNCA_CLASES:
            continue
        clave = ((p.get("O") or "").lower(), (p.get("P") or "").lower(), (p.get("C") or "").lower())
        grupos.setdefault(clave, []).append(p)
    sobran = []
    for lista in grupos.values():
        if len(lista) < 2:
            continue
        lista.sort(key=lambda p: (_version(p.get("V")), p.get("F") or ""), reverse=True)
        nueva = lista[0]
        for p in lista[1:]:
            if (p.get("I") or "").lower() not in usados:
                sobran.append({**p, "queda": nueva.get("V") or ""})
    return sobran


def versiones_viejas() -> list[PaqueteViejo]:
    script = r"""
$usados = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object InfName | ForEach-Object { $_.InfName.ToLower() })
$p = @(Get-WindowsDriver -Online | ForEach-Object {
  $dir = Split-Path $_.OriginalFileName
  $b = (Get-ChildItem -LiteralPath $dir -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
  $f = ''; if ($_.Date) { $f = $_.Date.ToString('yyyy-MM-dd') }
  [pscustomobject]@{ I=$_.Driver; O=[IO.Path]::GetFileName($_.OriginalFileName); P=$_.ProviderName;
    C=$_.ClassName; V=$_.Version; F=$f; B=[int64]$b }
})
[pscustomobject]@{ U=$usados; P=$p } | ConvertTo-Json -Compress -Depth 4
"""
    datos = sistema.powershell_json(script, tiempo=600)[0]
    usados = {u.lower() for u in (datos.get("U") or [])}
    paquetes = datos.get("P") or []
    return [PaqueteViejo(p["I"], p.get("O") or "", p.get("P") or "", p.get("C") or "",
                         p.get("V") or "", p.get("F") or "", int(p.get("B") or 0), p["queda"])
            for p in sorted(elegir_viejos(paquetes, usados), key=lambda p: -(p.get("B") or 0))]


def quitar_viejos(paquetes: list[PaqueteViejo], avisar=lambda _: None) -> tuple[str, int, Path]:
    """Respalda cada paquete (pnputil /export-driver) y, solo si el respaldo salio bien, lo quita
    del DriverStore. Sin /force: si Windows lo esta usando, se niega y se deja."""
    import time
    respaldo = sistema.carpeta_datos() / "Drivers quitados" / time.strftime("%Y-%m-%d %H%M")
    respaldo.mkdir(parents=True, exist_ok=True)
    informe, liberado = [], 0
    for p in paquetes:
        nombre = f"{p.original} {p.version} ({p.proveedor})"
        avisar(f"Respaldando {nombre}…")
        destino = respaldo / Path(p.inf).stem
        destino.mkdir(exist_ok=True)           # pnputil exige que la carpeta ya exista
        codigo, salida = sistema.ejecutar(["pnputil", "/export-driver", p.inf, str(destino)], 600)
        if not any(destino.rglob("*.inf")):
            informe.append(f"{nombre}: no se pudo respaldar, se deja. {salida.strip()[-200:]}")
            continue
        avisar(f"Quitando {nombre}…")
        codigo, salida = sistema.ejecutar(["pnputil", "/delete-driver", p.inf], 600)
        if codigo == 0:
            liberado += p.tamano
            informe.append(f"{nombre}: quitado ({sistema.tamano_legible(p.tamano)}).")
        else:
            informe.append(f"{nombre}: Windows no lo dejó quitar (puede estar en uso), se deja.")
    return "\n".join(informe), liberado, respaldo


def respaldar(destino: Path) -> tuple[bool, str]:
    """Copia todos los drivers que no vienen con Windows a `destino` (se pueden reinstalar)."""
    destino.mkdir(parents=True, exist_ok=True)
    codigo, salida = sistema.ejecutar(["pnputil", "/export-driver", "*", str(destino)], tiempo=1800)
    paquetes = sum(1 for p in destino.rglob("*.inf"))
    if codigo == 0 or paquetes:
        return True, f"Se respaldaron {paquetes} drivers en:\n{destino}"
    return False, salida.strip() or f"pnputil terminó con código {codigo}"


def restaurar(origen: Path) -> tuple[bool, str]:
    """Instala todos los drivers de una carpeta de respaldo."""
    codigo, salida = sistema.ejecutar(
        ["pnputil", "/add-driver", str(origen / "*.inf"), "/subdirs", "/install"], tiempo=3600)
    # 3010 = instalado, falta reiniciar
    ok = codigo in (0, 3010) or "added" in salida.lower() or "agregad" in salida.lower()
    lineas = [l for l in salida.splitlines() if l.strip()]
    resumen = "\n".join(lineas[-6:])
    if codigo == 3010:
        resumen += "\n\nHay que reiniciar la computadora para terminar."
    return ok, resumen
