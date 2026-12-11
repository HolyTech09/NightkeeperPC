"""Iconos propios de programas, archivos y carpetas, para reconocerlos de un vistazo.

Dos formas de pedirlos:

    icono_de(fuente, nombre, tam=20) -> QIcon
        Al momento (bloquea lo que tarde en leerlo). Para uno o pocos iconos.

    pedir(destino, fuente, nombre, tam=20)
        Sin bloquear: pone ya el respaldo (o el icono si ya se leyó antes) y cambia al icono real
        cuando está listo. La lectura va en un hilo (QImage sí se puede hacer fuera del hilo de la
        interfaz) y la interfaz aplica los resultados en lotes chicos con un QTimer.
        `destino`: QTableWidgetItem, QListWidgetItem, QStandardItem, QTreeWidgetItem (columna 0) o
        (QTreeWidgetItem, columna), QLabel, botón, QAction, IconoApp o cualquier función f(QIcon).

`fuente` es un texto o varios en orden (se usa el primero que dé icono):
    - DisplayIcon del registro: «"C:\\...\\app.exe",0», «%ProgramFiles%\\App\\app.ico», índices
      negativos (id de recurso).
    - Ruta de un .exe, .dll, .ico, .lnk o cualquier archivo (icono del shell por extensión).
    - Ruta de una carpeta: el icono de carpeta (Espacio en disco).
    - «app:<carpeta de instalación>»: el .exe principal de esa carpeta, o el logo del
      AppxManifest.xml si es una app de la Tienda (Square44x44Logo de la escala más cercana).
    - None o "": respaldo.

Respaldo: mosaico redondeado con la inicial del nombre y un color estable sacado del nombre (los
mosaicos pastel del tema). Se recolorea al cambiar de modo como los demás iconos de efectos.

Caché en memoria (fuente + tamaño) y en disco (PNG en %LOCALAPPDATA%\\NightkeeperPC\\iconos, con
la fecha y el tamaño del archivo en la clave), así la segunda vez es instantáneo. Nada de esto
lanza excepciones a la interfaz: cualquier fallo da el respaldo.
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import zlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from . import efectos, tema

Fuente = str | Iterable[str] | None

_PALETA = ("MAR", "MENTA", "MIEL", "LILA", "ROSA")      # mosaicos del tema: (tinte, trazo)
_CON_ICONO = {".exe", ".dll", ".ico", ".icl", ".cpl", ".scr", ".ocx", ".mun"}
_NO_PRINCIPAL = re.compile(
    r"(?i)^(unins|uninstall|setup|install|update|updater|crash|report|helper|elevat|notif|"
    r"vc_?redist|dotnet|squirrel|maintenance|repair|bugreport|cefsharp|createdump|"
    r"dxwebsetup|nacl|notification|send|feedback|diag)")
_MAX_MEMORIA = 2000
_LOTE = 12                 # resultados aplicados por vuelta del QTimer
_INTERVALO = 15            # ms entre vueltas


# ================================================================ fuentes
def parsear_displayicon(valor: str | None) -> tuple[str, int] | None:
    """«"C:\\A B\\app.exe",-101» -> («C:\\A B\\app.exe», -101). Quita comillas, expande variables
    de entorno y separa el índice solo si lo que va tras la última coma es un número. None si
    viene vacío."""
    if not valor:
        return None
    v = str(valor).strip().strip("\x00").strip()
    if not v:
        return None
    indice = 0
    if v.startswith('"'):
        ruta, _, resto = v[1:].partition('"')
        m = re.match(r"\s*,\s*(-?\d+)", resto)
        if m:
            indice = int(m.group(1))
    else:
        ruta = v
        m = re.match(r"^(.*?)\s*,\s*(-?\d+)\s*$", v)
        if m:
            ruta, indice = m.group(1), int(m.group(2))
    ruta = os.path.expandvars(ruta.strip().strip('"').strip())
    return (ruta, indice) if ruta else None


def _lista_fuentes(fuente: Fuente) -> tuple[str, ...]:
    if not fuente:
        return ()
    if isinstance(fuente, str):
        # «a|b»: varias fuentes guardadas en un solo texto (actualizador.unir_fuentes)
        return tuple(f.strip() for f in fuente.split("|") if f.strip())
    try:
        return tuple(f.strip() for f in fuente if isinstance(f, str) and f.strip())
    except TypeError:
        return ()


def fuentes_programa(programa) -> tuple[str, ...]:
    """Fuentes de un desinstalador.Programa (o algo con nombre/icono/ubicacion)."""
    f = getattr(programa, "fuentes_icono", None)
    if f is not None:
        return tuple(f)
    icono, ubicacion = getattr(programa, "icono", ""), getattr(programa, "ubicacion", "")
    return tuple(x for x in (icono, f"app:{ubicacion}" if ubicacion else "") if x)


def _firma(ruta: str) -> str:
    try:
        st = os.stat(ruta)
        return f"{int(st.st_mtime)}-{st.st_size}"
    except OSError:
        return "x"


def _clave(fuentes: tuple[str, ...], px: int) -> str:
    return "|".join(f.lower() for f in fuentes) + f"@{px}"


# ================================================================ respaldo
def color_de(nombre: str) -> tuple[str, str]:
    """(tinte, letra) estable para `nombre`, de los mosaicos del tema en el modo actual."""
    n = (nombre or "").strip().lower()
    return getattr(tema, _PALETA[zlib.crc32(n.encode("utf-8")) % len(_PALETA)])


def inicial(nombre: str) -> str:
    for c in (nombre or "").strip():
        if c.isalnum():
            return c.upper()
    return "?"


def _pixmap_respaldo(letra: str, tinte: str, trazo: str, tam: int, dpr: float = 2.0) -> QPixmap:
    px = max(8, round(tam * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(tinte))
    radio = px * 0.28
    p.drawRoundedRect(QRectF(0, 0, px, px), radio, radio)
    p.setPen(QColor(trazo))
    p.setFont(tema.fuente(max(6, round(px * 0.52)), 600))
    p.drawText(QRectF(0, 0, px, px), Qt.AlignCenter, letra)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def _hacer_respaldo(letra: str, tinte: str, trazo: str, tam: int) -> QIcon:
    return QIcon(_pixmap_respaldo(letra, tinte, trazo, tam))


_respaldos: dict[tuple, QIcon] = {}


def respaldo(nombre: str, tam: int = 20) -> QIcon:
    """Mosaico con la inicial. Queda anotado en efectos para rehacerse con el modo nuevo."""
    tinte, trazo = color_de(nombre)
    letra = inicial(nombre)
    k = (letra, tinte, trazo, tam)
    ico = _respaldos.get(k)
    if ico is None:
        try:
            ico = efectos.recordar(_hacer_respaldo(letra, tinte, trazo, tam),
                                   _hacer_respaldo, letra, tinte, trazo, tam)
        except Exception:     # noqa: BLE001
            ico = QIcon()
        if len(_respaldos) > 500:
            _respaldos.clear()
        _respaldos[k] = ico
    return ico


# ================================================================ extracción (sirve en cualquier hilo)
def _win():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       ctypes.POINTER(wintypes.HICON), ctypes.POINTER(wintypes.UINT),
                                       wintypes.UINT, wintypes.UINT]
    u.PrivateExtractIconsW.restype = wintypes.UINT
    u.DestroyIcon.argtypes = [wintypes.HICON]
    return ctypes, wintypes, u


def _de_hicon(h: int) -> QImage | None:
    if not h:
        return None
    img = QImage.fromHICON(h)
    return None if img.isNull() else img.convertToFormat(QImage.Format_ARGB32_Premultiplied)


def _extraer_recurso(ruta: str, indice: int, px: int) -> QImage | None:
    """Icono `indice` de un .exe/.dll/.ico al tamaño pedido (Windows elige la imagen más
    parecida y la escala). Índice negativo = id de recurso."""
    ctypes, wintypes, u = _win()
    h = wintypes.HICON()
    ident = wintypes.UINT()
    n = u.PrivateExtractIconsW(ruta, indice, px, px, ctypes.byref(h), ctypes.byref(ident), 1, 0)
    if n in (0, 0xFFFFFFFF) or not h.value:
        return None
    try:
        return _de_hicon(h.value)
    finally:
        u.DestroyIcon(h)


_com = threading.local()


def _icono_shell(ruta: str, px: int, carpeta: bool = False, por_extension: bool = False) -> QImage | None:
    """Icono que Windows muestra para un archivo o carpeta (SHGetFileInfo)."""
    import ctypes
    from ctypes import wintypes

    class SHFILEINFOW(ctypes.Structure):
        _fields_ = [("hIcon", wintypes.HICON), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                    ("szDisplayName", ctypes.c_wchar * 260), ("szTypeName", ctypes.c_wchar * 80)]

    if not getattr(_com, "listo", False):
        try:
            ctypes.windll.ole32.CoInitializeEx(None, 2)     # apartamento, como pide el shell
        except Exception:     # noqa: BLE001
            pass
        _com.listo = True
    shell = ctypes.WinDLL("shell32")
    shell.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(SHFILEINFOW),
                                     wintypes.UINT, wintypes.UINT]
    shell.SHGetFileInfoW.restype = ctypes.c_size_t
    SHGFI_ICON, SHGFI_SMALL, SHGFI_ATTR = 0x100, 0x1, 0x10
    banderas = SHGFI_ICON | (SHGFI_SMALL if px <= 16 else 0)
    atributos = 0
    if por_extension or carpeta:
        banderas |= SHGFI_ATTR
        atributos = 0x10 if carpeta else 0x80
    info = SHFILEINFOW()
    if not shell.SHGetFileInfoW(ruta, atributos, ctypes.byref(info), ctypes.sizeof(info), banderas):
        return None
    try:
        return _de_hicon(info.hIcon)
    finally:
        if info.hIcon:
            ctypes.windll.user32.DestroyIcon(wintypes.HICON(info.hIcon))


def _qualificadores(nombre: str) -> dict[str, str]:
    return dict(m.groups() for m in re.finditer(r"(targetsize|scale|altform|contrast|theme)-([a-z0-9]+)",
                                                nombre.lower()))


def logo_tienda(carpeta: str, px: int = 44) -> str:
    """Ruta del PNG del logo chico de una app de la Tienda (Square44x44Logo, o el Logo del
    paquete), con la escala más cercana a `px`. "" si no hay."""
    manifiesto = Path(carpeta) / "AppxManifest.xml"
    try:
        texto = manifiesto.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    candidatos = re.findall(r'Square44x44Logo\s*=\s*"([^"]+)"', texto)
    candidatos += re.findall(r"<Logo>\s*([^<]+?)\s*</Logo>", texto)
    for rel in candidatos:
        base = Path(carpeta) / rel.replace("/", "\\")
        if not base.parent.is_dir():
            continue
        stem, ext = base.stem.lower(), base.suffix.lower()
        mejores: list[tuple[tuple, str]] = []
        try:
            entradas = list(os.scandir(base.parent))
        except OSError:
            continue
        for e in entradas:
            n = e.name.lower()
            if not (n.startswith(stem + ".") or n == stem + ext) or not n.endswith(ext):
                continue
            q = _qualificadores(n)
            if "contrast" in q:
                continue
            if "targetsize" in q and q["targetsize"].isdigit():
                tam = int(q["targetsize"])
            elif "scale" in q and q["scale"].isdigit():
                tam = round(44 * int(q["scale"]) / 100)
            else:
                tam = 44
            alt = q.get("altform", "")
            # sin placa (fondo transparente) primero; la variante «light» es para barras claras
            orden_alt = 0 if alt == "unplated" else 2 if alt == "lightunplated" else 1
            falta = 0 if tam >= px else 1
            mejores.append(((falta, orden_alt, abs(tam - px)), e.path))
        if mejores:
            return min(mejores)[1]
        if base.is_file():
            return str(base)
    return ""


def exe_principal(carpeta: str, nombre: str = "") -> str:
    """El .exe que más parece el programa dentro de su carpeta de instalación (y una subcarpeta
    abajo, como «app-1.2.3\\» o «bin\\»). Descarta desinstaladores, actualizadores y ayudantes."""
    c = candidatos_exe(carpeta, nombre)
    return c[0] if c else ""


def candidatos_exe(carpeta: str, nombre: str = "") -> list[str]:
    """Los .exe de la carpeta de instalación, del que más parece el programa al que menos."""
    base = Path(carpeta)
    if not base.is_dir():
        return []
    plano = re.sub(r"[^0-9a-z]+", "", (nombre or "").lower())
    palabras = [w for w in re.split(r"[^0-9a-z]+", (nombre or "").lower()) if len(w) >= 3]
    hallados: list[tuple[tuple, str]] = []

    def revisar(dir_: Path, hondo: int) -> None:
        try:
            entradas = list(os.scandir(dir_))[:400]
        except OSError:
            return
        subs = []
        for e in entradas:
            try:
                if e.is_file() and e.name.lower().endswith(".exe"):
                    stem = e.name[:-4].lower()
                    if _NO_PRINCIPAL.match(stem):
                        continue
                    s = re.sub(r"[^0-9a-z]+", "", stem)
                    if plano and (s == plano or (len(s) >= 3 and (s in plano or plano in s))):
                        puntos = 3
                    else:
                        puntos = sum(1 for w in palabras if w in stem)
                    hallados.append(((-puntos, hondo, -e.stat().st_size), e.path))
                elif hondo == 0 and e.is_dir() and not e.name.startswith((".", "_")):
                    subs.append(Path(e.path))
            except OSError:
                continue
        for s in subs[:30]:
            revisar(s, hondo + 1)

    revisar(base, 0)
    return [r for _, r in sorted(hallados)]


def _cargar_png(ruta: str, px: int) -> QImage | None:
    img = QImage(ruta)
    if img.isNull():
        return None
    if max(img.width(), img.height()) > px * 1.5:
        img = img.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def _una_fuente(fuente: str, nombre: str, px: int) -> QImage | None:
    """Imagen de una sola fuente, o None. Puede tardar (disco): se llama en el hilo."""
    if fuente.lower().startswith("app:"):
        carpeta = os.path.expandvars(fuente[4:].strip().strip('"'))
        if not carpeta or not os.path.isdir(carpeta):
            return None
        if os.path.isfile(os.path.join(carpeta, "AppxManifest.xml")):
            logo = logo_tienda(carpeta, px)
            return _cargar_png(logo, px) if logo else None
        for exe in candidatos_exe(carpeta, nombre)[:6]:     # algunos .exe no traen icono
            img = _extraer_recurso(exe, 0, px)
            if img is not None:
                return img
        return None
    d = parsear_displayicon(fuente)
    if d is None:
        return None
    ruta, indice = d
    if os.path.isdir(ruta):
        return _icono_shell(ruta, px, carpeta=True)
    ext = os.path.splitext(ruta)[1].lower()
    if not os.path.isfile(ruta):
        return None
    if ext in _CON_ICONO:
        return _extraer_recurso(ruta, indice, px)
    if ext in (".png", ".jpg", ".jpeg", ".bmp"):
        return _cargar_png(ruta, px)
    return _icono_shell(ruta, px, por_extension=ext not in (".lnk", ".url", ".appref-ms"))


def _extraer(fuentes: tuple[str, ...], nombre: str, px: int) -> QImage | None:
    """La primera fuente que dé icono. Se puede reemplazar en pruebas."""
    for f in fuentes:
        try:
            img = _una_fuente(f, nombre, px)
        except Exception:     # noqa: BLE001
            img = None
        if img is not None and not img.isNull():
            return img
    return None


# ================================================================ caché en disco
CARPETA_CACHE: Path | None = None       # None = %LOCALAPPDATA%\NightkeeperPC\iconos
_VACIO = "vacio"


def carpeta_cache() -> Path:
    if CARPETA_CACHE is not None:
        return Path(CARPETA_CACHE)
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "NightkeeperPC" / "iconos"


def _ruta_de_fuente(f: str) -> str:
    if f.lower().startswith("app:"):
        return os.path.expandvars(f[4:].strip().strip('"'))
    d = parsear_displayicon(f)
    return d[0] if d else ""


def _clave_disco(fuentes: tuple[str, ...], px: int) -> str | None:
    """Clave del PNG en disco, o None si no vale guardarlo (iconos por extensión: cambian con
    las asociaciones y salen rápido)."""
    partes = []
    for f in fuentes:
        ruta = _ruta_de_fuente(f)
        ext = os.path.splitext(ruta)[1].lower()
        if not f.lower().startswith("app:") and ext not in _CON_ICONO:
            return None
        partes.append(f"{f.lower()}#{_firma(ruta)}")
    return hashlib.sha1(("|".join(partes) + f"@{px}").encode("utf-8")).hexdigest()


def _leer_disco(clave: str) -> QImage | str | None:
    base = carpeta_cache()
    png = base / f"{clave}.png"
    if png.is_file():
        img = QImage(str(png))
        return None if img.isNull() else img
    if (base / f"{clave}.{_VACIO}").is_file():
        return _VACIO
    return None


def _guardar_disco(clave: str, img: QImage | None) -> None:
    try:
        base = carpeta_cache()
        base.mkdir(parents=True, exist_ok=True)
        if img is None:
            (base / f"{clave}.{_VACIO}").touch()
        else:
            tmp = base / f"{clave}.tmp.png"
            if img.save(str(tmp), "PNG"):
                os.replace(tmp, base / f"{clave}.png")
    except OSError:
        pass


def limpiar_cache_disco() -> int:
    """Borra los PNG guardados (solo los de esta carpeta). Devuelve cuántos archivos quitó."""
    n = 0
    try:
        for p in carpeta_cache().iterdir():
            if p.suffix in (".png", f".{_VACIO}"):
                p.unlink(missing_ok=True)
                n += 1
    except OSError:
        pass
    return n


def _trabajo(fuentes: tuple[str, ...], nombre: str, px: int) -> QImage | None:
    """Todo lo que puede tardar: caché en disco y extracción. Sin QPixmap (corre en el hilo)."""
    try:
        clave = _clave_disco(fuentes, px)
        if clave:
            hecho = _leer_disco(clave)
            if hecho == _VACIO:
                return None
            if isinstance(hecho, QImage):
                return hecho
        img = _extraer(fuentes, nombre, px)
        if clave:
            _guardar_disco(clave, img)
        return img
    except Exception:     # noqa: BLE001
        return None


# ================================================================ memoria (hilo de la interfaz)
_memoria: "OrderedDict[str, QIcon | None]" = OrderedDict()   # None = sin icono: va el respaldo


def _dpr() -> float:
    from PySide6.QtGui import QGuiApplication
    try:
        app = QGuiApplication.instance()
        pantalla = app.primaryScreen() if app else None
        return max(1.0, float(pantalla.devicePixelRatio())) if pantalla else 1.0
    except Exception:     # noqa: BLE001
        return 1.0


def _px(tam: int) -> int:
    return max(16, min(256, round(tam * _dpr())))


def _a_icono(img: QImage | None) -> QIcon | None:
    if img is None or img.isNull():
        return None
    try:
        return QIcon(QPixmap.fromImage(img))
    except Exception:     # noqa: BLE001
        return None


def _recordar_memoria(clave: str, ico: QIcon | None) -> None:
    _memoria[clave] = ico
    _memoria.move_to_end(clave)
    while len(_memoria) > _MAX_MEMORIA:
        _memoria.popitem(last=False)


def en_cache(fuente: Fuente, tam: int = 20) -> bool:
    fuentes = _lista_fuentes(fuente)
    return not fuentes or _clave(fuentes, _px(tam)) in _memoria


def icono_de(fuente: Fuente, nombre: str = "", tam: int = 20) -> QIcon:
    """Icono de `fuente` al momento (bloquea lo que tarde). Respaldo si no hay o falla."""
    try:
        fuentes = _lista_fuentes(fuente)
        if not fuentes:
            return respaldo(nombre, tam)
        px = _px(tam)
        clave = _clave(fuentes, px)
        if clave not in _memoria:
            _recordar_memoria(clave, _a_icono(_trabajo(fuentes, nombre, px)))
        return _memoria[clave] or respaldo(nombre, tam)
    except Exception:     # noqa: BLE001
        return respaldo(nombre, tam)


# ================================================================ pedir sin bloquear
def _aplicar(destino, ico: QIcon, tam: int, es_respaldo: bool = False) -> None:
    """Pone `ico` en `destino`. Si el destino ya no existe (fila borrada), no hace nada."""
    try:
        if isinstance(destino, tuple):
            item, col = destino
            item.setIcon(col, ico)
        elif isinstance(destino, IconoApp):
            destino.poner_icono(None if es_respaldo else ico)
        elif isinstance(destino, QLabel):
            destino.setPixmap(ico.pixmap(QSize(tam, tam)))
        elif hasattr(destino, "treeWidget"):            # QTreeWidgetItem: columna 0
            destino.setIcon(0, ico)
        elif hasattr(destino, "setIcon"):
            destino.setIcon(ico)
        elif callable(destino):
            destino(ico)
    except Exception:     # noqa: BLE001  (fila borrada, callback con error...)
        pass


class _Cola:
    """Trabajos en un hilo; resultados aplicados en la interfaz de a pocos con un QTimer."""

    def __init__(self):
        self.esperando: dict[str, list[tuple]] = {}   # clave -> [(destino, nombre, tam, respaldo)]
        self.listos: list[tuple[str, QImage | None]] = []
        self.candado = threading.Lock()
        self.hilos: ThreadPoolExecutor | None = None
        self.timer: QTimer | None = None

    def _arrancar_timer(self) -> None:
        if self.timer is None:
            self.timer = QTimer()
            self.timer.setInterval(_INTERVALO)
            self.timer.timeout.connect(self.vuelta)
        if not self.timer.isActive():
            self.timer.start()

    def pedir(self, clave: str, fuentes, nombre: str, px: int, destino, tam: int) -> None:
        nuevo = clave not in self.esperando
        self.esperando.setdefault(clave, []).append((destino, nombre, tam))
        if nuevo:
            if self.hilos is None:
                self.hilos = ThreadPoolExecutor(max_workers=2, thread_name_prefix="iconos")
            fut = self.hilos.submit(_trabajo, fuentes, nombre, px)
            fut.add_done_callback(lambda f, c=clave: self._terminado(c, f))
        self._arrancar_timer()

    def _terminado(self, clave: str, fut) -> None:      # en el hilo
        try:
            img = fut.result()
        except Exception:     # noqa: BLE001
            img = None
        with self.candado:
            self.listos.append((clave, img))

    def vuelta(self) -> None:
        with self.candado:
            lote, self.listos = self.listos[:_LOTE], self.listos[_LOTE:]
        for clave, img in lote:
            ico = _a_icono(img)
            _recordar_memoria(clave, ico)
            for destino, nombre, tam in self.esperando.pop(clave, []):
                if ico is not None:
                    _aplicar(destino, ico, tam)
        if not self.esperando and self.timer is not None:
            with self.candado:
                vacio = not self.listos
            if vacio:
                self.timer.stop()

    def pendientes(self) -> int:
        return len(self.esperando)


_cola = _Cola()


def pedir(destino, fuente: Fuente, nombre: str = "", tam: int = 20) -> None:
    """Pone el icono en `destino` sin bloquear: el respaldo (o el icono ya leído) de inmediato y
    el real cuando esté listo. No lanza excepciones."""
    try:
        fuentes = _lista_fuentes(fuente)
        px = _px(tam)
        clave = _clave(fuentes, px) if fuentes else ""
        if clave and clave in _memoria:
            ico = _memoria[clave]
            _aplicar(destino, ico or respaldo(nombre, tam), tam, es_respaldo=ico is None)
            return
        _aplicar(destino, respaldo(nombre, tam), tam, es_respaldo=True)
        if clave:
            _cola.pedir(clave, fuentes, nombre, px, destino, tam)
    except Exception:     # noqa: BLE001
        pass


def pendientes() -> int:
    """Iconos pedidos que siguen en camino (para pruebas)."""
    return _cola.pendientes()


def olvidar_memoria() -> None:
    _memoria.clear()


# ================================================================ widget
class IconoApp(QWidget):
    """Icono cuadrado para filas propias (p. ej. en lugar del MosaicoIcono de FilaLista). Pinta el
    respaldo con los colores del modo actual hasta que llega el icono real."""

    def __init__(self, fuente: Fuente = None, nombre: str = "", tam: int = 32, padre: QWidget | None = None):
        super().__init__(padre)
        self.tam = tam
        self.nombre = nombre
        self._icono: QIcon | None = None
        self.setFixedSize(tam, tam)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.cambiar(fuente, nombre)

    def cambiar(self, fuente: Fuente, nombre: str = "") -> None:
        self.nombre = nombre or self.nombre
        self._icono = None
        self.update()
        pedir(self, fuente, self.nombre, self.tam)

    def poner_icono(self, ico: QIcon | None) -> None:
        """None = respaldo, que se pinta en paintEvent con los colores del modo vigente."""
        self._icono = ico if ico is not None and not ico.isNull() else None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self._icono is not None:
            self._icono.paint(p, self.rect())
            return
        tinte, trazo = color_de(self.nombre)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tinte))
        r = QRectF(self.rect())
        p.drawRoundedRect(r, self.tam * 0.28, self.tam * 0.28)
        p.setPen(QColor(trazo))
        p.setFont(tema.fuente(max(6, round(self.tam * 0.52)), 600))
        p.drawText(r, Qt.AlignCenter, inicial(self.nombre))


__all__ = ["icono_de", "pedir", "respaldo", "IconoApp", "parsear_displayicon", "fuentes_programa",
           "exe_principal", "logo_tienda", "color_de", "inicial", "carpeta_cache", "limpiar_cache_disco",
           "pendientes", "en_cache"]
