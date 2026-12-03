"""Drivers: lista los instalados, busca e instala actualizaciones de Windows Update (la fuente
oficial; nada de bases de datos de terceros) y respalda o restaura todos los drivers."""
from __future__ import annotations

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
