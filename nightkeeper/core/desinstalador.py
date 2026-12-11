"""Desinstalador: lista programas, corre su desinstalador oficial y busca los restos que deja.

Los restos nunca se borran sin que el usuario los marque. Las claves del registro se
respaldan en un .reg antes de borrarlas y las carpetas van a la papelera.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
import winreg
from dataclasses import dataclass, field
from pathlib import Path

from . import perfil, rastreo, sistema

RAIZ_DESINSTALAR = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
RAIZ_DESINSTALAR_32 = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
VISTA64 = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
NOMBRE_COLMENA = {winreg.HKEY_LOCAL_MACHINE: "HKLM", winreg.HKEY_CURRENT_USER: "HKCU"}
COLMENA_DE = {v: k for k, v in NOMBRE_COLMENA.items()}

# Nombres que nunca se marcan como restos aunque coincidan.
PROTEGIDOS = {
    "microsoft", "windows", "commonfiles", "packages", "temp", "programs", "windowsapps",
    "microsoftnet", "windowsnt", "classes", "policies", "system", "software", "users",
    "default", "public", "intel", "nvidia", "amd", "google", "mozilla", "apple", "adobe",
    "programfiles", "programdata", "appdata", "local", "roaming", "locallow", "wow6432node",
    "clients", "registeredapplications", "nvidiacorporation", "microsoftcorporation", "",
}
EDITORES_VEDADOS = {"microsoft", "microsoftcorporation", "windows", "commonfiles", "packages",
                    "programs", "temp", "system", "classes", "policies", "wow6432node"}
SUFIJOS_EDITOR = re.compile(
    r"\b(inc|llc|ltd|limited|corp|corporation|co|gmbh|s\.?a|s\.?l|ag|bv|srl|software|technologies|"
    r"technology|team|project|foundation|group|labs|studio|studios)\b\.?", re.I)


@dataclass
class Programa:
    nombre: str
    version: str = ""
    editor: str = ""
    fecha: str = ""                # AAAA-MM-DD
    tamano: int = 0                # bytes (0 = desconocido)
    desinstalar: str = ""
    desinstalar_silencioso: str = ""
    ubicacion: str = ""
    clave: str = ""                # «HKLM\SOFTWARE\...\Uninstall\{id}»
    tipo: str = "escritorio"       # «escritorio» o «tienda»
    paquete: str = ""              # PackageFullName de las apps de la Tienda
    icono: str = ""                # DisplayIcon del registro tal cual («"C:\Program Files\App\app.exe",0»)

    @property
    def fuentes_icono(self) -> tuple[str, ...]:
        """De dónde sacar su icono, en orden (ver gui/iconos_app.py): el DisplayIcon y, si no
        sirve, el .exe principal de su carpeta (o el logo del manifiesto en las de la Tienda)."""
        return tuple(f for f in (self.icono, f"app:{self.ubicacion}" if self.ubicacion else "") if f)


@dataclass
class Resto:
    tipo: str          # carpeta, acceso, registro, valor, servicio, tarea, firewall
    ruta: str          # ruta, clave, nombre del servicio, ruta de la tarea o id de la regla
    tamano: int = 0
    motivo: str = ""
    extra: str = ""    # nombre del valor (tipo «valor») o nombre visible (firewall)
    marcado: bool = True
    programa: str = ""

    @property
    def confianza(self) -> int:
        """Que tan seguro es que esto sea del programa (idea de Bulk Crap Uninstaller):
        3 muy alta, 2 alta, 1 media, 0 baja. Por defecto solo viene marcado de 2 para arriba."""
        m = self.motivo.removeprefix("Sigue instalado · ")
        if any(s in m for s in ("Lo creó el instalador", "Entrada de la lista de programas",
                                "que apunta a su carpeta", "Carpeta donde estaba instalado",
                                "Datos de la app", "Carpeta vacía", "sigue en la lista de programas")):
            return 3
        if "Ningún programa instalado usa" in m:
            return 0
        if " con su nombre" in m:
            return 1                       # servicio o tarea que solo se llama parecido
        if "apunta a un archivo que ya no existe" in m:
            return 1 if self.tipo in ("servicio", "tarea") else 2
        if self.tipo in ("carpeta", "registro", "acceso") and len(
                normalizar(re.split(r"[\\/]", self.ruta.rstrip("\\/"))[-1])) < 4:
            return 1                       # nombres cortos («Go», «VLC») coinciden por casualidad
        return 2

    @property
    def texto_confianza(self) -> str:
        return ("Baja", "Media", "Alta", "Muy alta")[self.confianza]

    @property
    def texto(self) -> str:
        if self.tipo == "valor":
            return f"{self.ruta}  →  {self.extra}"
        if self.tipo == "firewall":
            return self.extra or self.ruta
        return self.ruta


@dataclass
class ResultadoRestos:
    borrados: int = 0
    fallidos: list[str] = field(default_factory=list)
    respaldo: str = ""
    respaldo_firewall: str = ""      # .wfw con todas las reglas, de antes de borrar


# ---------------------------------------------------------------- listar
def _valor(clave, nombre, defecto=""):
    try:
        return winreg.QueryValueEx(clave, nombre)[0]
    except OSError:
        return defecto


def _guid_empacado(guid: str) -> str:
    """{12345678-ABCD-EF01-2345-6789ABCDEF01} -> como lo guarda Windows Installer en
    Installer\\Products (cada parte al revés y los últimos bytes por pares). "" si no es GUID."""
    m = re.fullmatch(r"\{?([0-9A-Fa-f]{8})-([0-9A-Fa-f]{4})-([0-9A-Fa-f]{4})-([0-9A-Fa-f]{4})-([0-9A-Fa-f]{12})\}?",
                     guid.strip())
    if not m:
        return ""
    a, b, c, d, e = m.groups()
    pares = lambda t: "".join(t[i + 1] + t[i] for i in range(0, len(t), 2))  # noqa: E731
    return (a[::-1] + b[::-1] + c[::-1] + pares(d) + pares(e)).upper()


def _icono_msi(sub: str) -> str:
    """ProductIcon de un programa instalado con MSI (las entradas sin DisplayIcon). Solo lee."""
    empacado = _guid_empacado(sub)
    if not empacado:
        return ""
    for colmena, ruta in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Classes\Installer\Products"),
                          (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Installer\Products")):
        try:
            with winreg.OpenKey(colmena, f"{ruta}\\{empacado}") as k:
                v = str(_valor(k, "ProductIcon")).strip()
                if v:
                    return v
        except OSError:
            continue
    return ""


def _leer_entradas(colmena, ruta) -> list[Programa]:
    programas = []
    try:
        raiz = winreg.OpenKey(colmena, ruta, 0, VISTA64)
    except OSError:
        return programas
    with raiz:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(raiz, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(raiz, sub) as k:
                    nombre = str(_valor(k, "DisplayName")).strip()
                    if not nombre or _valor(k, "SystemComponent", 0) == 1:
                        continue
                    if _valor(k, "ParentKeyName") or str(_valor(k, "ReleaseType")) in (
                            "Update", "Hotfix", "Security Update"):
                        continue
                    desinst = str(_valor(k, "UninstallString")).strip()
                    if not desinst and not str(_valor(k, "QuietUninstallString")).strip():
                        continue          # sin desinstalador: suele ser parte de otro programa
                    fecha = str(_valor(k, "InstallDate"))
                    if re.fullmatch(r"\d{8}", fecha):
                        fecha = f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:]}"
                    else:
                        fecha = ""
                    tam = _valor(k, "EstimatedSize", 0)
                    programas.append(Programa(
                        nombre=nombre, version=str(_valor(k, "DisplayVersion")),
                        editor=str(_valor(k, "Publisher")).strip(), fecha=fecha,
                        tamano=int(tam) * 1024 if isinstance(tam, int) else 0,
                        desinstalar=desinst,
                        desinstalar_silencioso=str(_valor(k, "QuietUninstallString")).strip(),
                        ubicacion=str(_valor(k, "InstallLocation")).strip().strip('"'),
                        icono=str(_valor(k, "DisplayIcon")).strip() or _icono_msi(sub),
                        clave=f"{NOMBRE_COLMENA[colmena]}\\{ruta}\\{sub}"))
            except OSError:
                continue
    return programas


def listar_programas() -> list[Programa]:
    todos: list[Programa] = []
    for colmena, ruta in ((winreg.HKEY_LOCAL_MACHINE, RAIZ_DESINSTALAR),
                          (winreg.HKEY_LOCAL_MACHINE, RAIZ_DESINSTALAR_32),
                          (winreg.HKEY_CURRENT_USER, RAIZ_DESINSTALAR),
                          (winreg.HKEY_CURRENT_USER, RAIZ_DESINSTALAR_32)):
        todos.extend(_leer_entradas(colmena, ruta))
    unicos: dict[tuple[str, str], Programa] = {}
    for p in todos:
        unicos.setdefault((p.nombre.lower(), p.version), p)
    return sorted(unicos.values(), key=lambda p: p.nombre.lower())


def _usuario_appx() -> str:
    """« -User '<SID>'» si NightkeeperPC se abrió con otra cuenta de administrador: así las apps
    de la Tienda se listan y se quitan en la cuenta de la sesión, no en la del administrador."""
    return f" -User '{perfil.SID_REAL}'" if perfil.SID_REAL else ""


def listar_apps_tienda() -> list[Programa]:
    """Apps de la Microsoft Store que se pueden quitar (sin las del sistema ni las bibliotecas)."""
    script = r"""
$nombres = @{}
try { Get-StartApps | ForEach-Object { $f = ($_.AppID -split '!')[0]; if (-not $nombres.ContainsKey($f)) { $nombres[$f] = $_.Name } } } catch {}
@(Get-AppxPackage__USUARIO__ | Where-Object { -not $_.IsFramework -and -not $_.IsResourcePackage -and -not $_.NonRemovable -and $_.SignatureKind -ne 'System' } | ForEach-Object {
  $n = $nombres[$_.PackageFamilyName]; if (-not $n) { $n = $_.Name }
  [pscustomobject]@{ N = $n; F = $_.PackageFullName; V = $_.Version.ToString(); P = $_.Publisher; L = $_.InstallLocation }
}) | ConvertTo-Json -Compress
"""
    apps = []
    for d in sistema.powershell_json(script.replace("__USUARIO__", _usuario_appx()), tiempo=180):
        editor = str(d.get("P") or "")
        m = re.search(r"CN=([^,]+)", editor)
        apps.append(Programa(nombre=str(d.get("N") or ""), version=str(d.get("V") or ""),
                             editor=m.group(1) if m else editor, ubicacion=str(d.get("L") or ""),
                             tipo="tienda", paquete=str(d.get("F") or "")))
    return sorted(apps, key=lambda p: p.nombre.lower())


# ---------------------------------------------------------------- desinstalar
def comando_desinstalar(p: Programa) -> str:
    cmd = p.desinstalar or p.desinstalar_silencioso
    # MsiExec /I{id} abre «cambiar/reparar»; /X{id} desinstala directamente.
    return re.sub(r"(?i)(msiexec(?:\.exe)?\"?\s+)/I", r"\1/X", cmd)


def desinstalar(p: Programa) -> int:
    """Corre el desinstalador oficial y espera a que se cierre. Devuelve el codigo de salida."""
    if p.tipo == "tienda":
        sistema.powershell(f"Remove-AppxPackage -Package '{p.paquete}'{_usuario_appx()}", tiempo=600)
        return 0
    cmd = comando_desinstalar(p)
    if not cmd:
        raise RuntimeError("Este programa no trae desinstalador. Prueba la desinstalación forzada.")
    try:
        proc = subprocess.Popen(cmd)
    except OSError:
        proc = subprocess.Popen(cmd, shell=True)
    return proc.wait()


def paquetes_tienda() -> set[str] | None:
    """PackageFullName de todas las apps de la Tienda del usuario, en minúsculas, con un solo
    PowerShell. None si no se pudo leer."""
    try:
        return {str(x).lower() for x in sistema.powershell_json(
            f"@(Get-AppxPackage{_usuario_appx()} | Select-Object -ExpandProperty PackageFullName) "
            "| ConvertTo-Json -Compress", tiempo=120)}
    except Exception:     # noqa: BLE001
        return None


def sigue_instalado(p: Programa, tienda: set[str] | None = None) -> bool:
    """`tienda`: lo que devolvió paquetes_tienda(), para no lanzar un PowerShell por app."""
    if p.tipo == "tienda":
        if tienda is None:
            tienda = paquetes_tienda()
        return bool(tienda) and p.paquete.lower() in tienda
    return _clave_existe(p.clave)


def esperar_desinstalacion(p: Programa, segundos: float = 20) -> bool:
    """Algunos desinstaladores se copian a otra parte y terminan antes de acabar: espera un poco."""
    fin = time.time() + segundos
    while time.time() < fin:
        if not sigue_instalado(p):
            return True
        time.sleep(1)
    return not sigue_instalado(p)


# ---------------------------------------------------------------- restos
def normalizar(texto: str) -> str:
    return re.sub(r"[^0-9a-z]", "", texto.lower())


def nombre_base(nombre: str) -> str:
    """«7-Zip 23.01 (x64)» -> «7-Zip»; «Mozilla Firefox (x64 es-MX)» -> «Mozilla Firefox»."""
    n = re.sub(r"\(.*?\)|\[.*?\]", " ", nombre)
    n = re.sub(r"\b(v(er(sion)?)?\.?\s*)?\d+(\.\d+)+\S*", " ", n, flags=re.I)
    n = re.sub(r"\b(x64|x86|64-bit|32-bit|64 bit|32 bit|amd64|win64|win32)\b", " ", n, flags=re.I)
    n = re.sub(r"\s+-\s*$|\s+", " ", n).strip(" -_.")
    return n or nombre


def nombre_editor(editor: str) -> str:
    return re.sub(r"[,\.]", " ", SUFIJOS_EDITOR.sub(" ", editor)).strip()


def _claves_busqueda(p: Programa) -> tuple[set[str], set[str], set[str]]:
    """(nombres que valen en cualquier nivel, nombres que valen dentro de la carpeta del
    editor, nombres de carpeta del editor)."""
    base = nombre_base(p.nombre)
    raiz = {normalizar(base), normalizar(p.nombre)}
    editor = nombre_editor(p.editor)
    editores = {normalizar(editor), normalizar(p.editor)}
    palabras_editor = editor.split()
    if palabras_editor:
        editores.add(normalizar(palabras_editor[0]))
    palabras = base.split()
    sub = set(raiz)
    if len(palabras) > 1:
        editores.add(normalizar(palabras[0]))
        sub.add(normalizar(" ".join(palabras[1:])))           # «Google Chrome» -> «Chrome»
    if palabras_editor and base.lower().startswith(palabras_editor[0].lower()):
        sub.add(normalizar(base[len(palabras_editor[0]):]))
    quitar = lambda s: {x for x in s if len(x) >= 3 and x not in PROTEGIDOS}   # noqa: E731
    # En las carpetas de editor si se entra (Google, Mozilla...), salvo en las de Windows.
    editores = {x for x in editores if len(x) >= 3 and x not in EDITORES_VEDADOS}
    return quitar(raiz), quitar(sub), editores


def _bases_carpetas() -> list[Path]:
    env = os.environ
    bases = [env.get("ProgramFiles"), env.get("ProgramFiles(x86)"), env.get("ProgramW6432"),
             env.get("ProgramData"), env.get("APPDATA"), env.get("LOCALAPPDATA"),
             os.path.join(env.get("LOCALAPPDATA", ""), "Programs"),
             os.path.join(env.get("USERPROFILE", ""), "AppData", "LocalLow")]
    vistos, salida = set(), []
    for b in bases:
        if b and os.path.isdir(b) and b.lower() not in vistos:
            vistos.add(b.lower())
            salida.append(Path(b))
    return salida


def _subcarpetas(p: Path) -> list[Path]:
    try:
        return [Path(e.path) for e in os.scandir(p)
                if e.is_dir(follow_symlinks=False) and not e.is_junction()]
    except OSError:
        return []


def _tamano_carpeta(p: Path, limite: int = 200_000) -> int:
    total, n = 0, 0
    for raiz, _, archivos in os.walk(p):
        for a in archivos:
            n += 1
            if n > limite:
                return total
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


PERSONALES = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos")


def _carpetas_prohibidas() -> list[str]:
    """Carpetas que nunca son «la carpeta del programa»: ni ellas ni sus ancestros."""
    env = os.environ
    perfil_usuario = env.get("USERPROFILE", "")
    rutas = [str(b) for b in _bases_carpetas()]
    rutas += [env.get(v, "") for v in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
                                       "OneDrive", "OneDriveCommercial", "OneDriveConsumer")]
    rutas.append(perfil_usuario)
    for nombre in PERSONALES:
        rutas.append(str(perfil.carpeta(nombre)))
        if perfil_usuario:
            rutas.append(os.path.join(perfil_usuario, nombre))
    return [r for r in rutas if r]


def _es_prohibida(ruta: str, prohibidas: list[str]) -> bool:
    """True si la ruta es una raiz de unidad, una carpeta prohibida o un ancestro de una."""
    norm = lambda x: os.path.normcase(os.path.normpath(x)).rstrip("\\")  # noqa: E731
    r = norm(ruta)
    if len(r) <= 2:                       # «C:» o «C:\»
        return True
    return any(x == r or x.startswith(r + "\\") for x in map(norm, prohibidas))


def _ubicacion_segura(ruta: str) -> bool:
    """La carpeta de instalacion solo cuenta si no es una carpeta del sistema, una base, una
    carpeta del usuario (Documentos, Descargas, OneDrive...) ni algo que las contenga."""
    try:
        p = Path(ruta).resolve()
    except OSError:
        return False
    if len(p.parts) < 3 or normalizar(p.name) in PROTEGIDOS:
        return False
    prohibidas = _carpetas_prohibidas()
    for x in list(prohibidas):
        try:
            prohibidas.append(str(Path(x).resolve()))
        except OSError:
            pass
    return not _es_prohibida(str(p), prohibidas) and p.is_dir()


def _buscar_carpetas(p: Programa) -> list[Resto]:
    raiz, sub, editores = _claves_busqueda(p)
    restos: dict[str, Resto] = {}

    def agregar(ruta: Path, motivo: str):
        clave = str(ruta).lower()
        if clave not in restos:
            restos[clave] = Resto("carpeta", str(ruta), _tamano_carpeta(ruta), motivo)

    if p.ubicacion and _ubicacion_segura(p.ubicacion):
        agregar(Path(p.ubicacion), "Carpeta donde estaba instalado")
    for base in _bases_carpetas():
        for d in _subcarpetas(base):
            n = normalizar(d.name)
            if n in raiz:
                agregar(d, "El nombre coincide con el programa")
            elif n in editores:
                for dd in _subcarpetas(d):
                    if normalizar(dd.name) in sub:
                        agregar(dd, f"Dentro de la carpeta de «{d.name}»")
    # si una carpeta esta dentro de otra ya marcada, basta con la de afuera
    lista = sorted(restos.values(), key=lambda r: len(r.ruta))
    salida: list[Resto] = []
    for r in lista:
        if not any(r.ruta.lower().startswith(x.ruta.lower().rstrip("\\") + "\\") for x in salida):
            salida.append(r)
    return salida


def _buscar_accesos(p: Programa) -> list[Resto]:
    raiz, sub, _ = _claves_busqueda(p)
    env = os.environ
    menus = [Path(env.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
             Path(env.get("ProgramData", "")) / r"Microsoft\Windows\Start Menu\Programs"]
    escritorios = [perfil.carpeta("Desktop"),
                   Path(env.get("PUBLIC", r"C:\Users\Public")) / "Desktop"]
    restos = []
    for menu in menus:
        if not menu.is_dir():
            continue
        for d in _subcarpetas(menu):
            if normalizar(d.name) in raiz | sub:
                restos.append(Resto("carpeta", str(d), 0, "Carpeta del menú Inicio"))
        for lnk in menu.glob("*.lnk"):
            if normalizar(lnk.stem) in raiz | sub:
                restos.append(Resto("acceso", str(lnk), 0, "Acceso directo del menú Inicio"))
    for esc in escritorios:
        if esc.is_dir():
            for lnk in esc.glob("*.lnk"):
                if normalizar(lnk.stem) in raiz | sub:
                    restos.append(Resto("acceso", str(lnk), 0, "Acceso directo del escritorio"))
    return restos


def _subclaves(colmena, ruta) -> list[str]:
    try:
        with winreg.OpenKey(colmena, ruta, 0, VISTA64) as k:
            nombres, i = [], 0
            while True:
                try:
                    nombres.append(winreg.EnumKey(k, i))
                except OSError:
                    return nombres
                i += 1
    except OSError:
        return []


def _clave_existe(ruta_completa: str) -> bool:
    if not ruta_completa:
        return False
    colmena, _, ruta = ruta_completa.partition("\\")
    try:
        winreg.OpenKey(COLMENA_DE[colmena], ruta, 0, VISTA64).Close()
        return True
    except (OSError, KeyError):
        return False


def _buscar_registro(p: Programa) -> list[Resto]:
    raiz, sub, editores = _claves_busqueda(p)
    restos = []
    if p.tipo == "escritorio" and _clave_existe(p.clave):
        restos.append(Resto("registro", p.clave, 0, "Entrada de la lista de programas"))
    for colmena, ruta in ((winreg.HKEY_CURRENT_USER, "Software"),
                          (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node")):
        prefijo = f"{NOMBRE_COLMENA[colmena]}\\{ruta}"
        for nombre in _subclaves(colmena, ruta):
            n = normalizar(nombre)
            if n in raiz:
                restos.append(Resto("registro", f"{prefijo}\\{nombre}", 0,
                                    "El nombre coincide con el programa"))
            elif n in editores:
                for hija in _subclaves(colmena, f"{ruta}\\{nombre}"):
                    if normalizar(hija) in sub:
                        restos.append(Resto("registro", f"{prefijo}\\{nombre}\\{hija}", 0,
                                            f"Dentro de «{nombre}» en el registro"))
    return restos


def _buscar_referencias(p: Programa, carpetas: list[str],
                        indice: list[rastreo.Referencia] | None) -> list[Resto]:
    """Servicios, tareas, inicio, App Paths, COM, tipos de archivo y firewall del programa."""
    raiz, _, _ = _claves_busqueda(p)
    indice = rastreo.indice() if indice is None else indice
    restos = []
    for r in indice:
        por_ruta = rastreo.dentro_de(r.objetivo, carpetas)
        por_nombre = r.tipo in ("servicio", "tarea", "valor") and (
            normalizar(r.nombre) in raiz or normalizar(Path(r.ruta).name) in raiz)
        if r.tipo == "servicio" and por_nombre and not por_ruta and r.objetivo.startswith(
                rastreo.WINDIR.lower()):
            continue            # un servicio de Windows que se llama parecido: no tocar
        if por_ruta or por_nombre:
            motivo = r.donde + (" que apunta a su carpeta" if por_ruta else " con su nombre")
            restos.append(Resto(r.tipo, r.ruta, 0, motivo, extra=r.extra))
    return restos


def buscar_restos(p: Programa, indice: list[rastreo.Referencia] | None = None) -> list[Resto]:
    if p.tipo == "tienda":
        restos = []
        familia = p.paquete.split("_")[0] if p.paquete else ""
        paquetes = Path(os.environ.get("LOCALAPPDATA", "")) / "Packages"
        for d in _subcarpetas(paquetes) if familia else []:
            if d.name.lower().startswith(familia.lower() + "_"):
                restos.append(Resto("carpeta", str(d), _tamano_carpeta(d), "Datos de la app"))
        return restos
    from . import monitor          # aqui para no crear una importacion circular
    registrados = monitor.restos_de_bitacora(p)       # lo que se grabo al instalarlo: exacto
    carpetas = _buscar_carpetas(p)
    rutas = [c.ruta for c in carpetas] + [r.ruta for r in registrados if r.tipo == "carpeta"]
    restos = (registrados + carpetas + _buscar_accesos(p) + _buscar_registro(p)
              + _buscar_referencias(p, rutas, indice))
    vistos, unicos = set(), []
    for r in restos:
        clave = (r.tipo, r.ruta.lower(), r.extra.lower())
        if clave not in vistos:
            vistos.add(clave)
            r.programa = p.nombre
            r.marcado = r.marcado and r.confianza >= 2
            unicos.append(r)
    return unicos


def _quitar_anidados(restos: list[Resto]) -> list[Resto]:
    """Si una carpeta o clave esta dentro de otra que tambien se borra, sobra."""
    contenedores = [r.ruta.lower().rstrip("\\") + "\\" for r in restos if r.tipo in ("carpeta", "registro")]
    salida = []
    for r in restos:
        if r.tipo in ("carpeta", "registro", "acceso") and any(
                r.ruta.lower().startswith(c) for c in contenedores if c != r.ruta.lower().rstrip("\\") + "\\"):
            continue
        salida.append(r)
    return salida


def carpetas_de(restos: list[Resto]) -> list[str]:
    return [r.ruta for r in restos if r.tipo == "carpeta" and "start menu" not in r.ruta.lower()]


def _lista_ps(carpetas: list[str]) -> str:
    """Carpetas como lista de PowerShell, con la barra final: así «...\\VS Code\\» no
    coincide con «...\\VS Code Insiders\\»."""
    return ",".join("'" + c.replace("'", "''").rstrip("\\/") + "\\'" for c in carpetas)


def procesos_en(carpetas: list[str]) -> list[tuple[int, str]]:
    """(id, nombre) de los programas que se estan ejecutando desde esas carpetas. No cierra nada."""
    if not carpetas:
        return []
    script = rf"""
$c = @({_lista_ps(carpetas)})
@(Get-Process | Where-Object {{ $_.Path }} | Where-Object {{
  $p = $_; @($c | Where-Object {{ $p.Path.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) }}).Count -gt 0
}} | ForEach-Object {{ [pscustomobject]@{{ I = $_.Id; N = $_.ProcessName }} }}) | ConvertTo-Json -Compress
"""
    try:
        return [(int(d["I"]), str(d.get("N") or "")) for d in sistema.powershell_json(script, 120)
                if isinstance(d, dict) and "I" in d]
    except Exception:     # noqa: BLE001
        return []


def cerrar_procesos(carpetas: list[str], solo: set[int] | None = None) -> list[str]:
    """Cierra a la fuerza los programas que se estan ejecutando desde esas carpetas.

    `solo`: ids que el usuario ya vio (de procesos_en); los demas no se tocan."""
    if not carpetas or solo is not None and not solo:
        return []
    lista = _lista_ps(carpetas)
    filtro = ("$ids = @(" + ",".join(str(int(i)) for i in solo) + ")\n") if solo is not None else ""
    condicion = " -and $ids -contains $p.Id" if solo is not None else ""
    script = rf"""
$c = @({lista})
{filtro}$cerrados = @()
Get-Process | Where-Object {{ $_.Path }} | ForEach-Object {{
  $p = $_
  foreach ($x in $c) {{ if ($p.Path.StartsWith($x, [StringComparison]::OrdinalIgnoreCase){condicion}) {{
    try {{ Stop-Process -Id $p.Id -Force -ErrorAction Stop; $cerrados += $p.ProcessName }} catch {{}}
    break }} }}
}}
@($cerrados | Select-Object -Unique) | ConvertTo-Json -Compress
"""
    try:
        return [str(x) for x in sistema.powershell_json(script, 120)]
    except Exception:     # noqa: BLE001
        return []


def _exportar(claves: list[str], destino: Path) -> set[str]:
    """Junta varias claves del registro en un solo .reg. Devuelve las que si se respaldaron
    (en minusculas)."""
    partes, hechas = [], set()
    for i, clave in enumerate(dict.fromkeys(claves)):
        tmp = destino.with_name(f"_tmp{i}.reg")
        codigo, _ = sistema.ejecutar(["reg", "export", perfil.ruta_reg(clave), str(tmp), "/y", "/reg:64"], 60)
        if codigo == 0 and tmp.exists():
            try:
                texto = tmp.read_text(encoding="utf-16")
                tmp.unlink()
            except (OSError, UnicodeError):
                continue
            partes.append(texto if not partes else texto.split("\n", 1)[1])
            hechas.add(clave.lower())
    if partes:
        try:
            destino.write_text("".join(partes), encoding="utf-16")
        except OSError:
            return set()
    return hechas


def _clave_servicio(nombre: str) -> str:
    return rf"HKLM\SYSTEM\CurrentControlSet\Services\{nombre}"


def eliminar_restos(restos: list[Resto], nombre_programa: str) -> ResultadoRestos:
    """Borra en orden: servicios, tareas, reglas del firewall, valores, claves y archivos.
    Antes respalda en la carpeta de NightkeeperPC todo lo del registro y las tareas."""
    r = ResultadoRestos()
    restos = _quitar_anidados(restos)
    por_tipo = {t: [x for x in restos if x.tipo == t]
                for t in ("servicio", "tarea", "firewall", "valor", "registro")}
    archivos = [x for x in restos if x.tipo in ("carpeta", "acceso", "archivo")]

    carpeta = sistema.carpeta_datos() / "Respaldos del registro"
    carpeta.mkdir(parents=True, exist_ok=True)
    sello = time.strftime("%Y-%m-%d_%H%M%S")
    seguro = re.sub(r'[<>:"/\|?*]', "_", nombre_programa)[:60]
    a_respaldar = ([x.ruta for x in por_tipo["registro"]]
                   + [x.ruta for x in por_tipo["valor"]]
                   + [_clave_servicio(x.ruta) for x in por_tipo["servicio"]])
    respaldadas: set[str] = set()
    if a_respaldar:
        respaldo = carpeta / f"{sello} {seguro}.reg"
        respaldadas = _exportar(a_respaldar, respaldo)
        if respaldadas:
            r.respaldo = str(respaldo)
    for x in por_tipo["tarea"]:
        codigo, xml = sistema.ejecutar(["schtasks", "/Query", "/TN", x.ruta, "/XML"], 60)
        if codigo == 0:
            nombre = re.sub(r'[<>:"/\|?*]', "_", x.ruta.strip("\\"))
            (carpeta / f"{sello} tarea {nombre}.xml").write_text(xml, encoding="utf-8")

    def resultado(ok: bool, x: Resto, detalle: str = ""):
        if ok:
            r.borrados += 1
        else:
            r.fallidos.append(f"{x.texto}: {detalle.strip() or 'no se pudo'}")

    # lo del registro solo se borra si quedo en el respaldo
    sin_respaldo = "no se pudo respaldar, así que no se borró"
    for t, clave in (("servicio", lambda x: _clave_servicio(x.ruta)), ("valor", lambda x: x.ruta),
                     ("registro", lambda x: x.ruta)):
        con = [x for x in por_tipo[t] if clave(x).lower() in respaldadas]
        for x in por_tipo[t]:
            if x not in con:
                resultado(False, x, sin_respaldo)
        por_tipo[t] = con

    for x in por_tipo["servicio"]:
        sistema.ejecutar(["sc", "stop", x.ruta], 60)
        codigo, salida = sistema.ejecutar(["sc", "delete", x.ruta], 60)
        resultado(codigo in (0, 1072), x, salida)          # 1072 = ya marcado para borrar
    for x in por_tipo["tarea"]:
        codigo, salida = sistema.ejecutar(["schtasks", "/Delete", "/TN", x.ruta, "/F"], 60)
        resultado(codigo == 0, x, salida)
    if por_tipo["firewall"]:
        # respaldo de TODAS las reglas: se restaura con «netsh advfirewall import <archivo>»
        wfw = carpeta / f"{sello} firewall {seguro}.wfw"
        codigo, _ = sistema.ejecutar(["netsh", "advfirewall", "export", str(wfw)], 120)
        if codigo == 0 and wfw.exists():
            r.respaldo_firewall = str(wfw)
        else:
            for x in por_tipo["firewall"]:
                resultado(False, x, sin_respaldo)
            por_tipo["firewall"] = []
    for x in por_tipo["firewall"]:
        try:
            sistema.powershell(f"Remove-NetFirewallRule -Name '{x.ruta.replace(chr(39), '')}'", 60)
            resultado(True, x)
        except Exception as e:     # noqa: BLE001
            resultado(False, x, str(e))
    for x in por_tipo["valor"]:
        codigo, salida = sistema.ejecutar(["reg", "delete", perfil.ruta_reg(x.ruta), "/v", x.extra, "/f", "/reg:64"], 60)
        resultado(codigo == 0, x, salida)
    for x in por_tipo["registro"]:
        codigo, salida = sistema.ejecutar(["reg", "delete", perfil.ruta_reg(x.ruta), "/f", "/reg:64"], 60)
        resultado(codigo == 0, x, salida)
    for x in archivos:
        papelera = sistema.a_la_papelera([x.ruta])
        if getattr(papelera, "sin_papelera", None):
            resultado(False, x, "no cabe en la Papelera o la unidad no tiene Papelera: no se borró")
            continue
        ok = bool(papelera) and not os.path.exists(x.ruta)
        resultado(ok, x, "algún programa lo está usando o Windows no dio permiso")
    return r


# ---------------------------------------------------------------- restos de desinstalaciones viejas
CARPETAS_WINDOWS = {
    "commonfiles", "internetexplorer", "modifiablewindowsapps", "uninstallinformation",
    "referenceassemblies", "msbuild", "dotnet", "powershell", "iis", "iisexpress", "packagecache",
    "applicationverifier", "embeddedlockdownmanager", "windowsapps", "windowspowershell",
    "desktopini", "mozillamaintenanceservice", "installshieldinstallationinformation",
    "microsoftnet", "windowskits", "javaupdate", "nodejs", "git", "python", "pythonlauncher",
}


def _carpeta_programa(objetivo: str) -> str:
    """De la ruta de un .exe dentro de Archivos de programa saca la carpeta del programa."""
    for base in _bases_carpetas():
        b = str(base).lower().rstrip("\\") + "\\"
        if objetivo.startswith(b):
            resto = objetivo[len(b):].split("\\")
            return b + resto[0] if len(resto) > 1 else ""
    return os.path.dirname(objetivo)


def _fichas_instalados(programas: list[Programa]) -> set[str]:
    fichas = set()
    for p in programas:
        raiz, sub, editores = _claves_busqueda(p)
        fichas |= raiz | sub | editores
    return fichas


def _coincide(nombre: str, fichas: set[str]) -> bool:
    n = normalizar(nombre)
    if len(n) < 3:
        return True                  # nombres raros de 1-2 letras: no arriesgar
    return n in fichas or any(len(f) >= 4 and (f.startswith(n) or n.startswith(f)) for f in fichas)


def buscar_restos_antiguos(avisar=lambda _: None) -> list[Resto]:
    """Restos de programas que ya no estan: lo seguro viene marcado, lo dudoso no."""
    avisar("Leyendo programas instalados…")
    programas = listar_programas()
    try:
        programas += listar_apps_tienda()
    except Exception:     # noqa: BLE001
        pass
    avisar("Revisando servicios, tareas programadas, registro y permisos de red…")
    indice = rastreo.indice()
    restos: list[Resto] = []

    # 1. Entradas de la lista de programas cuyo programa ya no existe
    for p in programas:
        if p.tipo != "escritorio":
            continue
        exe = rastreo.ruta_de_comando(comando_desinstalar(p))
        if (exe and rastreo.unidad_presente(exe) and not os.path.exists(exe)
                and not (p.ubicacion and os.path.exists(p.ubicacion))):
            restos.append(Resto("registro", p.clave, 0,
                                "El programa ya no está, pero sigue en la lista de programas",
                                programa=p.nombre))

    # 2. Cosas que apuntan a archivos de programas que ya no existen
    for r in indice:
        if not rastreo.apunta_a_nada(r):
            continue
        carpeta = _carpeta_programa(r.objetivo)
        if carpeta and os.path.exists(carpeta):
            continue                  # el programa sigue ahi; solo cambio un archivo de lugar
        restos.append(Resto(r.tipo, r.ruta, 0, f"{r.donde}: apunta a un archivo que ya no existe",
                            extra=r.extra, marcado=r.tipo not in ("servicio", "tarea"),
                            programa=Path(r.objetivo).name))

    # 3. Carpetas en Archivos de programa que ningun programa instalado usa
    avisar("Buscando carpetas sin programa…")
    fichas = _fichas_instalados(programas)
    en_uso = {_carpeta_programa(r.objetivo) for r in indice if r.objetivo and os.path.exists(r.objetivo)}
    en_uso |= {p.ubicacion.lower().rstrip("\\") for p in programas if p.ubicacion}
    try:        # carpetas de programas que se estan ejecutando ahora mismo
        en_uso |= {_carpeta_programa(str(x).lower()) for x in sistema.powershell_json(
            "@(Get-Process | Where-Object Path | Select-Object -ExpandProperty Path -Unique) "
            "| ConvertTo-Json -Compress", 60)}
    except Exception:     # noqa: BLE001
        pass
    env = os.environ
    bases = {env.get("ProgramFiles"), env.get("ProgramFiles(x86)"),
             os.path.join(env.get("LOCALAPPDATA", ""), "Programs")}
    for base in filter(None, bases):
        for d in _subcarpetas(Path(base)):
            n = normalizar(d.name)
            if (n in PROTEGIDOS or n in CARPETAS_WINDOWS or n.startswith(("microsoft", "windows"))
                    or str(d).lower() in en_uso or any(u.startswith(str(d).lower() + "\\") for u in en_uso)
                    or _coincide(d.name, fichas)):
                continue
            try:
                vacia = not any(os.scandir(d))
            except OSError:
                continue
            restos.append(Resto("carpeta", str(d), _tamano_carpeta(d),
                                "Carpeta vacía" if vacia else
                                "Ningún programa instalado usa esta carpeta (revísala antes)",
                                marcado=vacia, programa=d.name))
    from .historial import conservados
    guardados = conservados()
    for r in restos:
        r.marcado = r.marcado and r.confianza >= 2
    return [r for r in _quitar_anidados(restos) if clave_resto(r) not in guardados]


def clave_resto(r: Resto) -> str:
    """Identificador estable de un resto para la lista de «conservar»."""
    return f"resto|{r.tipo}|{r.ruta}|{r.extra}".lower()
