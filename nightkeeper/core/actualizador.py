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
    "redhat.podman": "El salto de versión recrea la máquina de Podman y borra sus contenedores y volúmenes. Haz un respaldo antes.",
    "docker.dockerdesktop": "Un salto de versión puede pedir recrear los datos de Docker. Respalda los volúmenes antes.",
    "python.python": "Una versión nueva de Python deja sin paquetes los entornos virtuales (venv): hay que reinstalarlos.",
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
    icono: str = ""          # de donde sacar su icono (DisplayIcon o «app:<carpeta>»); lo pone asignar_iconos

    @property
    def clave(self) -> str:
        return f"winget|{self.id}".lower()


def _plano(texto: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", texto.lower())


def unir_fuentes(fuentes) -> str:
    """Fuentes de icono en un solo texto («a|b»): cabe en preferencias.json. Una ruta de Windows no
    lleva «|», así que iconos_app las vuelve a separar sin ambigüedad."""
    if isinstance(fuentes, str):
        return fuentes
    return "|".join(f for f in fuentes if isinstance(f, str) and f)


def asignar_iconos(lista: list[Actualizacion], programas) -> list[Actualizacion]:
    """Pone `icono` a cada actualización buscando su programa instalado por nombre (winget no
    dice dónde vive el programa). `programas`: lo de desinstalador.listar_programas(). Solo lee."""
    por_nombre: dict[str, str] = {}
    for p in programas:
        fuentes = getattr(p, "fuentes_icono", ())
        if fuentes and _plano(p.nombre):
            # todas las fuentes unidas con «|» (si el DisplayIcon ya no existe queda «app:<carpeta>»)
            por_nombre.setdefault(_plano(p.nombre), unir_fuentes(fuentes))
    for a in lista:
        if a.icono:
            continue
        n = _plano(a.nombre)
        if not n:
            continue
        fuente = por_nombre.get(n)
        if fuente is None and len(n) >= 4:
            # «Mozilla Firefox» contra «Mozilla Firefox (x64 es-MX)»: gana el nombre más corto
            parecidos = sorted((k for k in por_nombre if k.startswith(n) or (n.startswith(k) and len(k) >= 4)),
                               key=len)
            fuente = por_nombre[parecidos[0]] if parecidos else None
        a.icono = fuente or ""
    return lista


def disponible() -> bool:
    return bool(shutil.which("winget"))


def _mayor(v: str) -> str:
    """Primer numero de la version («26.8.3.1» -> «26», «v3.0» -> «3»). «Unknown», «< 1.2»
    y parecidos dan "": no se sabe."""
    m = (v or "").strip().lstrip("vV").split(".")[0]
    return m if m.isdigit() else ""


def salto_grande(a: "Actualizacion") -> bool:
    """Cambia el primer numero de la version (de la 2.x a la 3.x). La pagina lo propone
    desmarcado y el mantenimiento automatico no lo instala."""
    m1, m2 = _mayor(a.version), _mayor(a.disponible)
    return bool(m1 and m2) and m1 != m2


def misma_mayor(a: "Actualizacion") -> bool:
    """Las dos versiones se entienden y tienen el mismo primer numero. Es la condicion
    estricta para actualizar sin nadie mirando: si una version no se entiende, no se arriesga."""
    m1 = _mayor(a.version)
    return bool(m1) and m1 == _mayor(a.disponible)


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


def _carpeta_de_comando(comando: str) -> str:
    """Carpeta del .exe de un comando como «"C:\\...\\unins000.exe" /SILENT»."""
    m = re.match(r'\s*"?([a-z]:\\[^"]*?\.exe)', comando or "", re.IGNORECASE)
    return os.path.dirname(m.group(1)) if m else ""


def _carpetas(a: Actualizacion, programas: list) -> list[str]:
    """Donde esta instalado: la entrada de «Agregar o quitar programas» con el mismo nombre que
    muestra winget (lo corta con «…» si es largo). Solo carpetas propias del programa."""
    from . import desinstalador
    nombre = re.sub(r" \(de [^)]*\)$", "", a.nombre) if a.usuario else a.nombre
    nombre = nombre.strip().lower()
    corto = nombre.endswith("…")
    nombre = nombre.rstrip("…").strip()
    salida: list[str] = []
    for p in programas:
        n = p.nombre.strip().lower()
        if not nombre or not (n == nombre or corto and n.startswith(nombre)):
            continue
        for ruta in (p.ubicacion, _carpeta_de_comando(p.desinstalar)):
            if ruta and ruta not in salida and desinstalador._ubicacion_segura(ruta):
                salida.append(ruta)
    return salida


def _rutas_procesos() -> list[str]:
    """Ruta del .exe de cada programa abierto (los que se pueden leer)."""
    try:
        import psutil
    except ImportError:
        return []
    rutas = set()
    for proc in psutil.process_iter(["exe"]):
        try:
            if proc.info["exe"]:
                rutas.add(proc.info["exe"])
        except (psutil.Error, TypeError):
            continue
    return sorted(rutas)


def _corre_desde(carpetas: list[str], rutas: list[str]) -> bool:
    bases = [os.path.normcase(c.rstrip("\\/")) + "\\" for c in carpetas]
    return any(os.path.normcase(r).startswith(b) for r in rutas for b in bases)


def _abierto(a: Actualizacion, programas: list | None = None) -> bool:
    """El nombre del proceso casi nunca es el del id (VS Code es code.exe, OBS es obs64.exe):
    se mira si hay algo abierto desde la carpeta donde esta instalado; si no se sabe la
    carpeta, por nombre como antes."""
    from . import limpieza
    nombres = {a.id.split(".")[-1], a.nombre.split()[0]} - {""}
    if limpieza.abiertos(tuple(nombres)):
        return True
    if programas is None:
        try:
            from . import desinstalador
            programas = desinstalador.listar_programas()
        except Exception:     # noqa: BLE001
            programas = []
    carpetas = _carpetas(a, programas)
    return bool(carpetas) and _corre_desde(carpetas, _rutas_procesos())


def automaticas(lista: list[Actualizacion], pol: dict) -> list[Actualizacion]:
    """Las que el mantenimiento puede actualizar sin preguntar: sin aviso (nada de versiones
    mayores delicadas), permitidas por la lista «solo» si hay, y con el programa cerrado. Sin nadie
    mirando, tampoco versiones mayores de ningun programa (2.x -> 3.x suele cambiar mucho)."""
    solo = pol.get("solo") or []
    candidatas = [a for a in lista if a.marcado and not a.aviso and (not solo or coincide(a, solo))
                  and misma_mayor(a)]
    if not candidatas:
        return []
    try:
        from . import desinstalador
        programas = desinstalador.listar_programas()
    except Exception:     # noqa: BLE001
        programas = []
    return [a for a in candidatas if not _abierto(a, programas)]


def correr_automatico() -> dict:
    """Lo llama la limpieza programada. Devuelve un resumen para la bitacora."""
    import json
    import time
    pol = politicas()
    if not pol.get("automatico") or not disponible():
        return {}
    if not sistema.es_admin():
        # la tarea corre con una cuenta estandar: winget pediria administrador y nadie lo ve
        r = {"pospuesta": "esta cuenta no es administradora"}
    elif pol.get("medida", True) and conexion_medida():
        r = {"pospuesta": "conexión con datos limitados (medida)"}
    else:
        lista = automaticas(buscar(), pol)
        res, saltados = [], []
        for a in lista:
            if _abierto(a):          # se pudo abrir mientras se actualizaban los anteriores
                saltados.append([a.id, "estaba abierto"])
                continue
            res += actualizar([a])
        r = {"actualizados": [a.id for a, ok, _ in res if ok],
             "fallidos": {a.id: t for a, ok, t in res if not ok}}
        if saltados:
            r["saltados"] = saltados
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
            if a.id.lower().startswith(prefijo) and not misma_mayor(a):
                a.marcado, a.aviso = False, "Salto grande de versión. " + aviso
        lista.append(a)
    return lista


TAREA_USUARIO = ("\\NightkeeperPC\\", "Winget del usuario")
SIN_CORRER = 0x41303                  # SCHED_S_TASK_HAS_NOT_RUN
CORRIENDO = 0x41301                   # SCHED_S_TASK_RUNNING
ARRANQUE = 60                         # segundos para que la tarea empiece


def _estado_tarea(ruta: str, nombre: str) -> tuple[str, int]:
    """(estado, ultimo resultado) de una tarea: ("Running", 0x41301), ("Ready", 0)..."""
    q = lambda t: "'" + str(t).replace("'", "''") + "'"  # noqa: E731
    try:
        r = sistema.powershell(
            f"$t = Get-ScheduledTask -TaskPath {q(ruta)} -TaskName {q(nombre)};"
            f"$i = Get-ScheduledTaskInfo -TaskPath {q(ruta)} -TaskName {q(nombre)};"
            "\"$($t.State)|$($i.LastTaskResult)\"", tiempo=60).strip()
        estado, _, resultado = r.partition("|")
        return estado, int(resultado or SIN_CORRER) & 0xFFFFFFFF
    except Exception:     # noqa: BLE001
        return "", SIN_CORRER


def _motivo_fallo(estado: str, resultado: int, segundos: float) -> str:
    """Si la tarea de winget ya no va a dejar resultado, por que. "" = seguir esperando."""
    if estado in ("Running", "Queued", ""):          # "" = no se pudo preguntar: seguir esperando
        return ""
    if resultado == SIN_CORRER or resultado == CORRIENDO:
        return "" if segundos < ARRANQUE else (
            "winget no arrancó en la cuenta del usuario; puede que la sesión esté cerrada.")
    if resultado:
        return f"winget no pudo arrancar en la cuenta del usuario (código 0x{resultado:08X})."
    return "winget terminó en la cuenta del usuario sin dejar resultado."


def _como_usuario(args: list[str], tiempo: float = 1800, cuenta: str = "") -> tuple[int, str]:
    """Corre winget como el usuario de la sesion (no como el administrador que abrio la app).

    Asi winget ve y actualiza lo que ese usuario instalo solo para si (en su AppData). Se hace
    con una tarea de una sola vez «al iniciar sesion interactiva», sin ventana (conhost
    --headless) y sin elevar; la salida vuelve por un archivo en su carpeta temporal."""
    from . import programada
    cuenta = cuenta or programada._cuenta()
    unico = uuid.uuid4().hex[:8]
    carpeta = Path(os.environ.get("TEMP", os.environ.get("TMP", "."))) / f"nightkeeper-{unico}"
    carpeta.mkdir(parents=True, exist_ok=True)
    salida, codigo = carpeta / "salida.txt", carpeta / "codigo.txt"
    bat = carpeta / "winget.cmd"
    lineas = ["@chcp 65001 >nul",
              f'@winget {subprocess.list2cmdline(args)} > "{salida}" 2>&1',
              f'@>"{codigo}" echo %errorlevel%']
    bat.write_text("\r\n".join(lineas) + "\r\n", encoding="utf-8", newline="")
    q = lambda t: "'" + str(t).replace("'", "''") + "'"  # noqa: E731
    ruta, nombre = TAREA_USUARIO[0], f"{TAREA_USUARIO[1]} {unico}"   # una por llamada: no chocan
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
        inicio = time.time()
        proxima = inicio + 10
        while time.time() < inicio + tiempo and not codigo.exists():
            time.sleep(1)
            if time.time() >= proxima and not codigo.exists():      # ¿sigue viva la tarea?
                proxima = time.time() + 10
                estado, resultado = _estado_tarea(ruta, nombre)
                time.sleep(2)                 # por si acaba de terminar y escribe el codigo
                motivo = "" if codigo.exists() else _motivo_fallo(estado, resultado, time.time() - inicio)
                if motivo:
                    return 1, motivo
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
        raise RuntimeError("Falta winget, el instalador de programas de Windows. Se obtiene gratis "
                           "en Microsoft Store como «Instalador de aplicación».")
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
