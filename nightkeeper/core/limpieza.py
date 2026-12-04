"""Limpieza: encuentra archivos que Windows y los programas vuelven a crear solos y los borra.

Cada categoria primero se analiza (cuanto ocupa) y solo se borra lo que el usuario marca.
Lo que esta en uso se salta sin error: se cuenta como «en uso».
"""
from __future__ import annotations

import glob
import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import sistema

LOCAL = os.environ.get("LOCALAPPDATA", "")
WINDIR = os.environ.get("WINDIR", r"C:\Windows")
PROGRAMDATA = os.environ.get("PROGRAMDATA", r"C:\ProgramData")


@dataclass
class Analisis:
    bytes: int = 0
    archivos: list[Path] = field(default_factory=list)
    elementos: int = 0
    aviso: str = ""


@dataclass
class Resultado:
    liberado: int = 0
    borrados: int = 0
    en_uso: int = 0
    aviso: str = ""


@dataclass
class Categoria:
    clave: str
    nombre: str
    descripcion: str
    # (patron, modo): modo "contenido" vacia las carpetas que coinciden; "archivos" borra
    # los archivos que coinciden con el patron.
    objetivos: list[tuple[str, str]] = field(default_factory=list)
    marcada: bool = True
    edad_minima_horas: float = 0.0       # no tocar lo creado o modificado hace menos de esto
    requiere_admin: bool = False
    antes: Callable[[], None] | None = None
    despues: Callable[[], None] | None = None
    grupo: str = "Windows"
    procesos: tuple[str, ...] = ()        # si alguno esta abierto, no se limpia
    opcional: bool = False                # se oculta si no existe en esta PC

    def existe(self) -> bool:
        if not self.opcional:
            return True
        return any(glob.glob(os.path.expandvars(p)) for p, _ in self.objetivos)

    def abiertos(self) -> list[str]:
        return abiertos(self.procesos)

    # ------------------------------------------------------------ analisis
    def analizar(self) -> Analisis:
        a = Analisis()
        limite = time.time() - self.edad_minima_horas * 3600
        vistos: set[str] = set()
        for patron, modo in self.objetivos:
            for coincidencia in glob.glob(os.path.expandvars(patron)):
                p = Path(coincidencia)
                if modo == "contenido":
                    archivos = _recorrer(p)
                else:
                    archivos = [p] if p.is_file() and not p.is_symlink() else []
                for f in archivos:
                    clave = str(f).lower()
                    if clave in vistos:
                        continue
                    try:
                        st = f.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if self.edad_minima_horas and _reciente(st, limite):
                        continue
                    vistos.add(clave)
                    a.archivos.append(f)
                    a.bytes += st.st_size
        a.elementos = len(a.archivos)
        return a

    # ------------------------------------------------------------ limpieza
    def limpiar(self, analisis: Analisis) -> Resultado:
        r = Resultado()
        abiertos_ = self.abiertos()
        if abiertos_:
            r.aviso = f"Está abierto {', '.join(abiertos_)}: ciérralo y vuelve a limpiar."
            return r
        if self.antes:
            try:
                self.antes()
            except Exception as e:     # noqa: BLE001
                r.aviso = str(e)
        try:
            for f in analisis.archivos:
                try:
                    tam = f.stat(follow_symlinks=False).st_size
                    _borrar(f)
                    r.liberado += tam
                    r.borrados += 1
                except FileNotFoundError:
                    pass
                except OSError:
                    r.en_uso += 1
            for patron, modo in self.objetivos:
                if modo == "contenido":
                    for base in glob.glob(os.path.expandvars(patron)):
                        _quitar_carpetas_vacias(Path(base), self.edad_minima_horas)
        finally:
            if self.despues:
                try:
                    self.despues()
                except Exception as e:     # noqa: BLE001
                    r.aviso = (r.aviso + "\n" + str(e)).strip()
        return r


def abiertos(nombres) -> list[str]:
    """De `nombres` (sin .exe), los programas que estan corriendo ahora."""
    if not nombres:
        return []
    _, salida = sistema.ejecutar(["tasklist", "/fo", "csv", "/nh"], 30)
    corriendo = {linea.split('","')[0].strip('"').lower().removesuffix(".exe")
                 for linea in salida.splitlines() if linea.startswith('"')}
    return sorted({n for n in nombres if n.lower() in corriendo})


def _recorrer(base: Path):
    """Todos los archivos bajo `base`, sin entrar en accesos directos de carpeta (junctions)."""
    pila = [base]
    while pila:
        carpeta = pila.pop()
        try:
            with os.scandir(carpeta) as it:
                for e in it:
                    try:
                        if e.is_symlink() or e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            pila.append(Path(e.path))
                        elif e.is_file(follow_symlinks=False):
                            yield Path(e.path)
                    except OSError:
                        continue
        except OSError:
            continue


def _creado(st: os.stat_result) -> float:
    """Fecha de creacion (en Windows, st_birthtime; si no existe, st_ctime)."""
    return getattr(st, "st_birthtime", st.st_ctime)


def _reciente(st: os.stat_result, limite: float) -> bool:
    """¿Se creo o modifico despues de `limite`? Lo recien extraido de un zip conserva su fecha de
    modificacion original (vieja), pero su fecha de creacion es de ahora."""
    return max(st.st_mtime, _creado(st)) > limite


def _borrar(f: Path) -> None:
    try:
        os.remove(f)
    except PermissionError:
        os.chmod(f, stat.S_IWRITE)       # quitar «solo lectura» y reintentar
        os.remove(f)


def _quitar_carpetas_vacias(base: Path, edad_minima_horas: float = 0.0) -> None:
    """Borra las subcarpetas vacias de `base` (nunca `base` misma). Con `edad_minima_horas`, no
    toca las creadas hace menos de eso: otro programa puede estar por usarlas. (Se mira la
    creacion y no la modificacion, que cambia al borrar lo de adentro.)"""
    limite = time.time() - edad_minima_horas * 3600
    for raiz, dirs, _ in os.walk(base, topdown=False):
        if Path(raiz) == base:
            continue
        try:
            if edad_minima_horas and _creado(os.stat(raiz)) > limite:
                continue
            if not os.listdir(raiz):
                os.rmdir(raiz)
        except OSError:
            pass


# ---------------------------------------------------------------- categorias especiales
class Papelera(Categoria):
    def analizar(self) -> Analisis:
        tam, n = sistema.papelera_info()
        return Analisis(bytes=tam, elementos=n)

    def limpiar(self, analisis: Analisis) -> Resultado:
        tam, n = sistema.papelera_info()
        ok = sistema.vaciar_papelera()
        return Resultado(liberado=tam if ok else 0, borrados=n if ok else 0,
                         aviso="" if ok else "Windows no dejó vaciar la papelera.")


class OptimizacionEntrega(Categoria):
    """Caché de «Optimización de distribución»: se borra con el comando oficial de Windows."""

    def limpiar(self, analisis: Analisis) -> Resultado:
        try:
            sistema.powershell("Delete-DeliveryOptimizationCache -Force", tiempo=300)
            return Resultado(liberado=analisis.bytes, borrados=len(analisis.archivos))
        except Exception:     # noqa: BLE001 - si el comando no existe, a mano
            return super().limpiar(analisis)


def _parar_windows_update() -> None:
    sistema.ejecutar(["net", "stop", "wuauserv", "/y"], tiempo=120)
    sistema.ejecutar(["net", "stop", "bits", "/y"], tiempo=120)


def _arrancar_windows_update() -> None:
    sistema.ejecutar(["net", "start", "bits"], tiempo=120)
    sistema.ejecutar(["net", "start", "wuauserv"], tiempo=120)


def _navegadores() -> list[tuple[str, str]]:
    objetivos = []
    for perfiles in (r"%LOCALAPPDATA%\Google\Chrome\User Data\*",
                     r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*",
                     r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\*",
                     r"%LOCALAPPDATA%\Vivaldi\User Data\*"):
        for sub in (r"Cache\Cache_Data", "Code Cache", "GPUCache", r"Service Worker\CacheStorage"):
            objetivos.append((perfiles + "\\" + sub, "contenido"))
    objetivos.append((r"%APPDATA%\Opera Software\Opera Stable\Cache", "contenido"))
    objetivos.append((r"%LOCALAPPDATA%\Opera Software\Opera Stable\Cache", "contenido"))
    objetivos.append((r"%LOCALAPPDATA%\Mozilla\Firefox\Profiles\*\cache2", "contenido"))
    return objetivos


class CacheConComando(Categoria):
    """Cache que su propia herramienta sabe podar (quita solo lo que ya no se usa)."""

    def __init__(self, *a, comando: list[str] | None = None, **k):
        super().__init__(*a, **k)
        self.comando = comando or []

    def limpiar(self, analisis: Analisis) -> Resultado:
        import shutil
        if self.comando and shutil.which(self.comando[0]):
            antes = analisis.bytes
            codigo, salida = sistema.ejecutar(self.comando, tiempo=900)
            despues = self.analizar().bytes
            return Resultado(liberado=max(0, antes - despues),
                             aviso="" if codigo == 0 else salida.strip()[-300:])
        return super().limpiar(analisis)       # la herramienta ya no esta: cache huerfana


_ELECTRON = ("Cache", "Code Cache", "GPUCache", "DawnGraphiteCache", "DawnWebGPUCache",
             "GrShaderCache", "ShaderCache")


def _electron(*bases: str) -> list[tuple[str, str]]:
    return [(b + "\\" + sub, "contenido") for b in bases for sub in _ELECTRON]


def _app(clave, nombre, procesos, *bases, extra=()) -> Categoria:
    return Categoria(clave, nombre, f"Caché de {nombre.split(' (')[0]}: se vuelve a crear sola. "
                     "No toca sesiones, mensajes ni configuración. La app debe estar cerrada.",
                     _electron(*bases) + list(extra), marcada=False, grupo="Apps",
                     procesos=tuple(procesos), opcional=True)


def _dev(clave, nombre, desc, *rutas, comando=None) -> Categoria:
    if comando:
        return CacheConComando(clave, nombre, desc, [(r, "contenido") for r in rutas],
                               marcada=False, grupo="Programación", opcional=True, comando=comando)
    return Categoria(clave, nombre, desc, [(r, "contenido") for r in rutas], marcada=False,
                     grupo="Programación", opcional=True)


def categorias_apps() -> list[Categoria]:
    L, R = "%LOCALAPPDATA%", "%APPDATA%"
    return [
        _app("app_claude", "Claude Desktop", ["claude"], L + r"\Claude-Data\*", R + r"\Claude",
             L + r"\Claude-Data\*\Partitions\launch-preview-*"),
        _app("app_discord", "Discord", ["Discord", "DiscordPTB", "DiscordCanary"],
             R + r"\discord", R + r"\discordptb", R + r"\discordcanary"),
        _app("app_teams", "Microsoft Teams", ["ms-teams", "Teams"], R + r"\Microsoft\Teams",
             L + r"\Packages\MSTeams_8wekyb3d8bbwe\LocalCache\Microsoft\MSTeams\EBWebView\*"),
        _app("app_slack", "Slack", ["slack"], R + r"\Slack"),
        _app("app_code", "Visual Studio Code", ["Code"], R + r"\Code",
             extra=[(R + r"\Code\CachedData", "contenido"),
                    (R + r"\Code\CachedExtensionVSIXs", "contenido")]),
        _app("app_cursor", "Cursor", ["Cursor"], R + r"\Cursor"),
        _app("app_postman", "Postman", ["Postman"], R + r"\Postman"),
        _app("app_notion", "Notion", ["Notion"], R + r"\Notion"),
        _app("app_spotify", "Spotify", ["Spotify"], extra=[(L + r"\Spotify\Data", "contenido")]),
        _app("app_steam", "Steam (páginas de la tienda)", ["steam", "steamwebhelper"],
             extra=[(L + r"\Steam\htmlcache", "contenido")]),
    ]


def categorias_dev() -> list[Categoria]:
    L, U = "%LOCALAPPDATA%", "%USERPROFILE%"
    volver = "Se vuelve a descargar sola cuando un proyecto la necesita."
    return [
        _dev("dev_npm", "npm", "Paquetes de Node.js descargados. " + volver, L + r"\npm-cache\_cacache"),
        _dev("dev_pnpm", "pnpm", "Almacén de paquetes de pnpm. Se poda: solo se quita lo que "
             "ningún proyecto usa.", L + r"\pnpm\store", comando=["pnpm", "store", "prune"]),
        _dev("dev_yarn", "Yarn", "Paquetes de Yarn. " + volver, L + r"\Yarn\Cache"),
        _dev("dev_pip", "pip", "Paquetes de Python descargados. " + volver, L + r"\pip\cache"),
        _dev("dev_uv", "uv", "Caché de uv (Python). Se poda: solo se quita lo que ya no usa "
             "ningún entorno.", L + r"\uv\cache", comando=["uv", "cache", "prune"]),
        _dev("dev_nuget", "NuGet (.NET)", "Paquetes de .NET. " + volver + " La siguiente "
             "compilación tarda más.", U + r"\.nuget\packages"),
        _dev("dev_cargo", "Cargo (Rust)", "Descargas del registro de Rust. " + volver,
             U + r"\.cargo\registry\cache", U + r"\.cargo\registry\src"),
        _dev("dev_gradle", "Gradle (Java/Android)", "Caché de Gradle. " + volver, U + r"\.gradle\caches"),
        _dev("dev_go", "Go", "Compilados de Go. Se regeneran al compilar.", L + r"\go-build"),
        _dev("dev_playwright", "Navegadores de Playwright", "Navegadores para pruebas "
             "automáticas. Se reinstalan con «playwright install».", L + r"\ms-playwright"),
        _dev("dev_puppeteer", "Navegadores de Puppeteer", "Chrome para pruebas automáticas. "
             + volver, U + r"\.cache\puppeteer", U + r"\.cache\chrome-devtools-mcp"),
    ]


CHROMIUM = [("chrome", "Chrome", r"%LOCALAPPDATA%\Google\Chrome\User Data"),
            ("edge", "Edge", r"%LOCALAPPDATA%\Microsoft\Edge\User Data"),
            ("brave", "Brave", r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data"),
            ("vivaldi", "Vivaldi", r"%LOCALAPPDATA%\Vivaldi\User Data")]
HISTORIAL = ("History", "History-journal", "Visited Links", "Top Sites", "Top Sites-journal",
             "Shortcuts", "Shortcuts-journal", "Network Action Predictor",
             "Network Action Predictor-journal")
COOKIES = (r"Network\Cookies", r"Network\Cookies-journal", "Cookies", "Cookies-journal")


def categorias_privacidad() -> list[Categoria]:
    """Historial y cookies de cada navegador. Nunca marcadas: las cookies cierran tus sesiones."""
    salida = []
    for clave, nombre, base in CHROMIUM:
        proceso = "msedge" if clave == "edge" else clave
        salida.append(Categoria(
            f"hist_{clave}", f"Historial de {nombre}",
            "Páginas visitadas y sugerencias de la barra de direcciones. No toca favoritos, "
            "contraseñas ni pestañas abiertas.",
            [(base + "\\*\\" + f, "archivos") for f in HISTORIAL],
            marcada=False, grupo="Navegadores", procesos=(proceso,), opcional=True))
        salida.append(Categoria(
            f"cookies_{clave}", f"Cookies de {nombre}",
            "Lo que usan las páginas para recordarte y rastrearte. Al borrarlas se cierran tus "
            "sesiones: tendrás que volver a iniciar sesión en todas las páginas.",
            [(base + "\\*\\" + f, "archivos") for f in COOKIES],
            marcada=False, grupo="Navegadores", procesos=(proceso,), opcional=True))
    salida.append(Categoria(
        "cookies_firefox", "Cookies de Firefox",
        "Al borrarlas se cierran tus sesiones. (El historial de Firefox vive junto con los "
        "favoritos, así que NightkeeperPC no lo toca: bórralo desde Firefox.)",
        [(r"%APPDATA%\Mozilla\Firefox\Profiles\*" + "\\" + f, "archivos")
         for f in ("cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm")],
        marcada=False, grupo="Navegadores", procesos=("firefox",), opcional=True))
    return salida


def todas(declarativas: bool = True) -> list[Categoria]:
    """Las de Windows, navegadores, apps y programacion que existen en esta PC, y despues las
    declarativas (limpiadores.json y winapp2.ini, si el usuario lo bajo)."""
    propias = [c for c in categorias() + categorias_privacidad() + categorias_apps()
               + categorias_dev() if c.existe()]
    if not declarativas:
        return propias
    from . import limpiadores
    cubiertas = [m for c in propias for p, modo in c.objetivos if modo == "contenido"
                 for m in glob.glob(os.path.expandvars(p))]
    try:
        return propias + limpiadores.todas(cubiertas)
    except Exception:      # noqa: BLE001 - un .ini roto no debe tumbar la limpieza
        return propias


def categorias() -> list[Categoria]:
    return [
        Categoria("temp_usuario", "Temporales de tu usuario",
                  "Archivos que los programas dejan en %TEMP%. Se respetan los de las últimas 2 horas.",
                  [(r"%TEMP%", "contenido")], edad_minima_horas=2),
        Categoria("temp_windows", "Temporales de Windows",
                  r"Carpeta C:\Windows\Temp. Se respetan los de las últimas 2 horas.",
                  [(WINDIR + r"\Temp", "contenido")], edad_minima_horas=2, requiere_admin=True),
        Categoria("windows_update", "Descargas de Windows Update",
                  "Actualizaciones ya instaladas que quedaron descargadas. Pausa Windows Update "
                  "mientras borra.",
                  [(WINDIR + r"\SoftwareDistribution\Download", "contenido")], requiere_admin=True,
                  antes=_parar_windows_update, despues=_arrancar_windows_update),
        OptimizacionEntrega(
            "entrega", "Caché de optimización de distribución",
            "Copias de actualizaciones que Windows comparte con otras PC. Se vuelve a crear sola.",
            [(WINDIR + r"\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows"
              r"\DeliveryOptimization\Cache", "contenido")], requiere_admin=True),
        Categoria("errores", "Informes de errores y volcados de memoria",
                  "Reportes que Windows guarda cuando algo se cierra solo o la PC se reinicia por error.",
                  [(r"%LOCALAPPDATA%\CrashDumps", "contenido"),
                   (PROGRAMDATA + r"\Microsoft\Windows\WER\ReportArchive", "contenido"),
                   (PROGRAMDATA + r"\Microsoft\Windows\WER\ReportQueue", "contenido"),
                   (r"%LOCALAPPDATA%\Microsoft\Windows\WER\ReportArchive", "contenido"),
                   (r"%LOCALAPPDATA%\Microsoft\Windows\WER\ReportQueue", "contenido"),
                   (WINDIR + r"\Minidump", "contenido"),
                   (WINDIR + r"\MEMORY.DMP", "archivos")]),
        Categoria("miniaturas", "Miniaturas del Explorador",
                  "Vistas previas de fotos y videos. Se vuelven a generar al abrir las carpetas. "
                  "Las que el Explorador tiene abiertas se saltan.",
                  [(r"%LOCALAPPDATA%\Microsoft\Windows\Explorer\thumbcache_*.db", "archivos"),
                   (r"%LOCALAPPDATA%\Microsoft\Windows\Explorer\iconcache_*.db", "archivos")]),
        Categoria("navegadores", "Caché de navegadores",
                  "Chrome, Edge, Brave, Vivaldi, Opera y Firefox. No borra contraseñas, historial ni "
                  "sesiones. Cierra el navegador para limpiar todo.",
                  _navegadores()),
        Categoria("sombreadores", "Caché de gráficos (sombreadores)",
                  "DirectX, NVIDIA y AMD. Se reconstruye sola, pero los juegos pueden tardar un poco "
                  "más en cargar la primera vez. Desmarcada de inicio.",
                  [(r"%LOCALAPPDATA%\D3DSCache", "contenido"),
                   (r"%LOCALAPPDATA%\NVIDIA\DXCache", "contenido"),
                   (r"%LOCALAPPDATA%\NVIDIA\GLCache", "contenido"),
                   (r"%LOCALAPPDATA%\AMD\DxCache", "contenido"),
                   (r"%LOCALAPPDATA%\AMD\DxcCache", "contenido")],
                  marcada=False),
        Categoria("prefetch", "Prefetch",
                  "Datos con los que Windows abre más rápido los programas. Se regeneran solos, "
                  "pero los programas abren un poco más lento la primera vez. Desmarcada de inicio.",
                  [(WINDIR + r"\Prefetch\*.pf", "archivos")], marcada=False, requiere_admin=True),
        Papelera("papelera", "Papelera de reciclaje",
                 "Vacía la papelera de todos los discos. Lo que se borre ya no se puede recuperar."),
    ]
