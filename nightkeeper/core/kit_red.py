"""Kit de drivers de red para PCs sin internet.

Problema: en una PC recien formateada lo que suele faltar es justo la red (Wi-Fi o Ethernet), y
sin red no hay Windows Update para traer lo demas. Windows ya trae video generico, discos y USB.

Solucion: en una PC CON internet se arma una carpeta (en una USB) con los drivers de red de los
chips mas comunes, bajados del Catalogo de Microsoft Update (la misma fuente que Windows Update;
no se redistribuye nada desde este proyecto). En la PC SIN internet se agregan al almacen de
drivers y Windows los usa solo para los dispositivos que no tienen driver: lo que ya funciona no
se toca.

Cada paquete se verifica: su .inf debe nombrar el chip que se busco. Si no, se descarta.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import sistema

CATALOGO = "https://www.catalog.update.microsoft.com"
CARPETA = "Drivers de red"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NightkeeperPC"}

# Chips de red mas comunes en PCs de 2010 a hoy. Un id que no exista solo no da resultados.
CHIPS = {
    # Wi-Fi Intel
    "PCI\\VEN_8086&DEV_2723": "Intel Wi-Fi 6 AX200", "PCI\\VEN_8086&DEV_2725": "Intel Wi-Fi 6E AX210",
    "PCI\\VEN_8086&DEV_272B": "Intel Wi-Fi 7 BE200", "PCI\\VEN_8086&DEV_51F0": "Intel AX211 (12.ª gen)",
    "PCI\\VEN_8086&DEV_7AF0": "Intel AX211 (13.ª gen)", "PCI\\VEN_8086&DEV_A0F0": "Intel AX201 (11.ª gen)",
    "PCI\\VEN_8086&DEV_02F0": "Intel AX201 (10.ª gen)", "PCI\\VEN_8086&DEV_06F0": "Intel AX201 (10.ª gen H)",
    "PCI\\VEN_8086&DEV_34F0": "Intel 9560/AX201 (Ice Lake)", "PCI\\VEN_8086&DEV_9DF0": "Intel 9560",
    "PCI\\VEN_8086&DEV_A370": "Intel 9560 (CNVi)", "PCI\\VEN_8086&DEV_2526": "Intel 9260",
    "PCI\\VEN_8086&DEV_24FD": "Intel 8265", "PCI\\VEN_8086&DEV_24F3": "Intel 8260",
    "PCI\\VEN_8086&DEV_24FB": "Intel 3168", "PCI\\VEN_8086&DEV_3165": "Intel 3165",
    "PCI\\VEN_8086&DEV_095A": "Intel 7265", "PCI\\VEN_8086&DEV_08B1": "Intel 7260",
    # Wi-Fi Realtek
    "PCI\\VEN_10EC&DEV_C822": "Realtek RTL8822CE", "PCI\\VEN_10EC&DEV_B822": "Realtek RTL8822BE",
    "PCI\\VEN_10EC&DEV_C821": "Realtek RTL8821CE", "PCI\\VEN_10EC&DEV_D723": "Realtek RTL8723DE",
    "PCI\\VEN_10EC&DEV_B723": "Realtek RTL8723BE", "PCI\\VEN_10EC&DEV_8852": "Realtek RTL8852AE",
    "PCI\\VEN_10EC&DEV_B852": "Realtek RTL8852BE", "PCI\\VEN_10EC&DEV_C852": "Realtek RTL8852CE",
    "PCI\\VEN_10EC&DEV_8179": "Realtek RTL8188EE", "PCI\\VEN_10EC&DEV_818B": "Realtek RTL8192EE",
    # Wi-Fi MediaTek / Qualcomm / Broadcom
    "PCI\\VEN_14C3&DEV_7961": "MediaTek MT7921", "PCI\\VEN_14C3&DEV_0608": "MediaTek RZ608",
    "PCI\\VEN_14C3&DEV_0616": "MediaTek RZ616", "PCI\\VEN_14C3&DEV_7922": "MediaTek MT7922",
    "PCI\\VEN_168C&DEV_003E": "Qualcomm QCA6174", "PCI\\VEN_168C&DEV_0042": "Qualcomm QCA9377",
    "PCI\\VEN_168C&DEV_0036": "Qualcomm Atheros AR9462", "PCI\\VEN_168C&DEV_0032": "Qualcomm Atheros AR9485",
    "PCI\\VEN_17CB&DEV_1103": "Qualcomm FastConnect 6900", "PCI\\VEN_14E4&DEV_43A0": "Broadcom BCM4360",
    "PCI\\VEN_14E4&DEV_43B1": "Broadcom BCM4352",
    # Ethernet
    "PCI\\VEN_10EC&DEV_8168": "Realtek RTL8111/8168 Gigabit", "PCI\\VEN_10EC&DEV_8136": "Realtek RTL810x Fast Ethernet",
    "PCI\\VEN_10EC&DEV_8125": "Realtek RTL8125 2.5G", "PCI\\VEN_8086&DEV_15BC": "Intel I219-V",
    "PCI\\VEN_8086&DEV_15B8": "Intel I219-V (2)", "PCI\\VEN_8086&DEV_0D4F": "Intel I219-V (10.ª gen)",
    "PCI\\VEN_8086&DEV_15FA": "Intel I219-V (11.ª gen)", "PCI\\VEN_8086&DEV_1A1F": "Intel I219-V (12.ª gen)",
    "PCI\\VEN_8086&DEV_15F3": "Intel I225-V 2.5G", "PCI\\VEN_8086&DEV_125C": "Intel I226-V 2.5G",
    "PCI\\VEN_8086&DEV_1539": "Intel I211", "PCI\\VEN_8086&DEV_1533": "Intel I210",
    "PCI\\VEN_8086&DEV_153B": "Intel I217-V", "PCI\\VEN_8086&DEV_1503": "Intel 82579V",
    "PCI\\VEN_1969&DEV_E0B1": "Killer E2200", "PCI\\VEN_1969&DEV_1091": "Qualcomm Atheros AR8161",
    "PCI\\VEN_1969&DEV_10A1": "Qualcomm Atheros AR8171", "PCI\\VEN_1969&DEV_1083": "Qualcomm Atheros AR8151",
    # Adaptadores USB
    "USB\\VID_0BDA&PID_B812": "Realtek RTL88x2BU (USB Wi-Fi)", "USB\\VID_0BDA&PID_C811": "Realtek RTL8811CU (USB Wi-Fi)",
    "USB\\VID_0BDA&PID_8179": "Realtek RTL8188EU (USB Wi-Fi)", "USB\\VID_0BDA&PID_F179": "Realtek RTL8188FU (USB Wi-Fi)",
    "USB\\VID_0E8D&PID_7961": "MediaTek MT7921AU (USB Wi-Fi)", "USB\\VID_0BDA&PID_8153": "Realtek RTL8153 (USB Ethernet)",
}


@dataclass
class Paquete:
    id: str                 # id de la actualizacion en el catalogo
    titulo: str
    productos: str
    clase: str
    fecha: str              # aaaa-mm-dd
    version: str
    tamano: int
    chips: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- catalogo
def _get(url: str, datos: bytes | None = None, tiempo: int = 60) -> str:
    r = urllib.request.Request(url, data=datos, headers=UA)
    with urllib.request.urlopen(r, timeout=tiempo) as f:
        return f.read().decode("utf-8", "replace")


def _fecha(t: str) -> str:
    try:
        return time.strftime("%Y-%m-%d", time.strptime(t.strip(), "%m/%d/%Y"))
    except ValueError:
        return ""


def parsear_busqueda(texto: str) -> list[Paquete]:
    salida = []
    for g in dict.fromkeys(re.findall(r'<tr id="([0-9a-f-]{36})_R\d+"', texto)):
        c = {}
        for k in range(1, 7):
            m = re.search(rf'id="{g}_C{k}_R\d+">(.*?)</td>', texto, re.S)
            c[k] = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split()) if m else ""
        bytes_ = re.findall(r"\d{4,}", c[6])
        salida.append(Paquete(g, c[1], c[2], c[3], _fecha(c[4]), c[5], int(bytes_[-1]) if bytes_ else 0))
    return salida


def buscar(chip: str) -> list[Paquete]:
    return parsear_busqueda(_get(f"{CATALOGO}/Search.aspx?q=" + urllib.parse.quote(chip)))


def _version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def elegir(paquetes: list[Paquete]) -> Paquete | None:
    """El mas nuevo de red que sirva en Windows 10 (que tambien instala en 11). Si no hay de
    Windows 10, el mas nuevo de red."""
    red = [p for p in paquetes if "network" in p.clase.lower()]
    w10 = [p for p in red if "windows 10" in p.productos.lower()]
    lista = w10 or red
    return max(lista, key=lambda p: (_version(p.version), p.fecha)) if lista else None


# Servidores de descarga del catalogo. Un enlace a otro lado no se baja.
HOSTS_DESCARGA = ("download.windowsupdate.com", "delivery.mp.microsoft.com", "download.microsoft.com")
TOPE_DESCARGA = 2 * 1024 ** 3          # si el catalogo no dice el tamaño, nunca mas de 2 GB


class DescargaMala(RuntimeError):
    pass


def url_permitida(url: str) -> bool:
    """Solo https y solo servidores de descarga de Microsoft."""
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS_DESCARGA)


def enlaces(p: Paquete) -> list[str]:
    """Enlaces de descarga del paquete, siempre por https y solo de servidores de Microsoft."""
    datos = urllib.parse.urlencode({"updateIDs": json.dumps(
        [{"size": 0, "languages": "", "uidInfo": p.id, "updateID": p.id}])}).encode()
    urls = re.findall(r"\.url = '(https?://[^']+)'", _get(f"{CATALOGO}/DownloadDialog.aspx", datos))
    urls = [re.sub(r"(?i)^http://", "https://", u) for u in urls]
    return [u for u in dict.fromkeys(urls) if url_permitida(u)]


def descargar(url: str, destino: Path, tamano: int = 0, tiempo: int = 900) -> None:
    """Baja `url` a `destino` revisando el servidor y el tamaño. `tamano`: lo que dice el
    catalogo (0 = no se sabe). Si algo no cuadra borra lo bajado y lanza DescargaMala."""
    if not url_permitida(url):
        raise DescargaMala(f"el enlace no es de un servidor de Microsoft: {url[:120]}")
    tope = tamano + 1024 ** 2 if tamano > 0 else TOPE_DESCARGA
    total = 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=tiempo) as r:
            if not url_permitida(r.geturl()):          # redirigio a otro lado
                raise DescargaMala(f"la descarga se fue a otro servidor: {r.geturl()[:120]}")
            esperado = int(r.headers.get("Content-Length") or 0)
            if esperado > tope:
                raise DescargaMala("el archivo es más grande de lo que dice el catálogo")
            with open(destino, "wb") as f:
                while bloque := r.read(1024 * 1024):
                    total += len(bloque)
                    if total > tope:
                        raise DescargaMala("el archivo es más grande de lo que dice el catálogo")
                    f.write(bloque)
        if esperado and total != esperado:
            raise DescargaMala("la descarga quedó incompleta")
    except BaseException:
        Path(destino).unlink(missing_ok=True)
        raise


def expandir(cab: Path, carpeta: Path) -> None:
    """Abre un .cab con expand (viene con Windows). Lanza DescargaMala si no se pudo abrir."""
    codigo, salida = sistema.ejecutar(["expand", "-F:*", str(cab), str(carpeta)], 900)
    if codigo != 0 or not any(carpeta.rglob("*.inf")):
        detalle = ([l for l in salida.splitlines() if l.strip()] or [f"código {codigo}"])[-1]
        raise DescargaMala(f"el paquete bajado está dañado o no trae drivers ({detalle[:120]})")


# ---------------------------------------------------------------- armar el kit
def chips_de_esta_pc() -> dict[str, str]:
    """Hardware ID (bus\\VEN&DEV o VID&PID) de las tarjetas de red de esta PC."""
    try:
        datos = sistema.powershell_json(
            "@(Get-PnpDevice -Class Net -PresentOnly | Where-Object { $_.InstanceId -match '^(PCI|USB)\\\\' } | "
            "ForEach-Object { [pscustomobject]@{N=$_.FriendlyName; I=$_.InstanceId} }) | ConvertTo-Json -Compress", 60)
    except Exception:     # noqa: BLE001
        return {}
    salida = {}
    for d in datos:
        m = re.match(r"^(PCI\\VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4}|USB\\VID_[0-9A-F]{4}&PID_[0-9A-F]{4})",
                     d.get("I") or "", re.I)
        if m:
            salida[m.group(1).upper()] = d.get("N") or m.group(1)
    return salida


def _inf_nombra(carpeta: Path, chip: str) -> bool:
    clave = chip.split("\\", 1)[1].lower()           # VEN_10EC&DEV_8168
    for inf in carpeta.rglob("*.inf"):
        try:
            datos = inf.read_bytes()
        except OSError:
            continue
        texto = (datos.decode("utf-16", "ignore") if datos[:2] in (b"\xff\xfe", b"\xfe\xff")
                 else datos.decode("latin-1", "ignore")).lower()
        if clave in texto:
            return True
    return False


def _abrir(cab: Path) -> Path:
    """Extrae un .cab a una carpeta temporal (expand viene con Windows)."""
    import tempfile
    destino = Path(tempfile.mkdtemp(prefix="nk_kit_"))
    try:
        expandir(cab, destino)
    except BaseException:
        shutil.rmtree(destino, ignore_errors=True)
        raise
    return destino


def armar(destino: Path, avisar=lambda _: None, chips: dict[str, str] | None = None) -> dict:
    """Arma `destino`/Drivers de red. Devuelve el manifiesto (tambien queda en kit.json)."""
    chips = dict(chips if chips is not None else CHIPS)
    propios = chips_de_esta_pc()
    chips.update({k: f"{v} (esta PC)" for k, v in propios.items()})
    raiz = destino / CARPETA
    raiz.mkdir(parents=True, exist_ok=True)
    manifiesto = {"creado": time.strftime("%Y-%m-%dT%H:%M:%S"), "paquetes": [], "sin_driver": [],
                  "descartados": []}
    por_url: dict[str, dict] = {}
    for n, (chip, nombre) in enumerate(chips.items(), 1):
        avisar(f"Buscando {nombre} ({n} de {len(chips)})…")
        try:
            p = elegir(buscar(chip))
        except Exception as e:     # noqa: BLE001
            manifiesto["sin_driver"].append({"chip": chip, "nombre": nombre, "error": str(e)[:200]})
            continue
        if p is None:
            manifiesto["sin_driver"].append({"chip": chip, "nombre": nombre})
            continue
        try:
            url = enlaces(p)[0]
        except Exception:     # noqa: BLE001
            manifiesto["sin_driver"].append({"chip": chip, "nombre": nombre, "error": "sin enlace"})
            continue
        if url in por_url:                     # el mismo paquete sirve para varios chips
            por_url[url]["chips"].append(chip)
            continue
        # se guarda el .cab tal cual (comprimido ocupa ~4 veces menos) y se abre al instalar
        cab = raiz / (re.sub(r'[<>:"/\\|?*,]', "_", f"{p.titulo} {p.id[:8]}")[:90] + ".cab")
        if not cab.exists():                     # ya bajado en un kit anterior: se reusa
            avisar(f"Descargando {p.titulo} ({sistema.tamano_legible(p.tamano)})…")
            parcial = cab.with_suffix(".parcial")
            try:
                descargar(url, parcial, p.tamano, 600)
            except Exception as e:     # noqa: BLE001
                manifiesto["sin_driver"].append({"chip": chip, "nombre": nombre, "error": str(e)[:200]})
                continue
            parcial.replace(cab)
        try:
            prueba = _abrir(cab)
        except DescargaMala as e:
            cab.unlink(missing_ok=True)
            manifiesto["descartados"].append({"chip": chip, "nombre": nombre, "titulo": p.titulo,
                                              "error": str(e)[:200]})
            continue
        bueno = _inf_nombra(prueba, chip)
        shutil.rmtree(prueba, ignore_errors=True)
        if not bueno:
            cab.unlink(missing_ok=True)
            manifiesto["descartados"].append({"chip": chip, "nombre": nombre, "titulo": p.titulo})
            continue
        entrada = {"chips": [chip], "nombres": [nombre], "titulo": p.titulo, "version": p.version,
                   "fecha": p.fecha, "archivo": cab.name, "catalogo": p.id}
        por_url[url] = entrada
        manifiesto["paquetes"].append(entrada)
    for e in manifiesto["paquetes"]:            # nombres de los chips que comparten paquete
        e["nombres"] = [chips.get(c, c) for c in e["chips"]]
    (raiz / "kit.json").write_text(json.dumps(manifiesto, indent=1, ensure_ascii=False), encoding="utf-8")
    (raiz / "LEEME.txt").write_text(
        "Drivers de red para instalar sin internet (descargados del Catálogo de Microsoft Update).\n\n"
        "- Con NightkeeperPC: Drivers > Más > Drivers de red en USB > Instalar en esta PC, o deja esta carpeta junto a\n"
        "  «Instalar NightkeeperPC.exe» y se instala junto con el programa.\n"
        "- Sin NightkeeperPC, en una consola de administrador, por cada .cab:\n"
        "      expand -F:* \"<archivo>.cab\" C:\\kit\n"
        "      pnputil /add-driver C:\\kit\\*.inf /subdirs /install\n", encoding="utf-8")
    return manifiesto


def tamano(carpeta: Path) -> int:
    return sum(f.stat().st_size for f in carpeta.rglob("*") if f.is_file())


# ---------------------------------------------------------------- instalar sin internet
def sin_driver() -> list[str]:
    """Dispositivos de red (o desconocidos) sin driver: lo que el kit puede arreglar."""
    try:
        datos = sistema.powershell_json(
            "@(Get-CimInstance Win32_PnPEntity | Where-Object { $_.ConfigManagerErrorCode -in 1,10,18,28 -and "
            "($_.PNPClass -in 'Net','' -or -not $_.PNPClass) -and $_.PNPDeviceID -match '^(PCI|USB)' } | "
            "ForEach-Object { [string]$_.Name + ' | ' + $_.PNPDeviceID }) | ConvertTo-Json -Compress", 120)
    except Exception:     # noqa: BLE001
        return []
    return [str(d) for d in datos]


def instalar(carpeta: Path, avisar=lambda _: None) -> str:
    """Agrega los drivers al almacen y pide a Windows volver a buscar dispositivos: los que no
    tienen driver toman el del kit; los que ya funcionan se quedan como estan."""
    if (carpeta / CARPETA).is_dir():
        carpeta = carpeta / CARPETA
    antes = sin_driver()
    import tempfile
    trabajo = Path(tempfile.mkdtemp(prefix="nk_kit_"))
    cabs = sorted(carpeta.glob("*.cab"))
    danados = []
    for n, cab in enumerate(cabs, 1):
        avisar(f"Abriendo {cab.stem} ({n} de {len(cabs)})…")
        (trabajo / cab.stem).mkdir()
        try:
            expandir(cab, trabajo / cab.stem)
        except DescargaMala:
            danados.append(cab.name)
            shutil.rmtree(trabajo / cab.stem, ignore_errors=True)
    avisar("Agregando los drivers del kit…")
    codigo, salida = sistema.ejecutar(["pnputil", "/add-driver", str(trabajo / "*.inf"), "/subdirs"], 1800)
    agregados = len(re.findall(r"oem\d+\.inf", salida, re.I))
    avisar("Buscando dispositivos sin driver…")
    c2, _ = sistema.ejecutar(["pnputil", "/scan-devices"], 300)
    if c2 != 0:          # Windows 10 anterior a 2004 no tiene /scan-devices
        sistema.ejecutar(["pnputil", "/add-driver", str(trabajo / "*.inf"), "/subdirs", "/install"], 1800)
    time.sleep(5)
    shutil.rmtree(trabajo, ignore_errors=True)
    despues = sin_driver()
    lineas = [f"Drivers agregados a Windows: {agregados}."]
    if danados:
        lineas.append("No se pudieron abrir (hay que volver a armar el kit):\n"
                      + "\n".join(f"  • {d}" for d in danados))
    arreglados = [d for d in antes if d not in despues]
    if arreglados:
        lineas.append("Ya tienen driver:\n" + "\n".join(f"  • {d.split(' | ')[0]}" for d in arreglados))
    if despues:
        lineas.append("Siguen sin driver (el kit no trae el suyo):\n"
                      + "\n".join(f"  • {d}" for d in despues))
    elif not antes:
        lineas.append("Ningún dispositivo de red sin driver. No se cambió nada.")
    return "\n\n".join(lineas)
