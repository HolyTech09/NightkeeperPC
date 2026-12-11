"""Archivos duplicados (idea de czkawka): mismo contenido en dos o mas lugares.

Por pasos, para no leer de mas: 1) se agrupan por tamano (solo los de 1 MB o mas); 2) dentro de
cada tamano, por un hash de los primeros y ultimos 64 KB; 3) solo los que siguen empatados se
leen completos (BLAKE2b). Dos archivos van al mismo grupo solo si su contenido es identico.

Cuidados:
- Los archivos de OneDrive que estan solo en la nube no se abren (abrirlos los descargaria).
- Los enlaces duros (el mismo archivo con dos nombres) no son duplicados: no ocupan doble.
- No se entra en carpetas de sistema, de programas ni de dependencias (node_modules, .git…).
- Nada se borra solo: se propone conservar uno por grupo y el resto va a la papelera.
"""
from __future__ import annotations

import hashlib
import os
import stat
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

MINIMO = 1024 * 1024
BLOQUE = 64 * 1024
# Solo en la nube (OneDrive y similares): RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE
EN_LA_NUBE = 0x400000 | 0x40000 | 0x1000
# Bit «name surrogate» del reparse tag: enlaces simbolicos, uniones y similares (apuntan a otro
# lugar). Los de OneDrive (IO_REPARSE_TAG_CLOUD_*) no lo tienen: son carpetas y archivos de verdad.
NAME_SURROGATE = 0x20000000
NO_ENTRAR = {"node_modules", ".git", ".svn", ".hg", "__pycache__", ".venv", "venv", "env",
             "site-packages", ".tox", ".gradle", ".m2", ".cargo", ".rustup", ".nuget", ".cache",
             "appdata", "$recycle.bin", "system volume information", "windows", "program files",
             "program files (x86)", "programdata", "$windows.~bt", "$windows.~ws", "windowsapps",
             ".idea", ".vs", "target", "build", "dist", "obj"}
PROGRAMA = (".dll", ".sys")
DESCARGAS = ("\\downloads\\", "\\descargas\\", "\\temp\\", "\\tmp\\", "\\desktop\\", "\\escritorio\\")


@dataclass
class Archivo:
    ruta: str
    tamano: int
    modificado: float
    marcado: bool = False          # True = se propone mandar a la papelera


@dataclass
class Grupo:
    tamano: int
    archivos: list[Archivo] = field(default_factory=list)

    @property
    def desperdicio(self) -> int:
        return self.tamano * (len(self.archivos) - 1)


def carpetas_personales() -> list[Path]:
    from .perfil import carpeta
    vistas, salida = set(), []
    for nombre in ("Documents", "Downloads", "Desktop", "Pictures", "Music", "Videos"):
        p = carpeta(nombre)
        clave = os.path.normcase(str(p))
        if p.is_dir() and clave not in vistas and p.parent != p:      # nunca un disco entero
            vistas.add(clave)
            salida.append(p)
    # carpetas dentro de otras (Escritorio dentro de OneDrive\Documentos, etc.) solo una vez
    return [p for p in salida if not any(p != q and str(p).lower().startswith(str(q).lower() + "\\")
                                         for q in salida)]


def _recorrer(carpetas: list[Path], minimo: int, avisar,
              programas: list[str]) -> dict[int, list[Archivo]]:
    por_tamano: dict[int, list[Archivo]] = defaultdict(list)
    pila = [str(c) for c in carpetas]
    vistas = 0
    while pila:
        actual = pila.pop()
        try:
            with os.scandir(actual) as it:
                entradas = list(it)
        except OSError:
            continue
        # carpeta de un programa o juego: sus archivos repetidos son a proposito (idiomas,
        # versiones) y borrarlos lo rompe. Se reconoce porque trae bibliotecas.
        if any(e.name.lower().endswith(PROGRAMA) for e in entradas):
            programas.append(actual)
            continue
        for e in entradas:
            try:
                st = e.stat(follow_symlinks=False)
                atrib = st.st_file_attributes
                if _es_enlace(e, st):
                    continue                          # enlaces y uniones: no se siguen
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() not in NO_ENTRAR and not e.name.startswith("$"):
                        pila.append(e.path)
                    continue
                if (st.st_size < minimo or atrib & EN_LA_NUBE or atrib & stat.FILE_ATTRIBUTE_SYSTEM
                        or not e.is_file(follow_symlinks=False)):
                    continue
                por_tamano[st.st_size].append(Archivo(e.path, st.st_size, st.st_mtime))
                vistas += 1
                if vistas % 2000 == 0:
                    avisar(f"Revisando archivos… {vistas:,}".replace(",", " "))
            except OSError:
                continue
    return por_tamano


def _es_enlace(e: os.DirEntry, st: os.stat_result) -> bool:
    """¿Apunta a otro lugar (enlace simbolico, union)? Los reparse points de OneDrive y otras
    nubes no cuentan: ahi viven las carpetas del usuario con la copia de seguridad activa."""
    if not st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    try:
        if e.is_symlink() or e.is_junction():
            return True
    except OSError:
        return True
    etiqueta = getattr(st, "st_reparse_tag", 0)
    return not etiqueta or bool(etiqueta & NAME_SURROGATE)


def _hash(ruta: str, tamano: int, completo: bool) -> bytes | None:
    h = hashlib.blake2b(digest_size=20)
    try:
        with open(ruta, "rb") as f:
            if not completo:
                h.update(f.read(BLOQUE))
                if tamano > 2 * BLOQUE:
                    f.seek(-BLOQUE, os.SEEK_END)
                    h.update(f.read(BLOQUE))
                return h.digest()
            while True:
                b = f.read(1024 * 1024)
                if not b:
                    break
                h.update(b)
        return h.digest()
    except OSError:
        return None


def _sin_enlaces(archivos: list[Archivo]) -> list[Archivo]:
    """Quita los enlaces duros repetidos (mismo archivo fisico): solo uno cuenta."""
    vistos, salida = set(), []
    for a in archivos:
        try:
            st = os.stat(a.ruta)
            clave = (st.st_dev, st.st_ino) if st.st_ino else a.ruta.lower()
        except OSError:
            continue
        if clave not in vistos:
            vistos.add(clave)
            salida.append(a)
    return salida


def _partir(archivos: list[Archivo], completo: bool) -> list[list[Archivo]]:
    grupos: dict[bytes, list[Archivo]] = defaultdict(list)
    for a in archivos:
        h = _hash(a.ruta, a.tamano, completo)
        if h is not None:
            grupos[h].append(a)
    return [g for g in grupos.values() if len(g) > 1]


def conservar(grupo: Grupo) -> Archivo:
    """El que se propone conservar: el que no esta en Descargas/Escritorio/Temp, luego el mas
    viejo (suele ser el original) y luego el de ruta mas corta."""
    def peso(a: Archivo):
        r = a.ruta.lower() + "\\"
        return (any(d in r for d in DESCARGAS), a.modificado, len(a.ruta), a.ruta.lower())
    return min(grupo.archivos, key=peso)


def buscar(carpetas: list[Path] | None = None, minimo: int = MINIMO,
           avisar=lambda _: None) -> list[Grupo]:
    """Grupos de duplicados, del que mas espacio desperdicia al que menos."""
    carpetas = carpetas or carpetas_personales()
    avisar("Revisando archivos…")
    programas: list[str] = []
    por_tamano = _recorrer(carpetas, minimo, avisar, programas)
    buscar.programas = programas          # carpetas de programas que no se revisaron
    candidatos = [v for v in por_tamano.values() if len(v) > 1]
    total = sum(len(v) for v in candidatos)
    hechos, grupos = 0, []
    for lista in sorted(candidatos, key=lambda v: -v[0].tamano):
        lista = _sin_enlaces(lista)
        if len(lista) < 2:
            continue
        for parcial in _partir(lista, completo=False):
            hechos += len(parcial)
            avisar(f"Comparando qué archivos son iguales… {hechos} de {total}")
            # si el archivo cabe en el hash parcial, ese hash ya es el del contenido completo
            iguales = [parcial] if parcial[0].tamano <= 2 * BLOQUE else _partir(parcial, completo=True)
            for g in iguales:
                grupo = Grupo(g[0].tamano, sorted(g, key=lambda a: a.ruta.lower()))
                queda = conservar(grupo)
                for a in grupo.archivos:
                    a.marcado = a is not queda
                grupos.append(grupo)
    grupos.sort(key=lambda g: -g.desperdicio)
    return grupos


def a_la_papelera(grupos: list[Grupo], elegidos: list[Archivo]) -> tuple[int, int, list[str]]:
    """Manda a la Papelera los elegidos, pero nunca todas las copias de un grupo, y solo si el
    archivo sigue igual que cuando se comparo. Devuelve (archivos, bytes, errores)."""
    from . import sistema
    elegidos_ids = {id(a) for a in elegidos}
    mandar, errores = [], []
    for g in grupos:
        quitar = [a for a in g.archivos if id(a) in elegidos_ids]
        if not quitar:
            continue
        if len(quitar) == len(g.archivos):
            errores.append(f"«{Path(g.archivos[0].ruta).name}»: estaban marcadas todas las copias; "
                           "se conservó una.")
            queda = conservar(g)
            quitar = [a for a in quitar if a is not queda]
        for a in quitar:
            try:
                st = os.stat(a.ruta)
            except OSError:
                continue
            if st.st_size != a.tamano or abs(st.st_mtime - a.modificado) > 2:
                errores.append(f"«{a.ruta}» cambió después de buscar; no se tocó.")
                continue
            mandar.append(a)
    if not mandar:
        return 0, 0, errores
    res = sistema.a_la_papelera([a.ruta for a in mandar])
    for ruta in getattr(res, "sin_papelera", []):
        errores.append(f"«{ruta}»: no cabe en la Papelera o la unidad no tiene Papelera; no se tocó.")
    if not getattr(res, "ok", res):
        errores.append("Windows no pudo mover algunos archivos a la Papelera; puede que estén abiertos en otro programa.")
    hechos = [a for a in mandar if not os.path.exists(a.ruta)]
    return len(hechos), sum(a.tamano for a in hechos), errores
