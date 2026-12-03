"""Reparaciones rapidas (sonido, internet, DLL de juegos), salud de discos y extensiones de navegadores."""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import winreg
from dataclasses import dataclass
from pathlib import Path

from . import sistema


# ---------------------------------------------------------------- sonido e internet
def arreglar_sonido() -> str:
    """Reinicia los servicios de audio de Windows (lo que arregla la mayoria de «no se oye nada»)."""
    sistema.powershell("Restart-Service AudioEndpointBuilder -Force -ErrorAction Stop; "
                       "Start-Service Audiosrv -ErrorAction SilentlyContinue", tiempo=120)
    return ("Se reiniciaron los servicios de audio de Windows.\n"
            "Si sigue sin sonar: revisa que la salida correcta esté elegida (icono de volumen junto "
            "al reloj) y desconecta y vuelve a conectar los audífonos o bocinas.")


def arreglar_internet(avisar=lambda _: None) -> str:
    """Vacia la cache DNS y restablece Winsock y TCP/IP (lo mismo que recomienda Microsoft)."""
    pasos = [("Vaciando la caché de nombres (DNS)…", ["ipconfig", "/flushdns"], "Caché DNS vaciada"),
             ("Restableciendo Winsock…", ["netsh", "winsock", "reset"], "Winsock restablecido"),
             ("Restableciendo TCP/IP…", ["netsh", "int", "ip", "reset"], "TCP/IP restablecido")]
    informe = []
    for aviso, cmd, ok in pasos:
        avisar(aviso)
        codigo, _ = sistema.ejecutar(cmd, 120)
        informe.append(ok + "." if codigo == 0 else f"{ok}: falló (código {codigo}).")
    informe.append("\nReinicia la computadora para terminar. Si después sigue sin internet, reinicia "
                   "también el módem o router.")
    return "\n".join(informe)


# ---------------------------------------------------------------- DLL de juegos
@dataclass
class Componente:
    id_winget: str
    nombre: str
    instalado: bool

    @property
    def tamano(self) -> int:
        return 0


def _nombres_instalados() -> list[str]:
    nombres = []
    for colmena, ruta in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE,
                           r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall")):
        try:
            with winreg.OpenKey(colmena, ruta, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as s:
                            nombres.append(str(winreg.QueryValueEx(s, "DisplayName")[0]).lower())
                    except OSError:
                        continue
        except OSError:
            continue
    return nombres


def _vc(nombres: list[str], anio: str, arq: str) -> bool:
    """¿Esta el Visual C++ de ese año y arquitectura? 2015+ cuenta para 2015, 2017, 2019 y 2022."""
    for n in nombres:
        if "visual c++" not in n or arq not in n:
            continue
        if anio == "2015+":
            if any(a in n for a in ("2015", "2017", "2019", "2022", "v14")):
                return True
        elif anio in n:
            return True
    return False


def componentes_juegos() -> list[Componente]:
    """Visual C++ (2005 a 2022, 32 y 64 bits) y DirectX 9, lo que piden la mayoria de los juegos."""
    nombres = _nombres_instalados()
    salida = []
    for anio in ("2015+", "2013", "2012", "2010", "2008", "2005"):
        for arq in ("x64", "x86"):
            texto = "2015 a 2022" if anio == "2015+" else anio
            salida.append(Componente(f"Microsoft.VCRedist.{anio}.{arq}",
                                     f"Visual C++ {texto} ({'64' if arq == 'x64' else '32'} bits)",
                                     _vc(nombres, anio, arq)))
    windir = os.environ.get("WINDIR", r"C:\Windows")
    dx = all(os.path.exists(os.path.join(windir, d, "d3dx9_43.dll")) for d in ("System32", "SysWOW64"))
    salida.append(Componente("Microsoft.DirectX", "DirectX 9 (d3dx9, xinput, xaudio de juegos viejos)", dx))
    return salida


def instalar_componentes(ids: list[str], avisar=lambda _: None) -> str:
    if not shutil.which("winget"):
        return "Esta PC no tiene winget (el instalador de Windows). Actualiza «Instalador de aplicación» desde la Tienda."
    informe = []
    for i, ident in enumerate(ids, 1):
        avisar(f"Instalando {i} de {len(ids)}: {ident}…")
        codigo, salida = sistema.ejecutar(
            ["winget", "install", "--id", ident, "-e", "--silent", "--accept-package-agreements",
             "--accept-source-agreements", "--disable-interactivity"], 1800)
        ya = "already installed" in salida.lower() or "ya está instalado" in salida.lower()
        informe.append(f"{ident}: " + ("instalado." if codigo == 0 else "ya estaba." if ya
                                       else f"falló (código {codigo})."))
    return "\n".join(informe)


# ---------------------------------------------------------------- salud de discos
@dataclass
class Disco:
    nombre: str
    tipo: str
    tamano: int
    salud: str               # Sano, Advertencia, Mal estado
    detalle: str
    alerta: bool


def salud_discos() -> list[Disco]:
    datos = sistema.powershell_json(
        "Get-PhysicalDisk | ForEach-Object { $r = $_ | Get-StorageReliabilityCounter -ErrorAction "
        "SilentlyContinue; [pscustomobject]@{N=$_.FriendlyName; M=[string]$_.MediaType; B=[string]$_.BusType; "
        "S=[int64]$_.Size; H=[string]$_.HealthStatus; O=($_.OperationalStatus -join ', '); "
        "T=$r.Temperature; TM=$r.TemperatureMax; W=$r.Wear; P=$r.PowerOnHours; "
        "RE=$r.ReadErrorsUncorrected; WE=$r.WriteErrorsUncorrected} } | ConvertTo-Json -Compress", 120)
    salida = []
    for d in datos:
        salud = {"Healthy": "Sano", "Warning": "Advertencia", "Unhealthy": "Mal estado"}.get(d.get("H"), d.get("H") or "?")
        tipo = {"SSD": "SSD", "HDD": "Disco duro", "SCM": "Memoria"}.get(d.get("M"), "Disco")
        if d.get("B") == "NVMe":
            tipo = "SSD NVMe"
        elif d.get("B") == "USB":
            tipo += " USB"
        partes, alerta = [], salud != "Sano"
        if d.get("T"):
            partes.append(f"{d['T']} °C")
            alerta |= (d["T"] or 0) >= 60
        if d.get("W") is not None and tipo.startswith("SSD"):
            partes.append(f"desgaste {d['W']} %")
            alerta |= (d["W"] or 0) >= 80
        if d.get("P"):
            partes.append(f"{d['P']:,} horas encendido".replace(",", " "))
        errores = (d.get("RE") or 0) + (d.get("WE") or 0)
        if errores:
            partes.append(f"{errores} errores sin corregir")
            alerta = True
        if d.get("O") and d["O"] != "OK":
            partes.append(d["O"])
        salida.append(Disco(d.get("N") or "Disco", tipo, d.get("S") or 0, salud, ", ".join(partes) or
                            "Windows no da más datos de este disco", alerta))
    return salida


def revisar_volumenes(avisar=lambda _: None) -> str:
    """chkdsk en linea (/scan): revisa el sistema de archivos sin desmontar ni reiniciar."""
    letras = [d["L"] for d in sistema.powershell_json(
        "Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' -and "
        "$_.FileSystemType -eq 'NTFS' } | ForEach-Object { [pscustomobject]@{L=[string]$_.DriveLetter} } "
        "| ConvertTo-Json -Compress", 60)]
    informe = []
    for l in letras:
        avisar(f"Revisando {l}: (puede tardar varios minutos)…")
        try:
            r = sistema.powershell(f"Repair-Volume -DriveLetter {l} -Scan", tiempo=3600).strip()
        except Exception as e:     # noqa: BLE001
            r = str(e)
        texto = {"NoErrorsFound": "sin errores.",
                 "ScanNeeded": "encontró errores. Corre «Reparar» al reiniciar: chkdsk "
                               f"{l}: /f (Windows lo pide solo)."}.get(r, r or "listo.")
        informe.append(f"{l}: {texto}")
    return "\n".join(informe) or "No hay discos NTFS para revisar."


# ---------------------------------------------------------------- extensiones de navegadores
CHROMIUM = [("Chrome", r"%LOCALAPPDATA%\Google\Chrome\User Data", "chrome.exe", "chrome://extensions"),
            ("Edge", r"%LOCALAPPDATA%\Microsoft\Edge\User Data", "msedge.exe", "edge://extensions"),
            ("Brave", r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data", "brave.exe", "brave://extensions"),
            ("Vivaldi", r"%LOCALAPPDATA%\Vivaldi\User Data", "vivaldi.exe", "vivaldi://extensions")]


@dataclass
class Extension:
    navegador: str
    perfil: str              # carpeta del perfil («Default», «Profile 1») o ruta en Firefox
    id: str
    nombre: str
    version: str
    activa: bool
    de_tienda: bool
    exe: str = ""
    pagina: str = ""

    @property
    def tamano(self) -> int:
        return 0


def _json(ruta: Path) -> dict:
    try:
        with open(ruta, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _nombre_manifiesto(carpeta: Path, manifiesto: dict) -> str:
    nombre = manifiesto.get("name", "")
    if nombre.startswith("__MSG_") and nombre.endswith("__"):
        clave = nombre[6:-2].lower()
        for idioma in ("es", "es_419", manifiesto.get("default_locale", "en"), "en"):
            msgs = _json(carpeta / "_locales" / idioma / "messages.json")
            for k, v in msgs.items():
                if k.lower() == clave and v.get("message"):
                    return v["message"]
    return nombre


def _ruta_exe(exe: str) -> str:
    for colmena in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(colmena, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                return str(winreg.QueryValueEx(k, "")[0]).strip('"')
        except OSError:
            continue
    return shutil.which(exe) or ""


def extensiones() -> list[Extension]:
    salida = []
    for navegador, base, exe, pagina in CHROMIUM:
        base_p = Path(os.path.expandvars(base))
        if not base_p.is_dir():
            continue
        ruta_exe = _ruta_exe(exe)
        for perfil in sorted(base_p.iterdir()):
            carpeta_ext = perfil / "Extensions"
            if not carpeta_ext.is_dir():
                continue
            ajustes = {}
            for archivo in ("Secure Preferences", "Preferences"):
                ajustes.update(_json(perfil / archivo).get("extensions", {}).get("settings", {}))
            for ext in carpeta_ext.iterdir():
                versiones = sorted((v for v in ext.iterdir() if (v / "manifest.json").exists()),
                                   key=lambda v: v.stat().st_mtime) if ext.is_dir() else []
                if not versiones:
                    continue
                m = _json(versiones[-1] / "manifest.json")
                a = ajustes.get(ext.name, {})
                if a.get("location") in (5, 10):          # componentes del propio navegador
                    continue
                activa = not a.get("disable_reasons") and a.get("state", 1) != 0
                salida.append(Extension(navegador, perfil.name, ext.name,
                                        _nombre_manifiesto(versiones[-1], m) or ext.name,
                                        m.get("version", ""), activa,
                                        bool(a.get("from_webstore", True)) or "update_url" in m,
                                        ruta_exe, pagina))
    for perfil in glob.glob(os.path.expandvars(r"%APPDATA%\Mozilla\Firefox\Profiles\*")):
        for a in _json(Path(perfil) / "extensions.json").get("addons", []):
            if a.get("type") != "extension" or a.get("location") != "app-profile":
                continue
            nombre = (a.get("defaultLocale") or {}).get("name") or a.get("id", "")
            salida.append(Extension("Firefox", Path(perfil).name, a.get("id", ""), nombre,
                                    a.get("version", ""), bool(a.get("active")),
                                    a.get("sourceURI", "").startswith("https://addons.mozilla.org"),
                                    _ruta_exe("firefox.exe"), "about:addons"))
    return sorted(salida, key=lambda e: (e.navegador, e.nombre.lower()))


def abrir_para_quitar(e: Extension) -> None:
    """Abre la pagina de extensiones del navegador en esa extension (quitarla ahi es lo seguro:
    borrarla por fuera hace que el navegador la marque como dañada o la reinstale)."""
    if not e.exe:
        raise OSError(f"No se encontró {e.navegador}.")
    if e.navegador == "Firefox":
        args = [e.exe, e.pagina]
    else:
        args = [e.exe, f"--profile-directory={e.perfil}", f"{e.pagina}/?id={e.id}"]
    subprocess.Popen(args, creationflags=0x00000008)
