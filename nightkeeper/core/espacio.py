"""Analizador de espacio (idea de WizTree / TreeSize): ¿qué me llena el disco?

Recorre un disco o una carpeta una sola vez, sin recursión (pila propia, para no topar con el
límite de Python en rutas muy hondas), y arma:
- el árbol de carpetas con su tamaño total, número de archivos y de subcarpetas;
- los archivos más grandes;
- los archivos grandes que no cambian desde hace meses (los «grandes y viejos»).

Cuidados:
- Solo lee. Lo único que borra es `a_la_papelera`, que pasa por la papelera de Windows y se
  niega con las carpetas del sistema, de programas y la raíz de los perfiles (`protegida`).
- No sigue enlaces simbólicos ni uniones (junctions): si no, una carpeta se contaría dos veces o
  el recorrido entraría en un ciclo. Los reparse points de OneDrive sí se recorren: son carpetas
  de verdad.
- Los archivos de OneDrive que están solo en la nube no ocupan disco: se cuentan aparte.
- Las carpetas sin permiso se saltan y se cuentan en `sin_acceso`.
- `os.scandir` en Windows ya trae tamaño, fechas y atributos de cada entrada: no hace una
  llamada al sistema por archivo, por eso es rápido.
- Los enlaces duros (WinSxS comparte archivos con System32) se cuentan en cada lugar donde
  aparecen, igual que el Explorador: la carpeta Windows puede verse más grande de lo que ocupa.
"""
from __future__ import annotations

import heapq
import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .duplicados import EN_LA_NUBE, _es_enlace

TOP_ARCHIVOS = 500                 # cuántos de los más grandes se guardan
MINIMO_VIEJO = 20 * 1024 * 1024    # los candidatos a «grandes y viejos» desde 20 MB
TOP_VIEJOS = 3000
MES = 30.44 * 24 * 3600
NO_ENTRAR = {"system volume information"}     # nunca deja leer y no se puede tocar

# archivos del sistema que se ven en la raíz y no se borran desde aquí
ARCHIVOS_SISTEMA = {"pagefile.sys", "hiberfil.sys", "swapfile.sys", "dumpstack.log",
                    "dumpstack.log.tmp"}


# ---------------------------------------------------------------- datos
@dataclass(eq=False)
class Nodo:
    """Una carpeta del árbol (o, con `sueltos=True`, los archivos sueltos de su carpeta padre)."""
    nombre: str
    ruta: str
    padre: "Nodo | None" = None
    tamano: int = 0                # todo lo de adentro, en bytes
    propio: int = 0                # solo los archivos de esta carpeta (sin subcarpetas)
    archivos: int = 0              # archivos de adentro (todas las subcarpetas)
    propios: int = 0               # archivos solo de esta carpeta
    carpetas: int = 0              # subcarpetas de adentro (todas)
    modificado: float = 0.0        # el cambio más reciente de un archivo de adentro
    sin_acceso: bool = False
    sueltos: bool = False
    hijos: list["Nodo"] = field(default_factory=list)
    fila: int = 0                  # su posición dentro de padre.hijos (para el modelo de Qt)

    def porcentaje(self) -> float:
        """Parte que ocupa dentro de su carpeta padre (0 a 100)."""
        if self.padre is None or self.padre.tamano <= 0:
            return 100.0
        return 100.0 * self.tamano / self.padre.tamano

    def ancestros(self) -> list["Nodo"]:
        r, n = [], self.padre
        while n is not None:
            r.append(n)
            n = n.padre
        return r


@dataclass
class Archivo:
    ruta: str
    tamano: int
    modificado: float              # el más reciente entre «modificado» y «creado aquí»

    @property
    def nombre(self) -> str:
        return os.path.basename(self.ruta)

    @property
    def carpeta(self) -> str:
        return os.path.dirname(self.ruta)


@dataclass
class Resultado:
    raiz: Nodo
    grandes: list[Archivo]          # de mayor a menor
    candidatos_viejos: list[Archivo]
    archivos: int = 0
    carpetas: int = 0
    sin_acceso: int = 0
    en_nube: int = 0                # bytes de OneDrive solo en la nube (no ocupan disco)
    segundos: float = 0.0
    cancelado: bool = False

    def viejos(self, meses: int, minimo: int, ahora: float | None = None) -> list[Archivo]:
        """Archivos de `minimo` bytes o más que no cambian desde hace `meses`, del más grande al
        más chico. No incluye lo que está en carpetas protegidas (no se podría borrar)."""
        limite = (ahora if ahora is not None else time.time()) - meses * MES
        motivo = protector()
        return [a for a in self.candidatos_viejos
                if a.tamano >= minimo and a.modificado <= limite and not motivo(a.ruta)]

    def quitar(self, ruta: str) -> bool:
        """Olvida un archivo o carpeta que ya no está (se mandó a la Papelera): descuenta su
        tamaño de sus carpetas y lo quita de las listas. Devuelve si lo encontró en el árbol."""
        clave = _clave(ruta)
        dentro = clave + "\\"
        quitados = [a for a in self.grandes if _clave(a.ruta) == clave or _clave(a.ruta).startswith(dentro)]
        self.grandes = [a for a in self.grandes if a not in quitados]
        viejos_q = [a for a in self.candidatos_viejos
                    if _clave(a.ruta) == clave or _clave(a.ruta).startswith(dentro)]
        self.candidatos_viejos = [a for a in self.candidatos_viejos if a not in viejos_q]

        nodo = buscar(self.raiz, ruta)
        if nodo is not None and not nodo.sueltos and nodo is not self.raiz:
            # una carpeta entera
            padre = nodo.padre
            for n in [padre, *padre.ancestros()]:
                n.tamano -= nodo.tamano
                n.archivos -= nodo.archivos
                n.carpetas -= nodo.carpetas + 1
            padre.hijos.remove(nodo)
            _renumerar(padre)
            self.archivos -= nodo.archivos
            self.carpetas -= nodo.carpetas + 1
            return True
        # un archivo: su carpeta es la del padre
        carpeta = buscar(self.raiz, os.path.dirname(ruta))
        if carpeta is None or carpeta.sueltos:
            return False
        tam = next((a.tamano for a in quitados + viejos_q if _clave(a.ruta) == clave), None)
        if tam is None:
            return False          # no se sabe su tamaño: no se toca el árbol
        for n in [carpeta, *carpeta.ancestros()]:
            n.tamano -= tam
            n.archivos -= 1
        carpeta.propio -= tam
        carpeta.propios -= 1
        self.archivos -= 1
        sueltos = next((h for h in carpeta.hijos if h.sueltos), None)
        if sueltos is not None:
            sueltos.tamano -= tam
            sueltos.archivos -= 1
            sueltos.propio, sueltos.propios = sueltos.tamano, sueltos.archivos
        return True


def _clave(ruta: str) -> str:
    return os.path.normcase(os.path.normpath(ruta)).rstrip("\\")


def _largo(ruta: str) -> str:
    """Nombre largo de una ruta con nombres cortos 8.3 («PROGRA~1» es «Program Files»): sin esto
    una ruta corta se saltaría las carpetas protegidas."""
    if "~" not in ruta:
        return ruta
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetLongPathNameW(str(ruta), buf, len(buf))
        return buf.value if 0 < n < len(buf) else ruta
    except Exception:     # noqa: BLE001 - fuera de Windows o ruta que ya no existe
        return ruta


def buscar(raiz: Nodo, ruta: str) -> Nodo | None:
    """La carpeta del árbol con esa ruta (None si no está)."""
    objetivo = _clave(ruta)
    base = _clave(raiz.ruta)
    if objetivo == base:
        return raiz
    if not objetivo.startswith(base + "\\") and not (base.endswith(":") and objetivo.startswith(base)):
        return None
    resto = objetivo[len(base):].strip("\\")
    nodo = raiz
    for parte in resto.split("\\"):
        nodo = next((h for h in nodo.hijos if not h.sueltos and os.path.normcase(h.nombre) == parte), None)
        if nodo is None:
            return None
    return nodo


def _renumerar(nodo: Nodo) -> None:
    for i, h in enumerate(nodo.hijos):
        h.fila = i


# ---------------------------------------------------------------- recorrido
def analizar(origen: str | Path, avisar: Callable[[dict], None] = lambda _: None,
             cancelado: Callable[[], bool] = lambda: False,
             cada: float = 0.15) -> Resultado:
    """Recorre `origen` (un disco «C:\\» o una carpeta). `avisar` recibe cada `cada` segundos
    {"archivos", "carpetas", "bytes", "actual"}; si `cancelado()` se vuelve verdadero, para y
    devuelve lo que llevaba con `cancelado=True`."""
    inicio = time.perf_counter()
    origen = _largo(os.path.abspath(str(origen)))
    if len(origen) == 2 and origen.endswith(":"):
        origen += "\\"
    raiz = Nodo(_nombre_de(origen), origen)
    todos = [raiz]                      # en orden de descubrimiento: el padre siempre va antes
    pila = [raiz]
    grandes: list[tuple[int, str, float]] = []      # montículo de mínimos con los N más grandes
    viejos: list[tuple[int, str, float]] = []
    n_arch = sin_acceso = en_nube = total = 0
    ultimo = 0.0
    cortado = False

    while pila:
        if cancelado():
            cortado = True
            break
        nodo = pila.pop()
        try:
            with os.scandir(nodo.ruta) as it:
                entradas = list(it)
        except OSError:
            nodo.sin_acceso = True
            sin_acceso += 1
            continue
        for e in entradas:
            try:
                st = e.stat(follow_symlinks=False)
                if _es_enlace(e, st):
                    continue                    # enlaces y uniones: no se siguen ni se cuentan
                if stat.S_ISDIR(st.st_mode):
                    if e.name.lower() in NO_ENTRAR:
                        continue
                    hijo = Nodo(e.name, e.path, nodo)
                    nodo.hijos.append(hijo)
                    todos.append(hijo)
                    pila.append(hijo)
                    continue
                if st.st_file_attributes & EN_LA_NUBE:
                    en_nube += st.st_size
                    continue
                tam = st.st_size
                cuando = max(st.st_mtime, getattr(st, "st_birthtime", 0.0) or 0.0)
                nodo.propio += tam
                nodo.propios += 1
                if cuando > nodo.modificado:
                    nodo.modificado = cuando
                n_arch += 1
                total += tam
                _guardar(grandes, TOP_ARCHIVOS, tam, e.path, cuando)
                if tam >= MINIMO_VIEJO:
                    _guardar(viejos, TOP_VIEJOS, tam, e.path, cuando)
            except OSError:
                continue
        ahora = time.perf_counter()
        if ahora - ultimo >= cada:
            ultimo = ahora
            avisar({"archivos": n_arch, "carpetas": len(todos) - 1, "bytes": total,
                    "actual": nodo.ruta})

    # de las hojas a la raíz: cada carpeta suma lo suyo al padre
    for nodo in reversed(todos):
        nodo.tamano += nodo.propio
        nodo.archivos += nodo.propios
        p = nodo.padre
        if p is not None:
            p.tamano += nodo.tamano
            p.archivos += nodo.archivos
            p.carpetas += nodo.carpetas + 1
            if nodo.modificado > p.modificado:
                p.modificado = nodo.modificado
    for nodo in todos:
        if nodo.hijos and nodo.propio > 0:
            nodo.hijos.append(Nodo(_texto_sueltos(nodo.propios), nodo.ruta, nodo, tamano=nodo.propio,
                                   propio=nodo.propio, archivos=nodo.propios, propios=nodo.propios,
                                   modificado=nodo.modificado, sueltos=True))
        if nodo.hijos:
            nodo.hijos.sort(key=lambda h: (-h.tamano, h.nombre.lower()))
            _renumerar(nodo)

    return Resultado(
        raiz=raiz,
        grandes=_ordenados(grandes),
        candidatos_viejos=_ordenados(viejos),
        archivos=n_arch, carpetas=len(todos) - 1, sin_acceso=sin_acceso, en_nube=en_nube,
        segundos=time.perf_counter() - inicio, cancelado=cortado)


def _guardar(monton: list, limite: int, tam: int, ruta: str, cuando: float) -> None:
    if len(monton) < limite:
        heapq.heappush(monton, (tam, ruta, cuando))
    elif tam > monton[0][0]:
        heapq.heapreplace(monton, (tam, ruta, cuando))


def _ordenados(monton: list) -> list[Archivo]:
    return [Archivo(r, t, c) for t, r, c in sorted(monton, key=lambda x: (-x[0], x[1].lower()))]


def _nombre_de(ruta: str) -> str:
    nombre = os.path.basename(ruta.rstrip("\\"))
    return nombre or ruta.rstrip("\\")         # «C:» para la raíz de un disco


def _texto_sueltos(n: int) -> str:
    return "1 archivo suelto" if n == 1 else f"{n:,} archivos sueltos".replace(",", " ")


# ---------------------------------------------------------------- qué no se toca
def _rutas_sistema() -> list[str]:
    env = os.environ
    raiz_sis = env.get("SystemDrive", "C:") + "\\"
    rutas = [env.get("SystemRoot") or env.get("windir") or raiz_sis + "Windows",
             env.get("ProgramFiles") or raiz_sis + "Program Files",
             env.get("ProgramFiles(x86)") or raiz_sis + "Program Files (x86)",
             env.get("ProgramW6432") or "",
             env.get("ProgramData") or raiz_sis + "ProgramData",
             raiz_sis + "Recovery", raiz_sis + "$Recycle.Bin", raiz_sis + "System Volume Information",
             raiz_sis + "$WinREAgent", raiz_sis + "$Windows.~BT", raiz_sis + "$Windows.~WS"]
    return [_clave(r) for r in rutas if r]


def _perfiles() -> tuple[str, str]:
    """(carpeta del perfil del usuario, carpeta que tiene a todos los perfiles: C:\\Users)."""
    perfil = os.environ.get("USERPROFILE") or str(Path.home())
    return _clave(perfil), _clave(os.path.dirname(perfil.rstrip("\\")))


def _carpetas_usuario(perfil: str) -> set[str]:
    """Las carpetas de primer nivel del usuario (Documentos, Escritorio…): borrarlas enteras es
    demasiado. Su contenido sí se puede mandar a la Papelera."""
    nombres = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "AppData",
               "OneDrive", "Favorites", "Contacts", "Links", "Saved Games", "Searches")
    r = {_clave(os.path.join(perfil, n)) for n in nombres}
    for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial", "APPDATA", "LOCALAPPDATA"):
        if os.environ.get(v):
            r.add(_clave(os.environ[v]))
    try:
        from .perfil import carpeta
        for n in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
            r.add(_clave(str(carpeta(n))))
    except Exception:     # noqa: BLE001 - sin registro (pruebas) basta con los nombres de arriba
        pass
    return r


@dataclass
class _Reglas:
    sistema: list[str]
    perfil: str
    usuarios: str
    principales: set[str]
    propias: list[str]


def _reglas() -> _Reglas:
    perfil, usuarios = _perfiles()
    # las carpetas de NightkeeperPC (respaldos de registro y de drivers); sin carpeta_datos(),
    # que la crearía
    propias = [os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(perfil, "AppData", "Local"),
                            "NightkeeperPC"),
               os.path.join(perfil, "Documents", "NightkeeperPC")]
    try:
        from .perfil import carpeta
        propias.append(str(carpeta("Documents") / "NightkeeperPC"))
    except Exception:     # noqa: BLE001
        pass
    return _Reglas(_rutas_sistema(), perfil, usuarios, _carpetas_usuario(perfil),
                   [_clave(p) for p in propias])


def protegida(ruta: str | Path) -> str:
    """Por qué NO se debe mandar a la Papelera desde aquí ("" si se puede)."""
    return _motivo(ruta, _reglas(), {})


def protector() -> Callable[[str | Path], str]:
    """Como `protegida`, pero lee las carpetas una sola vez (para revisar cientos de rutas)."""
    reglas, reales = _reglas(), {}
    return lambda ruta: _motivo(ruta, reglas, reales)


def _real(c: str, reales: dict[str, str]) -> str:
    """La ruta de verdad de `c` si su carpeta pasa por un enlace o una unión (p. ej. una carpeta
    «D:\\atajo» que apunta a C:\\ProgramData). Resuelve la carpeta, no el archivo: el analizador
    no sigue enlaces, así que lo que se elige nunca es un enlace."""
    padre = _clave(os.path.dirname(c))          # «c:» para la raíz (como lo deja _clave)
    if padre not in reales:
        try:
            reales[padre] = _clave(os.path.realpath(os.path.dirname(c)))
        except (OSError, ValueError):
            reales[padre] = padre
    real = reales[padre]
    if real != padre:
        real = _clave(os.path.join(real + ("\\" if real.endswith(":") else ""), os.path.basename(c)))
    else:
        real = c
    if _es_union(real):            # la ruta misma es un enlace: cuenta a donde apunta
        try:
            return _clave(os.path.realpath(real))
        except (OSError, ValueError):
            return real
    return real


def _es_union(ruta: str) -> bool:
    try:
        return os.path.islink(ruta) or os.path.isjunction(ruta)
    except (OSError, ValueError):
        return False


def _motivo(ruta: str | Path, r: _Reglas, reales: dict[str, str]) -> str:
    c = _clave(_largo(str(ruta)))
    motivo = _motivo_clave(c, r)
    if motivo or not c:
        return motivo
    real = _real(c, reales)
    return _motivo_clave(real, r) if real != c else ""


# en cualquier disco: la papelera, las instantáneas y los registros de usuario (NTUSER.DAT de
# otro perfil no está abierto y se podría mover, y ese perfil ya no entraría)
_RAIZ_DISCO = {"$recycle.bin", "system volume information"}
_REGISTRO_USUARIO = ("ntuser.dat", "ntuser.ini", "ntuser.pol", "usrclass.dat")


def _motivo_clave(c: str, r: _Reglas) -> str:
    if not c or (len(c) <= 3 and c[1:2] == ":"):
        return "Disco completo."
    nombre = os.path.basename(c)
    if nombre in ARCHIVOS_SISTEMA:
        return "Archivo que Windows usa como memoria extra o para hibernar (pagefile, hiberfil)."
    if nombre.startswith(_REGISTRO_USUARIO):
        return "Guarda la configuración de una cuenta de usuario (registro). Sin él, esa cuenta no entra."
    if c[1:3] == ":\\" and c[3:].split("\\", 1)[0] in _RAIZ_DISCO:
        return "Papelera o carpeta interna de Windows en este disco."
    for s in r.sistema:
        if c == s or c.startswith(s + "\\"):
            return "Carpeta de Windows o de programas instalados. Para eso están Limpieza y Desinstalador."
    if c == r.usuarios or os.path.dirname(c) == r.usuarios:
        return "Carpeta completa de una cuenta de usuario."
    if c == r.perfil or r.perfil.startswith(c + "\\"):
        return "Tu carpeta de usuario o una carpeta que la contiene."
    if c in r.principales:
        return "Carpeta principal (Documentos, Descargas…). Lo que tiene adentro sí se puede quitar."
    for p in r.propias:
        if c == p or p.startswith(c + "\\"):
            return "Carpeta de NightkeeperPC o una que la contiene. Ahí están los respaldos."
    return ""


# ---------------------------------------------------------------- discos
@dataclass
class Disco:
    raiz: str           # «C:\»
    etiqueta: str
    total: int
    libre: int
    extraible: bool

    @property
    def usado(self) -> int:
        return max(0, self.total - self.libre)


def discos() -> list[Disco]:
    """Discos locales (fijos y USB) con su espacio. No toca unidades de red ni lectores vacíos."""
    import ctypes
    import shutil
    k32 = ctypes.windll.kernel32
    try:
        letras = os.listdrives()
    except AttributeError:      # Python < 3.12
        letras = [f"{chr(c)}:\\" for c in range(65, 91) if os.path.exists(f"{chr(c)}:\\")]
    salida = []
    for raiz in letras:
        tipo = int(k32.GetDriveTypeW(raiz))
        if tipo not in (2, 3):         # 2 = extraíble, 3 = fijo
            continue
        try:
            uso = shutil.disk_usage(raiz)
        except OSError:
            continue
        nombre = ctypes.create_unicode_buffer(261)
        k32.GetVolumeInformationW(raiz, nombre, 261, None, None, None, None, 0)
        salida.append(Disco(raiz, nombre.value, uso.total, uso.free, tipo == 2))
    return salida
