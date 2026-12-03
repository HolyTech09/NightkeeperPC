"""Actualizador de programas con winget (el gestor de paquetes que ya trae Windows)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import historial, sistema

# Programas donde subir de version mayor puede borrar datos o cambiar mucho: se proponen desmarcados.
CUIDADO = {
    "redhat.podman": "Subir de versión mayor recrea la máquina de Podman y borra sus contenedores y volúmenes. Respalda antes.",
    "docker.dockerdesktop": "Las versiones mayores pueden pedir recrear los datos de Docker. Respalda tus volúmenes antes.",
    "python.python": "Una versión nueva de Python puede dejar sin paquetes a tus entornos.",
}


@dataclass
class Actualizacion:
    nombre: str
    id: str
    version: str
    disponible: str
    marcado: bool = True
    aviso: str = ""
    usuario: bool = False    # instalado solo para el usuario de la sesion (no para quien abrio la app)

    @property
    def clave(self) -> str:
        return f"winget|{self.id}".lower()


def disponible() -> bool:
    return bool(shutil.which("winget"))


def _mayor(v: str) -> str:
    m = re.match(r"\D*(\d+)", v)
    return m.group(1) if m else ""


def _tabla(salida: str) -> list[list[str]]:
    """Convierte la tabla de texto de winget en filas, usando las posiciones del encabezado."""
    lineas = [l.split("\r")[-1].rstrip() for l in salida.replace("\r\n", "\n").split("\n")]
    for i in range(1, len(lineas)):
        if re.fullmatch(r"-{20,}", lineas[i].strip()):
            cab = lineas[i - 1]
            if not cab.strip():
                continue
            inicios = [m.start() for m in re.finditer(r"\S+", cab)]
            filas = []
            for l in lineas[i + 1:]:
                if not l.strip():
                    if filas:
                        break
                    continue
                if len(inicios) < 2 or len(l) <= inicios[1] or l[inicios[1] - 1] != " ":
                    if filas:       # pie («27 actualizaciones disponibles.»): texto corrido
                        break
                    continue
                # en `winget list` los programas sin origen (MSIX, instalados a mano) no llegan a
                # la última columna: siguen siendo filas, no el final de la tabla
                cortes = inicios + [len(l)]
                filas.append([l[cortes[j]:cortes[j + 1]].strip() for j in range(len(inicios))])
            return filas
    return []


# ---------------------------------------------------------------- politicas
# Ideas de Winget-AutoUpdate (listas con comodines, no correr con conexion medida) y UniGetUI
# (saltar una version concreta). Se guardan en actualizador.json.
POLITICAS = {"bloquear": [], "solo": [], "saltar": {}, "automatico": False, "medida": True}


def _ruta_politicas():
    return sistema.carpeta_datos() / "actualizador.json"


def politicas() -> dict:
    import json
    try:
        with open(_ruta_politicas(), encoding="utf-8") as f:
            return {**POLITICAS, **json.load(f)}
    except (OSError, ValueError):
        return {**POLITICAS, "saltar": {}}


def guardar_politicas(p: dict) -> None:
    import json
    with open(_ruta_politicas(), "w", encoding="utf-8") as f:
        json.dump(p, f, indent=1, ensure_ascii=False)


def coincide(a: Actualizacion, patrones: list[str]) -> bool:
    """Comodines estilo Windows (* y ?) contra el id o el nombre, sin importar mayusculas."""
    from fnmatch import fnmatch
    return any(fnmatch(a.id.lower(), p.strip().lower()) or fnmatch(a.nombre.lower(), p.strip().lower())
               for p in patrones if p.strip())


def filtrar(lista: list[Actualizacion], pol: dict) -> list[Actualizacion]:
    """Quita lo bloqueado y las versiones saltadas (vuelven a salir cuando hay otra mas nueva)."""
    saltar = {k.lower(): v for k, v in (pol.get("saltar") or {}).items()}
    return [a for a in lista if not coincide(a, pol.get("bloquear") or [])
            and saltar.get(a.id.lower()) != a.disponible]


def saltar_version(lista: list[Actualizacion]) -> None:
    pol = politicas()
    pol["saltar"] = {**(pol.get("saltar") or {}), **{a.id: a.disponible for a in lista}}
    guardar_politicas(pol)


def conexion_medida() -> bool | None:
    """True si la conexion a internet es medida (datos del celular, plan con limite). None si no
    se pudo saber."""
    try:
        r = sistema.powershell(
            "[void][Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,"
            "ContentType=WindowsRuntime];"
            "$p=[Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile();"
            "if($p){$c=$p.GetConnectionCost(); \"$($c.NetworkCostType)|$($c.Roaming)|$($c.OverDataLimit)\"}"
            "else{'sin'}", 60).strip()
    except Exception:     # noqa: BLE001
        return None
    if r == "sin":
        return None
    tipo, roaming, limite = (r.split("|") + ["", "", ""])[:3]
    return tipo.lower() not in ("unrestricted", "unknown") or roaming == "True" or limite == "True"


def _abierto(a: Actualizacion) -> bool:
    from . import limpieza
    nombres = {a.id.split(".")[-1], a.nombre.split()[0]} - {""}
    return bool(limpieza.abiertos(tuple(nombres)))


def automaticas(lista: list[Actualizacion], pol: dict) -> list[Actualizacion]:
    """Las que el mantenimiento puede actualizar sin preguntar: sin aviso (nada de versiones
    mayores delicadas), permitidas por la lista «solo» si hay, y con el programa cerrado. Sin nadie
    mirando, tampoco versiones mayores de ningun programa (2.x -> 3.x suele cambiar mucho)."""
    solo = pol.get("solo") or []
    return [a for a in lista if a.marcado and not a.aviso and (not solo or coincide(a, solo))
            and _mayor(a.version) == _mayor(a.disponible) and not _abierto(a)]


def correr_automatico() -> dict:
    """Lo llama la limpieza programada. Devuelve un resumen para la bitacora."""
    import json
    import time
    pol = politicas()
    if not pol.get("automatico") or not disponible():
        return {}
    if pol.get("medida", True) and conexion_medida():
        r = {"pospuesta": "conexión medida"}
    else:
        lista = automaticas(buscar(), pol)
        res = actualizar(lista)
        r = {"actualizados": [a.id for a, ok, _ in res if ok],
             "fallidos": {a.id: t for a, ok, t in res if not ok}}
    try:
        with open(sistema.carpeta_datos() / "actualizaciones.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), **r}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return r


def _lista(salida: str, guardados: set, pol: dict) -> list[Actualizacion]:
    lista = []
    for f in _tabla(salida):
        if len(f) < 4 or not f[1] or "." not in f[1]:
            continue
        a = Actualizacion(f[0], f[1], f[2], f[3])
        if a.clave in guardados or not filtrar([a], pol):
            continue
        for prefijo, aviso in CUIDADO.items():
            if a.id.lower().startswith(prefijo) and _mayor(a.version) != _mayor(a.disponible):
                a.marcado, a.aviso = False, "Versión mayor. " + aviso
        lista.append(a)
    return lista


TAREA_USUARIO = ("\\NightkeeperPC\\", "Winget del usuario")


def _como_usuario(args: list[str], tiempo: float = 1800, cuenta: str = "") -> tuple[int, str]:
    """Corre winget como el usuario de la sesion (no como el administrador que abrio la app).

    Asi winget ve y actualiza lo que ese usuario instalo solo para si (en su AppData). Se hace
    con una tarea de una sola vez «al iniciar sesion interactiva», sin ventana (conhost
    --headless) y sin elevar; la salida vuelve por un archivo en su carpeta temporal."""
    from . import programada
    cuenta = cuenta or programada._cuenta()
    carpeta = Path(os.environ.get("TEMP", os.environ.get("TMP", "."))) / f"nightkeeper-{uuid.uuid4().hex[:8]}"
    carpeta.mkdir(parents=True, exist_ok=True)
    salida, codigo = carpeta / "salida.txt", carpeta / "codigo.txt"
    bat = carpeta / "winget.cmd"
    lineas = ["@chcp 65001 >nul",
              f'@winget {subprocess.list2cmdline(args)} > "{salida}" 2>&1',
              f'@>"{codigo}" echo %errorlevel%']
    bat.write_text("\r\n".join(lineas) + "\r\n", encoding="utf-8", newline="")
    q = lambda t: "'" + str(t).replace("'", "''") + "'"  # noqa: E731
    ruta, nombre = TAREA_USUARIO
    conhost = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "conhost.exe")
    argumento = f'--headless cmd.exe /d /c "{bat}"'
    try:
        sistema.powershell(
            f"$a = New-ScheduledTaskAction -Execute {q(conhost)} -Argument {q(argumento)};"
            f"$p = New-ScheduledTaskPrincipal -UserId {q(cuenta)} -LogonType Interactive -RunLevel Limited;"
            "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
            "-ExecutionTimeLimit (New-TimeSpan -Hours 2);"
            f"Register-ScheduledTask -TaskPath {q(ruta)} -TaskName {q(nombre)} -Action $a -Principal $p "
            "-Settings $s -Force | Out-Null;"
            f"Start-ScheduledTask -TaskPath {q(ruta)} -TaskName {q(nombre)}", tiempo=60)
        limite = time.time() + tiempo
        while time.time() < limite and not codigo.exists():
            time.sleep(1)
        time.sleep(0.5)                       # que termine de escribir
        if not codigo.exists():
            return 1, "winget no terminó a tiempo en la cuenta del usuario."
        try:
            n = int(codigo.read_text(encoding="utf-8", errors="replace").strip() or 1)
        except ValueError:
            n = 1
        return n, salida.read_text(encoding="utf-8", errors="replace") if salida.exists() else ""
    finally:
        try:
            sistema.powershell(f"Unregister-ScheduledTask -TaskPath {q(ruta)} -TaskName {q(nombre)} "
                               "-Confirm:$false", tiempo=60)
        except Exception:     # noqa: BLE001
            pass
        shutil.rmtree(carpeta, ignore_errors=True)


def buscar() -> list[Actualizacion]:
    if not disponible():
        raise RuntimeError("Este Windows no tiene winget. Instala «Instalador de aplicación» desde la "
                           "Microsoft Store.")
    _, salida = sistema.ejecutar(["winget", "upgrade", "--accept-source-agreements",
                                  "--disable-interactivity"], 300)
    guardados = historial.conservados()
    pol = politicas()
    lista = _lista(salida, guardados, pol)
    from . import perfil
    if perfil.USUARIO_REAL:
        # la app corre con otra cuenta de administrador: lo instalado solo para el usuario de la
        # sesion no aparece arriba. Segunda pasada con su cuenta.
        try:
            _, salida_u = _como_usuario(["upgrade", "--accept-source-agreements",
                                         "--disable-interactivity"], 300)
            ya = {a.id.lower() for a in lista}
            for a in _lista(salida_u, guardados, pol):
                if a.id.lower() not in ya:
                    a.usuario = True
                    a.nombre = f"{a.nombre} (de {perfil.USUARIO_REAL})"
                    lista.append(a)
        except Exception:     # noqa: BLE001 - sin la segunda pasada, al menos la primera
            pass
    return sorted(lista, key=lambda a: a.nombre.lower())


def actualizar(lista: list[Actualizacion], avisar=lambda _: None) -> list[tuple[Actualizacion, bool, str]]:
    resultados = []
    for n, a in enumerate(lista, 1):
        avisar(f"Actualizando {a.nombre} ({n} de {len(lista)})…")
        args = ["upgrade", "--id", a.id, "--exact", "--silent", "--accept-package-agreements",
                "--accept-source-agreements", "--disable-interactivity"]
        if a.usuario:
            codigo, salida = _como_usuario(args, 1800)
        else:
            codigo, salida = sistema.ejecutar(["winget", *args], 1800)
        ultima = [l.strip() for l in salida.replace("\r", "\n").split("\n") if l.strip()
                  and not re.search(r"[█▒]|^[-\\|/]$", l)]
        resultados.append((a, codigo == 0, ultima[-1] if ultima else f"código {codigo}"))
    return resultados
