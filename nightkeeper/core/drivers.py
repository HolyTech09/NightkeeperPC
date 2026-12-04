"""Drivers: lista los instalados, busca e instala actualizaciones y respalda o restaura todos
los drivers.

Dos fuentes, las dos de Microsoft (nada de bases de datos de terceros):
- Windows Update: funciona aunque las actualizaciones automaticas esten en pausa.
- El Catalogo de Microsoft Update por internet, sin el servicio de Windows Update: se busca cada
  dispositivo por su Hardware ID y se ofrece lo que sea de fecha mas nueva que lo instalado.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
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
    version: str = ""
    hwid: str = ""
    hwid_exacto: str = ""       # catalogo: el id completo de esta PC (con SUBSYS, sin REV)
    dispositivo: str = ""       # el dispositivo de esta PC al que le toca
    tiene_version: str = ""     # lo instalado hoy
    tiene_fecha: str = ""
    origen: str = "wu"          # "wu" o "catalogo"


@dataclass
class ResultadoInstalacion:
    instaladas: list[str]
    fallidas: list[str]
    reiniciar: bool
    # del Catalogo: el paquete quedo en el almacen de drivers, pero el dispositivo sigue con el
    # driver de antes (Windows considero que el suyo era igual o mejor)
    solo_en_almacen: list[str] = field(default_factory=list)


class ListaCatalogo(list):
    """Lo que encontro el Catalogo, mas los dispositivos que no se pudieron revisar."""

    def __init__(self, datos=(), sin_revisar: list[str] | None = None):
        super().__init__(datos)
        self.sin_revisar = sin_revisar or []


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


# ---------------------------------------------------------------- lo instalado, por Hardware ID
@dataclass
class Dispositivo:
    nombre: str
    clase: str
    proveedor: str
    version: str
    fecha: str
    inf: str
    ids: list[str]              # hardware IDs (del mas especifico al mas general) + compatibles
    problema: int = 0


def dispositivos() -> list[Dispositivo]:
    """Dispositivos presentes con su driver y todos sus Hardware ID."""
    script = r"""
$drv = @{}
Get-CimInstance Win32_PnPSignedDriver | Where-Object DeviceID | ForEach-Object {
  $f = ''; if ($_.DriverDate) { $f = $_.DriverDate.ToString('yyyy-MM-dd') }
  $drv[$_.DeviceID] = @($_.DriverProviderName, $_.DriverVersion, $f, $_.InfName) }
@(Get-CimInstance Win32_PnPEntity | Where-Object { $_.Present -ne $false -and $_.HardwareID } | ForEach-Object {
  $d = $drv[$_.PNPDeviceID]; if (-not $d) { $d = @('', '', '', '') }
  [pscustomobject]@{ N=[string]$_.Name; C=[string]$_.PNPClass; P=$d[0]; V=$d[1]; F=$d[2]; I=$d[3];
    H=@($_.HardwareID) + @($_.CompatibleID | Where-Object { $_ }); E=[int]$_.ConfigManagerErrorCode }
}) | ConvertTo-Json -Compress -Depth 3
"""
    salida = []
    for d in sistema.powershell_json(script, tiempo=300):
        ids = d.get("H") or []
        if isinstance(ids, str):
            ids = [ids]
        salida.append(Dispositivo(str(d.get("N") or ""), str(d.get("C") or ""), str(d.get("P") or ""),
                                  str(d.get("V") or ""), str(d.get("F") or ""), str(d.get("I") or ""),
                                  [str(i).upper() for i in ids if i], int(d.get("E") or 0)))
    return salida


def version_del_titulo(titulo: str) -> str:
    """«Realtek - AudioProcessingObject - 13.0.6000.1905» o «… Update (1.0.1026.0)»."""
    v = re.findall(r"\d+(?:\.\d+){2,3}", titulo or "")
    return v[-1] if v else ""


def emparejar(a: Actualizacion, lista: list[Dispositivo]) -> None:
    """Llena dispositivo/tiene_version/tiene_fecha de `a` con el dispositivo que tiene su HWID."""
    h = (a.hwid or "").upper()
    if not h:
        return
    for d in lista:
        if h in d.ids:
            a.dispositivo = d.nombre
            a.tiene_version, a.tiene_fecha = d.version, d.fecha
            return


def _clase(c) -> str:
    return str(c or "").lower().replace(" ", "")


def _extensiones() -> dict[str, tuple[str, str]]:
    """Extensiones y componentes de software en el almacen: proveedor|clase -> (version, fecha)
    mas nueva. Windows no las muestra como dispositivo, asi que se comparan por fabricante."""
    try:
        datos = sistema.powershell_json(r"""
@(Get-WindowsDriver -Online | Where-Object { $_.ClassName -in 'Extension','SoftwareComponent' } | ForEach-Object {
  $f = ''; if ($_.Date) { $f = $_.Date.ToString('yyyy-MM-dd') }
  [pscustomobject]@{ P=$_.ProviderName; C=$_.ClassName; V=$_.Version; F=$f } }) | ConvertTo-Json -Compress
""", tiempo=300)
    except Exception:     # noqa: BLE001
        return {}
    mejor: dict[str, tuple[str, str]] = {}
    for d in datos:
        clave = f"{_proveedor(d.get('P'))}|{_clase(d.get('C'))}"
        val = (str(d.get("V") or ""), str(d.get("F") or ""))
        if clave not in mejor or val[1] > mejor[clave][1]:
            mejor[clave] = val
    return mejor


def _proveedor(p) -> str:
    """«Realtek Semiconductor Corp.» y «Realtek» cuentan igual: la primera palabra."""
    return (str(p or "").lower().replace(",", " ").split() or [""])[0]


def buscar_actualizaciones(avisar=lambda _: None) -> list[Actualizacion]:
    """Pregunta a Windows Update por drivers nuevos para este equipo. Tarda de 30 s a 3 min.
    Funciona aunque las actualizaciones automaticas esten en pausa."""
    script = r"""
$s = New-Object -ComObject Microsoft.Update.Session
$s.ClientApplicationID = 'NightkeeperPC'
$b = $s.CreateUpdateSearcher()
$b.Online = $true
$r = $b.Search("IsInstalled=0 and IsHidden=0 and Type='Driver'")
@($r.Updates | ForEach-Object {
  $f = ''; if ($_.DriverVerDate) { $f = ([datetime]$_.DriverVerDate).ToString('yyyy-MM-dd') }
  [pscustomobject]@{ I=$_.Identity.UpdateID; T=$_.Title; Mo=$_.DriverModel; Fa=$_.DriverManufacturer;
    C=$_.DriverClass; F=$f; B=[int64]$_.MaxDownloadSize; H=$_.DriverHardwareID }
}) | ConvertTo-Json -Compress
"""
    avisar("Preguntando a Windows Update… (puede tardar unos minutos)")
    try:
        datos = sistema.powershell_json(script, tiempo=900)
    except sistema.ErrorPowerShell as e:
        raise RuntimeError("Windows Update no respondió. Revisa que tengas internet y que el "
                           "servicio «Windows Update» no esté desactivado, o busca en el «Catálogo "
                           f"de Microsoft», que no lo usa.\n\nDetalle: {e}") from e
    lista = [Actualizacion(id=str(d.get("I")), titulo=str(d.get("T") or ""),
                           modelo=str(d.get("Mo") or ""), fabricante=str(d.get("Fa") or ""),
                           clase=str(d.get("C") or ""), fecha=str(d.get("F") or ""),
                           tamano=int(d.get("B") or 0), hwid=str(d.get("H") or ""),
                           version=version_del_titulo(str(d.get("T") or ""))) for d in datos]
    if lista:
        avisar("Comparando con los drivers que tienes…")
        completar(lista, dispositivos())
    return lista


def completar(lista: list[Actualizacion], disp: list[Dispositivo], ext: dict | None = None) -> None:
    """Pone a cada actualizacion de Windows Update el dispositivo y lo que tiene instalado."""
    for a in lista:
        emparejar(a, disp)
        if _clase(a.clase) == "extension":
            # una extension se suma al driver del dispositivo: la version de ese driver no es
            # la de la extension (el monitor LG tiene el generico de Microsoft de 2006)
            a.tiene_version = a.tiene_fecha = ""
        if not a.tiene_version and _clase(a.clase) in ("extension", "softwarecomponent"):
            if ext is None:
                ext = _extensiones()
            v = ext.get(f"{_proveedor(a.fabricante)}|{_clase(a.clase)}")
            if v:
                a.tiene_version, a.tiene_fecha = v
        if not a.dispositivo:
            a.dispositivo = a.modelo or a.titulo


# ---------------------------------------------------------------- Catalogo de Microsoft Update
# Clases que vale la pena buscar aunque hoy tengan el driver generico de Microsoft.
CLASES_GENERICAS = {"display", "net", "media", "bluetooth", "camera", "image"}
BUSES = ("PCI\\", "USB\\", "HDAUDIO\\", "ACPI\\")


def clave_busqueda(ids: list[str]) -> str:
    """El Hardware ID que se busca en el catalogo: bus\\VEN&DEV sin SUBSYS ni REV (asi trae todas
    las versiones; al instalar se revisa el .inf con inf_acepta)."""
    for h in ids:
        m = re.match(r"^(PCI\\VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4}|USB\\VID_[0-9A-F]{4}&PID_[0-9A-F]{4}|"
                     r"HDAUDIO\\FUNC_\d+&VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4}|ACPI\\(?:VEN_[A-Z0-9]{4}&DEV_[A-Z0-9]{4}|[A-Z0-9]{7,8}))",
                     h, re.I)
        if m:
            return m.group(1).upper()
    return ""


def id_exacto(ids: list[str]) -> str:
    """El Hardware ID mas especifico de este equipo (con SUBSYS si lo tiene), sin REV."""
    return re.sub(r"&REV_[0-9A-F]+.*$", "", ids[0], flags=re.I).upper() if ids else ""


def inf_acepta(textos: list[str], exacto: str, clave: str) -> bool:
    """¿El paquete (texto de sus .inf) sirve para este equipo? Si nombra el id exacto (con
    SUBSYS), si. Si nombra el chip solo con SUBSYS de otros equipos, es de otro fabricante
    (Dell, HP, Lenovo…): no. Si solo trae el id generico del chip, si."""
    texto = "\n".join(textos).lower()
    if exacto and exacto.lower() in texto:
        return True
    chip = clave.split("\\", 1)[-1].lower()          # ven_10ec&dev_8168
    if not chip:
        return False
    generico = de_otro = False
    for m in re.finditer(re.escape(chip), texto):
        if texto.startswith("&subsys_", m.end()):
            de_otro = True
        else:
            generico = True
    return generico and not de_otro


def _textos_inf(carpeta: Path) -> list[str]:
    textos = []
    for inf in carpeta.rglob("*.inf"):
        try:
            datos = inf.read_bytes()
        except OSError:
            continue
        textos.append(datos.decode("utf-16", "ignore") if datos[:2] in (b"\xff\xfe", b"\xfe\xff")
                      else datos.decode("latin-1", "ignore"))
    return textos


def candidatos(lista: list[Dispositivo]) -> list[Dispositivo]:
    """Dispositivos que se buscan en el catalogo: los de drivers de fabricante, los que tienen
    problema y los de video, red, sonido, Bluetooth y camara aunque usen el generico."""
    salida, vistos = [], set()
    for d in lista:
        if not d.ids or not d.ids[0].startswith(BUSES):
            continue
        tercero = d.proveedor and not d.proveedor.lower().startswith("microsoft")
        if not (tercero or d.problema or _clase(d.clase) in CLASES_GENERICAS):
            continue
        clave = clave_busqueda(d.ids)
        if clave and clave not in vistos:
            vistos.add(clave)
            salida.append(d)
    return salida


def _producto_ok(productos: str) -> bool:
    p = productos.lower()
    return "windows 10" in p or "windows 11" in p or "windows - client" in p


def _version_paquete(p) -> str:
    return p.version if p.version and p.version.lower() != "n/a" else version_del_titulo(p.titulo)


def mejor_del_catalogo(d: Dispositivo, paquetes: list, exactos=frozenset()) -> Actualizacion | None:
    """El paquete del catalogo mas nuevo (por fecha) para Windows 10/11, solo si es mas nuevo
    que lo instalado. Se compara por fecha: un fabricante numera distinto en cada canal (Realtek
    da 1168.x en su pagina y 10.x en Windows Update), asi que la version no es comparable.
    `exactos`: ids de los paquetes que salieron al buscar el id con SUBSYS (hechos para este
    modelo); si hay alguno, se elige solo entre ellos."""
    utiles = [p for p in paquetes if _producto_ok(p.productos) and p.fecha]
    propios = [p for p in utiles if p.id in exactos]
    if propios:
        utiles = propios
    if not utiles:
        return None
    p = max(utiles, key=lambda p: (p.fecha, _version(_version_paquete(p))))
    version = _version_paquete(p)
    if d.fecha and p.fecha <= d.fecha:
        return None
    if d.version and version and _version(version) == _version(d.version):
        return None
    return Actualizacion(id=p.id, titulo=p.titulo, clase=p.clase.replace("Drivers (", "").rstrip(")"),
                         fecha=p.fecha, tamano=p.tamano, version=version,
                         hwid=clave_busqueda(d.ids), hwid_exacto=id_exacto(d.ids), dispositivo=d.nombre,
                         tiene_version=d.version, tiene_fecha=d.fecha, origen="catalogo")


def buscar_en_catalogo(avisar=lambda _: None) -> list[Actualizacion]:
    """Busca cada dispositivo en el Catalogo de Microsoft Update por internet. No usa el servicio
    de Windows Update."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from . import kit_red
    avisar("Leyendo los dispositivos de esta PC…")
    lista = candidatos(dispositivos())
    cuenta, candado, errores, fallaron = [0], threading.Lock(), [], []

    def buscar(texto: str):
        try:
            return kit_red.buscar(texto)
        except Exception as e:     # noqa: BLE001
            if not es_pasajero(e):
                raise
            time.sleep(3)                  # el catalogo tardo o dio 5xx: un reintento
            return kit_red.buscar(texto)

    def uno(d: Dispositivo):
        try:
            # el catalogo devuelve 25 resultados por busqueda: se busca tambien el id completo
            # (con SUBSYS), que trae los paquetes hechos para este modelo de tarjeta o placa
            clave = clave_busqueda(d.ids)
            paquetes = buscar(clave)
            exacto, exactos = id_exacto(d.ids), set()
            if exacto != clave and "SUBSYS_" in exacto:
                vistos = {p.id for p in paquetes}
                de_exacto = buscar(exacto)
                exactos = {p.id for p in de_exacto}
                paquetes += [p for p in de_exacto if p.id not in vistos]
            r = mejor_del_catalogo(d, paquetes, exactos)
        except Exception as e:     # noqa: BLE001 - sin red o el catalogo no respondio
            with candado:
                errores.append(str(e))
                fallaron.append(d.nombre or clave_busqueda(d.ids))
            r = None
        with candado:
            cuenta[0] += 1
            avisar(f"Catálogo de Microsoft: {d.nombre} ({cuenta[0]} de {len(lista)})")
        return r

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(uno, lista))
    if lista and len(errores) == len(lista):
        raise RuntimeError("No se pudo entrar al Catálogo de Microsoft Update. ¿Hay internet?"
                           f"\n\nDetalle: {errores[0][:300]}")
    return ListaCatalogo([a for a in res if a], sorted(fallaron, key=str.lower))


def es_pasajero(e: BaseException) -> bool:
    """Errores que vale la pena reintentar: tiempo agotado o el servidor ocupado (5xx)."""
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500
    if isinstance(e, urllib.error.URLError):
        return isinstance(e.reason, TimeoutError)
    return isinstance(e, TimeoutError)


def driver_cambio(a: Actualizacion, lista: list[Dispositivo]) -> bool | None:
    """Despues de instalar: ¿el dispositivo ya usa otro driver? None si no se puede saber
    (no se encontro el dispositivo o antes no tenia version que comparar)."""
    if not (a.tiene_version or a.tiene_fecha):
        return None
    ids = {x.upper() for x in (a.hwid_exacto, a.hwid) if x}
    exacto = (a.hwid_exacto or "").upper()
    suyos = [d for d in lista if exacto and exacto in d.ids] or [d for d in lista if ids & set(d.ids)]
    if not suyos:
        return None
    return any((d.version, d.fecha) != (a.tiene_version, a.tiene_fecha) for d in suyos)


def instalar_de_catalogo(a: Actualizacion, avisar=lambda _: None) -> tuple[bool, str]:
    """Baja el .cab del catalogo, revisa que su .inf sirva para este equipo (inf_acepta) y lo
    instala con pnputil (Windows solo lo pone si es mejor que el que tiene)."""
    import shutil
    import tempfile
    from . import kit_red
    trabajo = Path(tempfile.mkdtemp(prefix="nk_drv_"))
    try:
        avisar(f"Bajando {a.titulo}…")
        urls = kit_red.enlaces(kit_red.Paquete(a.id, a.titulo, "", a.clase, a.fecha, a.version, a.tamano))
        if not urls:
            return False, ("el Catálogo no dio un enlace de descarga de Microsoft para este paquete; "
                           "vuelve a intentar más tarde")
        cab = trabajo / "paquete.cab"
        # si el paquete es de un solo archivo, el catalogo da su tamaño exacto
        kit_red.descargar(urls[0], cab, a.tamano if len(urls) == 1 else 0)
        carpeta = trabajo / "x"
        carpeta.mkdir()
        kit_red.expandir(cab, carpeta)
        if not inf_acepta(_textos_inf(carpeta), a.hwid_exacto, a.hwid):
            return False, "el paquete no es para este equipo (puede ser de otro fabricante); no se instaló"
        avisar(f"Instalando {a.titulo}…")
        codigo, salida = sistema.ejecutar(
            ["pnputil", "/add-driver", str(carpeta / "*.inf"), "/subdirs", "/install"], 1800)
        if codigo == 3010:
            return True, "reiniciar"
        if codigo == 0:
            avisar("Revisando que el dispositivo use el driver nuevo…")
            try:
                cambio = driver_cambio(a, dispositivos())
            except Exception:     # noqa: BLE001
                cambio = None
            return True, "almacen" if cambio is False else ""
        return False, ([l for l in salida.splitlines() if l.strip()] or [f"código {codigo}"])[-1]
    except Exception as e:     # noqa: BLE001
        return False, str(e)[:200]
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)


def instalar(lista: list[Actualizacion], avisar=lambda _: None) -> ResultadoInstalacion:
    """Instala lo marcado de las dos fuentes."""
    wu = [a for a in lista if a.origen == "wu"]
    if wu:
        avisar(f"Descargando e instalando {len(wu)} drivers de Windows Update…")
    r = instalar_actualizaciones([a.id for a in wu]) if wu else ResultadoInstalacion([], [], False)
    for a in lista:
        if a.origen != "catalogo":
            continue
        ok, nota = instalar_de_catalogo(a, avisar)
        if ok and nota == "almacen":
            r.solo_en_almacen.append(a.titulo)
        elif ok:
            r.instaladas.append(a.titulo)
            r.reiniciar = r.reiniciar or nota == "reiniciar"
        else:
            r.fallidas.append(f"{a.titulo}: {nota}")
    return r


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
    respaldo = sistema.carpeta_respaldos_pesados() / "Drivers quitados" / time.strftime("%Y-%m-%d %H%M")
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
    antes = sum(1 for p in destino.rglob("*.inf"))      # de un respaldo anterior en la misma carpeta
    codigo, salida = sistema.ejecutar(["pnputil", "/export-driver", "*", str(destino)], tiempo=1800)
    paquetes = sum(1 for p in destino.rglob("*.inf"))
    if codigo == 0 or paquetes > antes:
        return True, f"Se respaldaron {paquetes} drivers en:\n{destino}"
    return False, salida.strip() or f"pnputil terminó con código {codigo}"


def paquetes_agregados(salida: str) -> int | None:
    """El numero del resumen de pnputil («Added driver packages: 3»); None si no viene."""
    m = re.search(r"(?:added driver packages|driver packages added|paquetes de controladores? agregados"
                  r"|paquetes agregados)\s*:\s*(\d+)", salida or "", re.I)
    return int(m.group(1)) if m else None


def restaurar(origen: Path) -> tuple[bool, str]:
    """Instala todos los drivers de una carpeta de respaldo."""
    codigo, salida = sistema.ejecutar(
        ["pnputil", "/add-driver", str(origen / "*.inf"), "/subdirs", "/install"], tiempo=3600)
    agregados = paquetes_agregados(salida)
    # sin el numero en la salida, manda el codigo (3010 = instalado, falta reiniciar)
    ok = agregados > 0 if agregados is not None else codigo in (0, 3010)
    lineas = [l for l in salida.splitlines() if l.strip()]
    resumen = "\n".join(lineas[-6:])
    if codigo == 3010:
        resumen += "\n\nHay que reiniciar la computadora para terminar."
    return ok, resumen
