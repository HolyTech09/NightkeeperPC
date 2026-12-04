"""Limpiadores declarativos: los de winapp2.ini y los que el usuario escribe en limpiadores.json.

winapp2.ini (https://github.com/MoscaDotTo/Winapp2, CC BY-SA 4.0) describe miles de programas con
dónde dejan cachés y registros. NightkeeperPC no lo incluye: se baja a la carpeta de datos cuando
el usuario lo pide. De cada entrada se usa solo lo que toca archivos (FileKey/ExcludeKey), nunca el
registro (RegKey), y solo si el programa está en esta PC (Detect/DetectFile/DetectOS). Las rutas
peligrosas (raíz del disco, Windows, System32, carpetas personales) se descartan aunque la entrada
las pida. Todas aparecen desmarcadas.

Formato de limpiadores.json (lista):
    [{"nombre": "Mi programa", "descripcion": "...", "detectar": ["%AppData%\\MiProg"],
      "archivos": ["%AppData%\\MiProg\\cache|*|RECURSE"], "procesos": ["miprog"]}]
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import platform
import re
import urllib.request
from pathlib import Path

from . import sistema
from .limpieza import Analisis, Categoria, Resultado, _quitar_carpetas_vacias, _recorrer

URL_WINAPP2 = "https://raw.githubusercontent.com/MoscaDotTo/Winapp2/master/Non-CCleaner/Winapp2.ini"
GRUPO = "Programas (winapp2)"
GRUPO_PROPIOS = "Mis limpiadores"


def ruta_winapp2() -> Path:
    return sistema.carpeta_datos() / "Winapp2.ini"


def ruta_propios() -> Path:
    return sistema.carpeta_datos() / "limpiadores.json"


# ---------------------------------------------------------------- variables de entorno
def _variables() -> dict[str, list[str]]:
    e = os.environ.get
    perfil = e("USERPROFILE", "")
    pf = [p for p in {e("ProgramFiles", ""), e("ProgramFiles(x86)", ""), e("ProgramW6432", "")} if p]
    cpf = [p for p in {e("CommonProgramFiles", ""), e("CommonProgramFiles(x86)", ""),
                       e("CommonProgramW6432", "")} if p]
    return {
        "localappdata": [e("LOCALAPPDATA", "")], "appdata": [e("APPDATA", "")],
        "programfiles": pf, "commonprogramfiles": cpf,
        "programdata": [e("PROGRAMDATA", "")], "commonappdata": [e("PROGRAMDATA", "")],
        "userprofile": [perfil], "windir": [e("WINDIR", r"C:\Windows")],
        "systemdrive": [e("SYSTEMDRIVE", "C:")], "public": [e("PUBLIC", "")],
        "temp": [e("TEMP", "")], "tmp": [e("TEMP", "")], "username": [e("USERNAME", "")],
        "locallowappdata": [os.path.join(perfil, "AppData", "LocalLow")],
        "documents": [os.path.join(perfil, "Documents")],
    }


_VAR = re.compile(r"%([A-Za-z0-9_()]+)%")


def expandir(ruta: str, variables: dict[str, list[str]] | None = None) -> list[str]:
    """Una ruta de winapp2 a una o varias rutas reales (%ProgramFiles% vale por las dos)."""
    variables = variables if variables is not None else _variables()
    salida = [ruta]
    while any(_VAR.search(r) for r in salida):
        nuevas = []
        for r in salida:
            m = _VAR.search(r)
            if not m:
                nuevas.append(r)
                continue
            valores = variables.get(m.group(1).lower())
            if valores is None:
                valores = [os.environ.get(m.group(1), "")]
            for v in valores:
                if v:
                    nuevas.append(r[:m.start()] + v + r[m.end():])
        salida = nuevas
    return [os.path.normpath(r) for r in salida]


# ---------------------------------------------------------------- rutas que nunca se tocan
def _prohibidas() -> tuple[set[str], tuple[str, ...]]:
    """(rutas exactas que no pueden ser base, prefijos bajo los que nada se borra)."""
    e = os.environ.get
    perfil = e("USERPROFILE", "")
    win = e("WINDIR", r"C:\Windows")
    exactas = {e("SYSTEMDRIVE", "C:") + "\\", win, perfil, e("APPDATA", ""), e("LOCALAPPDATA", ""),
               e("PROGRAMDATA", ""), e("ProgramFiles", ""), e("ProgramFiles(x86)", ""),
               e("PUBLIC", ""), os.path.dirname(perfil) if perfil else ""}
    personales = ("Documents", "Desktop", "Downloads", "Pictures", "Music", "Videos", "OneDrive",
                  "Favorites", "Contacts", "Saved Games")
    prefijos = [os.path.join(e("SYSTEMDRIVE", "C:") + "\\", "$Recycle.Bin")]
    prefijos += [os.path.join(win, d) for d in ("System32", "SysWOW64", "WinSxS", "servicing",
                                                "Boot", "Fonts", "INF")]
    prefijos += [os.path.join(perfil, d) for d in personales] if perfil else []
    norm = lambda p: os.path.normcase(os.path.normpath(p)).rstrip("\\")  # noqa: E731
    return ({norm(p) for p in exactas if p}, tuple(norm(p) for p in prefijos if p))


def segura(base: str, prohibidas=None) -> bool:
    exactas, prefijos = prohibidas or _prohibidas()
    b = os.path.normcase(os.path.normpath(base)).rstrip("\\")
    if len(b) <= 3 or b in exactas:          # «C:», «C:\»
        return False
    return not any(b == p or b.startswith(p + "\\") for p in prefijos)


# ---------------------------------------------------------------- lectura de winapp2.ini
def parsear(texto: str) -> list[dict]:
    """Secciones del .ini como dicts {"nombre", "claves": {clave_minúscula: [valores]}}."""
    entradas, actual = [], None
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith(";"):
            continue
        if linea.startswith("[") and linea.endswith("]"):
            actual = {"nombre": linea[1:-1].strip(), "claves": {}}
            entradas.append(actual)
            continue
        if actual is None or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = re.sub(r"\d+$", "", clave.strip()).lower()
        actual["claves"].setdefault(clave, []).append(valor.strip())
    return entradas


def _registro_existe(clave: str) -> bool:
    import winreg
    raices = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE,
              "HKCR": winreg.HKEY_CLASSES_ROOT, "HKU": winreg.HKEY_USERS,
              "HKEY_CURRENT_USER": winreg.HKEY_CURRENT_USER,
              "HKEY_LOCAL_MACHINE": winreg.HKEY_LOCAL_MACHINE}
    raiz, _, sub = clave.partition("\\")
    if raiz.upper() not in raices:
        return False
    for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            winreg.CloseKey(winreg.OpenKey(raices[raiz.upper()], sub, 0,
                                           winreg.KEY_READ | vista))
            return True
        except OSError:
            continue
    return False


def _version_windows() -> tuple[int, int]:
    partes = platform.version().split(".")
    try:
        return int(partes[0]), int(partes[1])
    except (IndexError, ValueError):
        return 10, 0


def _os_coincide(regla: str, actual: tuple[int, int]) -> bool:
    """DetectOS=min|max (cualquiera vacío): «6.2|» = Windows 8 o más nuevo."""
    def v(t):
        try:
            a, _, b = t.strip().partition(".")
            return int(a), int(b or 0)
        except ValueError:
            return None
    lo, _, hi = regla.partition("|")
    lo, hi = v(lo) if lo.strip() else None, v(hi) if hi.strip() else None
    if "|" not in regla:
        return v(regla) is None or v(regla) == actual
    return (lo is None or actual >= lo) and (hi is None or actual <= hi)


ESPECIALES = {   # SpecialDetect de CCleaner
    "det_chrome": [r"%LocalAppData%\Google\Chrome\User Data"],
    "det_mozilla": [r"%AppData%\Mozilla\Firefox"],
    "det_thunderbird": [r"%AppData%\Thunderbird"],
    "det_opera": [r"%AppData%\Opera Software"],
}


def detectada(claves: dict, variables=None, existe_reg=_registro_existe, version=None) -> bool:
    for regla in claves.get("detectos", []):
        if not _os_coincide(regla, version or _version_windows()):
            return False
    detect = claves.get("detect", [])
    archivos = claves.get("detectfile", [])
    archivos += [r for e in claves.get("specialdetect", []) for r in ESPECIALES.get(e.lower(), [])]
    if not detect and not archivos:
        return True                          # sin detección: aplica siempre
    if any(glob.glob(p) for r in archivos for p in expandir(r, variables)):
        return True
    return any(existe_reg(k) for k in detect)


# Entradas y archivos que nunca se usan aunque winapp2 los traiga: credenciales, certificados,
# favoritos, monederos y lo que ya hace otra parte de NightkeeperPC (la papelera).
NOMBRES_VETADOS = re.compile(r"password|contraseñ|username|credential|login|wallet|bookmark|"
                             r"favorit|saved game|sync|recycle bin|keychain|certificate", re.I)
ARCHIVOS_VETADOS = ("key3.db", "key4.db", "logins.json", "logins-backup.json", "login data*",
                    "cert8.db", "cert9.db", "places.sqlite*", "favicons.sqlite*", "*.kdbx",
                    "wallet.dat", "bookmarks*", "web data*", "local state", "signons*",
                    "credentialstate.sqlite", "*.pfx", "*.p12", "*.pem", "*.key")


# Estas sí se ofrecen, pero con aviso y nunca en el mantenimiento automático: cierran sesiones o
# borran datos que las páginas guardan en la PC.
NOMBRES_DELICADOS = re.compile(r"cookie|web storage|session|history|form|autocomplete|"
                               r"indexeddb|local storage|permissions|tabs", re.I)


def _vetado(patron: str) -> bool:
    p = patron.lower()
    return any(fnmatch.fnmatch(p, v) for v in ARCHIVOS_VETADOS)


def filekeys(valores: list[str], variables=None, prohibidas=None) -> list[tuple[str, list[str], str]]:
    """FileKey → (ruta base con comodines expandida, patrones, modo ""/RECURSE/REMOVESELF)."""
    salida = []
    for valor in valores:
        partes = valor.split("|")
        if not partes[0]:
            continue
        patrones = [p for p in (partes[1] if len(partes) > 1 else "*").split(";") if p] or ["*"]
        patrones = [p for p in patrones if not _vetado(p)]
        if not patrones:
            continue
        modo = partes[2].strip().upper() if len(partes) > 2 else ""
        for base in expandir(partes[0], variables):
            # la parte fija (antes del primer comodín) también debe ser segura
            fija = (os.path.dirname(re.split(r"[*?]", base, maxsplit=1)[0])
                    if re.search(r"[*?]", base) else base)
            if segura(base, prohibidas) and segura(fija, prohibidas):
                salida.append((base, patrones, modo))
    return salida


def excludekeys(valores: list[str], variables=None) -> list[tuple[str, str, str]]:
    """ExcludeKey → (tipo FILE/PATH, ruta normalizada, patrón). REG se ignora."""
    salida = []
    for valor in valores:
        partes = valor.split("|")
        tipo = partes[0].strip().upper()
        if tipo not in ("FILE", "PATH") or len(partes) < 2:
            continue
        patron = partes[2] if len(partes) > 2 else "*"
        for r in expandir(partes[1], variables):
            salida.append((tipo, os.path.normcase(r.rstrip("\\")), patron.lower()))
    return salida


class Declarativa(Categoria):
    """Categoría descrita por FileKeys: archivos sueltos, recursivo o la carpeta entera."""

    def __init__(self, *a, claves_archivo=(), excluir=(), **k):
        super().__init__(*a, **k)
        self.claves_archivo = list(claves_archivo)
        self.excluir = list(excluir)
        self.cubiertas: tuple[str, ...] = ()     # carpetas que ya limpia otra categoría
        self.advertencia = ""                    # Warning= de winapp2: nunca en la tarea automática
        perfil = os.path.normcase(os.environ.get("USERPROFILE", "~")) + "\\"
        if not k.get("requiere_admin"):
            self.requiere_admin = any(not os.path.normcase(b).startswith(perfil)
                                      for b, _, _ in self.claves_archivo)

    def existe(self) -> bool:
        return True

    def _excluido(self, f: Path) -> bool:
        ruta = os.path.normcase(str(f))
        carpeta, nombre = os.path.split(ruta)
        for tipo, base, patron in self.excluir:
            if tipo == "PATH" and (ruta.startswith(base + "\\")) and fnmatch.fnmatch(nombre, patron):
                return True
            if tipo == "FILE" and carpeta == base and fnmatch.fnmatch(nombre, patron):
                return True
        return False

    def analizar(self) -> Analisis:
        a = Analisis()
        vistos: set[str] = set()
        prohibidas = _prohibidas()
        for base, patrones, modo in self.claves_archivo:
            for carpeta in glob.glob(base):
                if not os.path.isdir(carpeta) or not segura(carpeta, prohibidas):
                    continue
                if modo in ("RECURSE", "REMOVESELF"):
                    candidatos = _recorrer(Path(carpeta))
                else:
                    try:
                        candidatos = [Path(e.path) for e in os.scandir(carpeta)
                                      if e.is_file(follow_symlinks=False)]
                    except OSError:
                        continue
                for f in candidatos:
                    nombre = f.name.lower()
                    if not any(fnmatch.fnmatch(nombre, p.lower()) for p in patrones) or any(
                            fnmatch.fnmatch(nombre, v) for v in ARCHIVOS_VETADOS):
                        continue
                    clave = str(f).lower()
                    if clave in vistos or self._excluido(f) or (
                            self.cubiertas and clave.startswith(self.cubiertas)):
                        continue
                    try:
                        tam = f.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
                    vistos.add(clave)
                    a.archivos.append(f)
                    a.bytes += tam
        a.elementos = len(a.archivos)
        return a

    def limpiar(self, analisis: Analisis) -> Resultado:
        r = super().limpiar(analisis)
        if r.aviso and not r.borrados:
            return r
        for base, _, modo in self.claves_archivo:
            if modo not in ("RECURSE", "REMOVESELF"):
                continue
            for carpeta in glob.glob(base):
                if os.path.isdir(carpeta) and segura(carpeta):
                    _quitar_carpetas_vacias(Path(carpeta))
                    if modo == "REMOVESELF":
                        try:
                            os.rmdir(carpeta)        # solo si quedó vacía
                        except OSError:
                            pass
        return r


def _clave(nombre: str, prefijo: str) -> str:
    return prefijo + re.sub(r"[^a-z0-9]+", "_", nombre.lower()).strip("_")


def desde_winapp2(texto: str, variables=None, existe_reg=_registro_existe,
                  version=None) -> list[Categoria]:
    """Las entradas de winapp2 que aplican a esta PC y tocan al menos una ruta segura."""
    variables = variables if variables is not None else _variables()
    prohibidas = _prohibidas()
    salida, claves_vistas = [], set()
    for e in parsear(texto):
        c = e["claves"]
        if not c.get("filekey") or not detectada(c, variables, existe_reg, version):
            continue
        fk = filekeys(c["filekey"], variables, prohibidas)
        if not fk:
            continue
        nombre = e["nombre"].removesuffix("*").strip()
        if NOMBRES_VETADOS.search(nombre):
            continue
        clave = _clave(nombre, "w2_")
        if clave in claves_vistas:
            continue
        claves_vistas.add(clave)
        aviso = " ".join(c.get("warning", []))
        if not aviso and NOMBRES_DELICADOS.search(nombre):
            aviso = ("Borra datos de navegación o de sesión: puede cerrar tus sesiones o "
                     "quitar lo que las páginas guardan en la PC.")
        desc = ("De winapp2.ini (comunidad, CC BY-SA 4.0). Solo archivos, nunca el registro. "
                f"Borra {len(fk)} ubicación(es): " + "; ".join(b for b, _, _ in fk[:4])
                + (" …" if len(fk) > 4 else ""))
        if aviso:
            desc = "⚠ " + aviso + "\n\n" + desc
            nombre += " ⚠"
        cat = Declarativa(clave, nombre, desc, [], marcada=False, grupo=GRUPO, claves_archivo=fk,
                          excluir=excludekeys(c.get("excludekey", []), variables))
        cat.advertencia = aviso
        salida.append(cat)
    return sorted(salida, key=lambda x: x.nombre.lower())


def desde_json(datos: list, variables=None, existe_reg=_registro_existe) -> list[Categoria]:
    salida = []
    for d in datos if isinstance(datos, list) else []:
        if not isinstance(d, dict) or not d.get("nombre") or not d.get("archivos"):
            continue
        claves = {"detectfile": list(d.get("detectar", [])), "detect": list(d.get("registro", []))}
        if not detectada(claves, variables, existe_reg):
            continue
        fk = filekeys(list(d["archivos"]), variables)
        if not fk:
            continue
        salida.append(Declarativa(
            _clave(d["nombre"], "mio_"), d["nombre"],
            d.get("descripcion", "Limpiador escrito en limpiadores.json."), [],
            marcada=bool(d.get("marcada", False)), grupo=GRUPO_PROPIOS,
            procesos=tuple(d.get("procesos", ())), claves_archivo=fk,
            excluir=excludekeys(list(d.get("excluir", [])), variables)))
    return salida


def todas(cubiertas: list[str] = ()) -> list[Categoria]:
    """Las propias (limpiadores.json) y las de winapp2.ini, si están en la carpeta de datos.

    `cubiertas`: carpetas que ya vacía una categoría integrada; sus archivos no se cuentan dos veces.
    """
    salida: list[Categoria] = []
    try:
        salida += desde_json(json.loads(ruta_propios().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    try:
        salida += desde_winapp2(ruta_winapp2().read_text(encoding="utf-8", errors="replace"))
    except OSError:
        pass
    prefijos = tuple(os.path.normcase(os.path.normpath(c)).lower() + "\\" for c in cubiertas)
    for c in salida:
        c.cubiertas = prefijos
    return salida


def bajar_winapp2() -> tuple[int, str]:
    """Baja (o actualiza) winapp2.ini. Devuelve (entradas, versión)."""
    req = urllib.request.Request(URL_WINAPP2, headers={"User-Agent": "NightkeeperPC"})
    with urllib.request.urlopen(req, timeout=120) as r:
        datos = r.read()
    texto = datos.decode("utf-8", errors="replace")
    entradas = parsear(texto)
    if len(entradas) < 100:
        raise RuntimeError("El archivo bajado no parece winapp2.ini; no se guardó.")
    destino = ruta_winapp2()
    tmp = destino.with_suffix(".tmp")
    tmp.write_bytes(datos)
    os.replace(tmp, destino)
    m = re.search(r"Version:\s*(\S+)", texto[:500])
    return len(entradas), m.group(1) if m else "?"


def info_winapp2() -> str:
    p = ruta_winapp2()
    if not p.exists():
        return ""
    m = re.search(r"Version:\s*(\S+)", p.read_text(encoding="utf-8", errors="replace")[:500])
    return m.group(1) if m else "?"
