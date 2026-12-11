"""Cosas grandes que deja la programacion: dependencias de proyectos sin uso, compilados,
worktrees de git ya subidos y modelos de Hugging Face.

Nada viene marcado salvo lo que se regenera solo y es de proyectos sin tocar hace tiempo.
"""
from __future__ import annotations

import os
import shutil
import stat
import time
from dataclasses import dataclass
from pathlib import Path

from . import perfil, sistema

DIAS_VIEJO = 30
SALTAR = {"appdata", "windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
          ".git", ".cache", ".nuget", ".cargo", ".rustup", ".gradle", ".vscode", ".claude", "scoop",
          "node_modules", ".venv", "venv", "site-packages", "onedrive - personal"}
# carpeta pesada -> archivo que debe estar al lado para estar seguros de que es de un proyecto
DEPENDENCIAS = {
    "node_modules": ("package.json", "librerías de Node.js (node_modules)", "npm install"),
    ".venv": ("pyproject.toml|requirements.txt|setup.py|uv.lock", "librerías de Python (.venv)", "uv sync / pip install"),
    "venv": ("pyproject.toml|requirements.txt|setup.py", "librerías de Python (venv)", "pip install"),
    "target": ("Cargo.toml", "compilados de Rust", "cargo build"),
    "obj": ("*.csproj|*.fsproj|*.vbproj", "compilados de .NET", "dotnet build"),
    "bin": ("*.csproj|*.fsproj|*.vbproj", "compilados de .NET", "dotnet build"),
    ".next": ("package.json", "compilados de Next.js", "npm run build"),
    "build": ("build.gradle|build.gradle.kts", "compilados de Gradle", "gradle build"),
}


@dataclass
class Candidato:
    tipo: str            # "dependencias", "worktree", "modelo"
    ruta: str
    tamano: int
    proyecto: str
    detalle: str
    dias: int            # dias sin tocar el proyecto
    marcado: bool
    repo: str = ""       # para worktrees: el repositorio principal

    @property
    def clave(self) -> str:
        return f"proyecto|{self.tipo}|{self.ruta}".lower()


def tamano(ruta: Path) -> int:
    total, pila = 0, [ruta]
    while pila:
        try:
            with os.scandir(pila.pop()) as it:
                for e in it:
                    try:
                        if e.is_symlink() or e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            pila.append(Path(e.path))
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _hay(carpeta: Path, patrones: str) -> bool:
    return any(any(carpeta.glob(p)) for p in patrones.split("|"))


def _dias_sin_tocar(proyecto: Path, ignorar: str) -> int:
    """Dias desde el ultimo cambio en los archivos del proyecto (2 niveles, sin la carpeta pesada)."""
    ultimo = 0.0
    pila = [(proyecto, 0)]
    while pila:
        carpeta, nivel = pila.pop()
        try:
            with os.scandir(carpeta) as it:
                for e in it:
                    if e.name.lower() in (ignorar, ".git", "node_modules", ".venv", "target"):
                        continue
                    try:
                        st = e.stat(follow_symlinks=False)
                        ultimo = max(ultimo, st.st_mtime)
                        if e.is_dir(follow_symlinks=False) and nivel < 2:
                            pila.append((Path(e.path), nivel + 1))
                    except OSError:
                        continue
        except OSError:
            continue
    return int((time.time() - ultimo) / 86400) if ultimo else 9999


def raices() -> list[Path]:
    """Donde buscar proyectos: el perfil, Escritorio y Documentos (aunque esten en OneDrive)."""
    vistas, salida = set(), []
    for c in (Path(os.environ.get("USERPROFILE", "")), perfil.carpeta("Desktop"),
              perfil.carpeta("Documents"), Path(os.environ.get("USERPROFILE", "")) / "source"):
        k = str(c).lower()
        if c.is_dir() and k not in vistas:
            vistas.add(k)
            salida.append(c)
    return salida


def buscar(carpetas: list[Path] | None = None, avisar=lambda _: None, profundidad: int = 7) -> list[Candidato]:
    carpetas = carpetas or raices()
    encontrados: dict[str, Candidato] = {}
    repos: set[str] = set()
    for base in carpetas:
        avisar(f"Buscando proyectos en {base}…")
        pila = [(base, 0)]
        while pila:
            carpeta, nivel = pila.pop()
            try:
                entradas = list(os.scandir(carpeta))
            except OSError:
                continue
            nombres = {e.name.lower() for e in entradas}
            if ".git" in nombres:
                repos.add(str(carpeta))
            for e in entradas:
                try:
                    if not e.is_dir(follow_symlinks=False) or e.is_junction():
                        continue
                except OSError:
                    continue
                n = e.name.lower()
                if n in DEPENDENCIAS:
                    patron, que, como = DEPENDENCIAS[n]
                    if _hay(carpeta, patron) and e.path.lower() not in encontrados:
                        avisar(f"Midiendo {e.path}…")
                        dias = _dias_sin_tocar(carpeta, n)
                        t = tamano(Path(e.path))
                        if t >= 20 * 1024 ** 2:
                            encontrados[e.path.lower()] = Candidato(
                                "dependencias", e.path, t, carpeta.name,
                                f"{que} · se vuelven a crear con «{como}»", dias,
                                marcado=dias >= DIAS_VIEJO)
                    continue
                if n in SALTAR or n.startswith(".") and n not in (".claude",):
                    continue
                if nivel < profundidad:
                    pila.append((Path(e.path), nivel + 1))
    avisar("Revisando copias extra de repositorios (git worktree)…")
    for r in repos:
        for c in _worktrees(Path(r)):
            encontrados.setdefault(c.ruta.lower(), c)
    avisar("Revisando modelos de IA descargados (Hugging Face)…")
    for c in _modelos_hf():
        encontrados.setdefault(c.ruta.lower(), c)
    from .historial import conservados
    guardados = conservados()
    return sorted((c for c in encontrados.values() if c.clave not in guardados),
                  key=lambda c: -c.tamano)


# ---------------------------------------------------------------- git worktrees
def _git(repo: Path, *args, tiempo=60) -> tuple[int, str]:
    if not shutil.which("git"):
        return 1, ""
    return sistema.ejecutar(["git", "-C", str(repo), *args], tiempo)


def _worktrees(repo: Path) -> list[Candidato]:
    codigo, salida = _git(repo, "worktree", "list", "--porcelain")
    if codigo:
        return []
    rutas = [l[9:].strip() for l in salida.splitlines() if l.startswith("worktree ")]
    salida_c = []
    for ruta in rutas[1:]:                       # el primero es el repositorio principal
        p = Path(ruta)
        if not p.is_dir():
            continue
        _, cambios = _git(p, "status", "--porcelain")
        codigo_u, sin_subir = _git(p, "log", "--oneline", "@{u}..")
        if codigo_u:                              # sin rama remota: comparar con la principal
            _, sin_subir = _git(p, "log", "--oneline", "HEAD", "--not", "--remotes")
        pendientes = cambios.strip() != "" or sin_subir.strip() != ""
        detalle = ("tiene cambios sin commit o sin subir · no se toca" if pendientes
                   else "copia extra del repositorio, todo subido · se quita con «git worktree remove»")
        salida_c.append(Candidato("worktree", str(p), tamano(p), repo.name, detalle,
                                  _dias_sin_tocar(p, ".git"), marcado=False, repo=str(repo)))
        salida_c[-1].pendiente = pendientes   # type: ignore[attr-defined]
    return salida_c


# ---------------------------------------------------------------- Hugging Face
def _modelos_hf() -> list[Candidato]:
    hub = Path(os.environ.get("HF_HOME", Path(os.environ.get("USERPROFILE", "")) / ".cache" / "huggingface")) / "hub"
    salida = []
    if not hub.is_dir():
        return salida
    for d in hub.glob("models--*"):
        nombre = d.name[len("models--"):].replace("--", "/")
        try:
            dias = int((time.time() - max(f.stat().st_atime for f in d.rglob("*") if f.is_file())) / 86400)
        except (ValueError, OSError):
            dias = 0
        salida.append(Candidato("modelo", str(d), tamano(d), nombre,
                                "modelo de IA descargado (Hugging Face) · se vuelve a bajar si un programa "
                                "lo pide; revisa antes si algún proyecto lo usa", dias, marcado=False))
    return salida


# ---------------------------------------------------------------- borrar
def _forzar(funcion, ruta, _):
    os.chmod(ruta, stat.S_IWRITE)
    funcion(ruta)


def borrar(candidatos: list[Candidato], avisar=lambda _: None,
           modelos_definitivo: bool = False) -> tuple[int, list[str]]:
    """Borra de forma definitiva lo que se regenera (dependencias, compilados) y quita los worktrees
    con git. Los modelos de Hugging Face van a la papelera, salvo que se pida aparte
    (`modelos_definitivo`): son varios GB que hay que volver a bajar.

    Devuelve (bytes liberados de verdad, errores)."""
    liberado, errores = 0, []
    for c in candidatos:
        avisar(f"Borrando {c.ruta}…")
        if c.tipo == "worktree":
            if getattr(c, "pendiente", True):
                errores.append(f"{c.ruta}: tiene cambios sin subir; no se tocó")
                continue
            codigo, salida = _git(Path(c.repo), "worktree", "remove", c.ruta, tiempo=300)
            if codigo:
                errores.append(f"{c.ruta}: {salida.strip()[-200:]}")
                continue
        elif c.tipo == "modelo" and not modelos_definitivo:
            res = sistema.a_la_papelera([c.ruta])
            for ruta in res.sin_papelera:
                errores.append(f"{ruta}: no cabe en la Papelera o la unidad no tiene Papelera; no se tocó")
            if not res.ok:
                errores.append(f"{c.ruta}: Windows no pudo moverlo a la Papelera; puede estar abierto en otro programa")
        else:
            shutil.rmtree(c.ruta, onerror=_forzar)
            if Path(c.ruta).exists():
                errores.append(f"{c.ruta}: algunos archivos estaban en uso por otro programa y se quedaron")
        liberado += _liberado(c)
    return liberado, errores


def _liberado(c: Candidato) -> int:
    """Lo que de verdad se fue: el tamaño de antes menos lo que quedó."""
    p = Path(c.ruta)
    if not p.exists():
        return c.tamano
    return max(0, c.tamano - tamano(p))
