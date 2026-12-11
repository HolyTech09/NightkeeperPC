"""Escalonado automatico del inicio (resultado del experimento E1, docs/05-inicio-escalonado.md).

1. Mide cada programa de inicio: lo abre, muestrea 40 s su arbol de procesos (CPU en nucleos,
   disco en MB/s) y lo cierra. Se guarda en «perfiles_inicio.json» para no volver a medir.
2. Capacidad de esta PC: nucleos logicos y tipo del disco del sistema (HDD/SSD/NVMe).
3. Algoritmo voraz: cada programa, del mas pesado al mas ligero, en el retraso (0-180 s) que menos
   aumenta  sobrecarga + lambda * espera.  En el experimento quedo a 0.05 % del optimo de Gurobi.

En una PC sobrada el resultado suele ser «no retrasar nada»: retrasar solo hace esperar.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from . import inicio, sistema

VENTANA, PASO = 40.0, 0.5
RETRASOS = list(range(0, 181, 5))
LAMBDA = 0.05
DISCO_MB_S = {"HDD": 80.0, "SSD": 400.0, "NVMe": 1500.0}
# nunca se retrasan: seguridad, audio y lo que es de Windows
NO_TOCAR = ("securityhealth", "rtkaudu", "windows defender", "onedrive", "ctfmon")


@dataclass
class Plan:
    elemento: inicio.Elemento
    retraso: int
    cpu_s: float
    disco_mb: float
    medido: bool


def candidatos(elementos: list[inicio.Elemento] | None = None) -> list[inicio.Elemento]:
    """`elementos`: la lista ya leida con inicio.listar(), para no volver a correr PowerShell."""
    salida = []
    windir = os.environ.get("WINDIR", r"C:\Windows").lower()
    for e in (inicio.listar() if elementos is None else elementos):
        # las tareas de otros programas solo se activan o desactivan: no se miden ni se retrasan
        if not e.activo or e.subclave == "Tarea":
            continue
        texto = (e.nombre + " " + e.comando).lower()
        exe = inicio.partir(e.comando)[0].lower()
        if exe.startswith(windir) or any(n in texto for n in NO_TOCAR):
            continue
        salida.append(e)
    return salida


# ---------------------------------------------------------------- medicion
def _ruta_perfiles() -> Path:
    return sistema.carpeta_datos() / "perfiles_inicio.json"


def perfiles_guardados() -> dict:
    try:
        return json.loads(_ruta_perfiles().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _arbol(raiz: str, t0: float):
    import psutil
    salida = []
    for p in psutil.process_iter(["exe", "create_time"]):
        try:
            if p.info["exe"] and p.info["exe"].lower().startswith(raiz) and p.info["create_time"] >= t0 - 1:
                salida.append(p)
        except (psutil.Error, TypeError):
            continue
    return salida


def abierto(e: inicio.Elemento) -> bool:
    import psutil
    raiz = str(Path(inicio.partir(e.comando)[0]).parent).lower()
    for p in psutil.process_iter(["exe"]):
        try:
            if p.info["exe"] and p.info["exe"].lower().startswith(raiz):
                return True
        except (psutil.Error, TypeError):
            continue
    return False


def medir(e: inicio.Elemento) -> dict:
    """Abre el programa como al entrar a Windows y mide su arbol de procesos VENTANA segundos."""
    import psutil
    exe, args = inicio.partir(e.comando)
    if exe.lower().endswith(".lnk"):
        exe, args = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "explorer.exe"), f'"{exe}"'
    raiz = str(Path(exe).parent).lower()
    t0 = time.time()
    subprocess.Popen(f'"{exe}" {args}', creationflags=0x00000008, cwd=os.environ.get("TEMP"))
    cpu_prev, io_prev, cpu, disco = {}, {}, [], []
    while time.time() - t0 < VENTANA:
        time.sleep(PASO)
        c_tot = d_tot = 0.0
        for p in _arbol(raiz, t0):
            try:
                with p.oneshot():
                    ct = p.cpu_times()
                    c = ct.user + ct.system
                    io = p.io_counters()
                    b = io.read_bytes + io.write_bytes
            except psutil.Error:
                continue
            c_tot += c - cpu_prev.get(p.pid, 0.0)
            d_tot += b - io_prev.get(p.pid, 0)
            cpu_prev[p.pid], io_prev[p.pid] = c, b
        cpu.append(c_tot / PASO)
        disco.append(d_tot / PASO / 1048576)
    for p in _arbol(raiz, t0):            # dejarlo como estaba: cerrado
        try:
            p.kill()
        except psutil.Error:
            pass
    # a segundos
    return {"cpu": [(cpu[i] + cpu[i + 1]) / 2 for i in range(0, len(cpu) - 1, 2)],
            "disco": [(disco[i] + disco[i + 1]) / 2 for i in range(0, len(disco) - 1, 2)],
            "medido": time.strftime("%Y-%m-%d")}


def medir_todos(elementos, avisar=lambda _: None, volver_a_medir=False) -> dict:
    guardados = perfiles_guardados()
    for i, e in enumerate(elementos, 1):
        if e.nombre in guardados and not volver_a_medir:
            continue
        if abierto(e):
            continue                    # no se cierra lo que el usuario tiene abierto
        avisar(f"Midiendo {i} de {len(elementos)}: {e.nombre} (40 s)…")
        try:
            guardados[e.nombre] = medir(e)
        except Exception:     # noqa: BLE001
            continue
        time.sleep(3)
    _ruta_perfiles().write_text(json.dumps(guardados, indent=1), encoding="utf-8")
    return guardados


# ---------------------------------------------------------------- capacidad y modelo
def capacidad() -> dict:
    tipo = "SSD"
    try:
        d = sistema.powershell_json(
            "$n = (Get-Partition -DriveLetter $env:SystemDrive[0]).DiskNumber; "
            "Get-PhysicalDisk | Where-Object DeviceId -eq $n | ForEach-Object { "
            "[pscustomobject]@{M=[string]$_.MediaType; B=[string]$_.BusType} } | ConvertTo-Json -Compress", 60)
        if d:
            tipo = "NVMe" if d[0].get("B") == "NVMe" else ("HDD" if d[0].get("M") == "HDD" else "SSD")
    except Exception:     # noqa: BLE001
        pass
    return {"cpu": float(os.cpu_count() or 2), "disco": DISCO_MB_S[tipo], "tipo_disco": tipo}


def _base(T, cap):
    return [0.6 * cap * math.exp(-t / 20) for t in range(T)]


def _sobrecarga(perfiles, retrasos, cap, T):
    total = 0.0
    for r in ("cpu", "disco"):
        carga = _base(T, cap[r])
        for n, d in retrasos.items():
            for k, v in enumerate(perfiles[n][r]):
                if d + k < T:
                    carga[d + k] += v
        total += sum(max(0.0, c / cap[r] - 1) for c in carga)
    return total


def voraz(perfiles: dict, cap: dict) -> dict:
    largo = max((len(p["cpu"]) for p in perfiles.values()), default=0)
    T = max(RETRASOS) + largo + 1
    peso = {n: sum(p["cpu"]) / cap["cpu"] + sum(p["disco"]) / cap["disco"] for n, p in perfiles.items()}
    retrasos = {}
    for n in sorted(perfiles, key=lambda n: -peso[n]):
        retrasos[n] = min(RETRASOS, key=lambda d: _sobrecarga(perfiles, {**retrasos, n: d}, cap, T)
                          + LAMBDA * d / 60)
    return retrasos


def planear(elementos, perfiles: dict, cap: dict) -> list[Plan]:
    medidos = {e.nombre: perfiles[e.nombre] for e in elementos if e.nombre in perfiles}
    retrasos = voraz(medidos, cap) if medidos else {}
    salida = []
    for e in elementos:
        p = perfiles.get(e.nombre)
        salida.append(Plan(e, retrasos.get(e.nombre, e.retraso), sum(p["cpu"]) if p else 0.0,
                           sum(p["disco"]) if p else 0.0, p is not None))
    return salida


def aplicar(planes: list[Plan], avisar=lambda _: None) -> list[str]:
    hechos = []
    for p in planes:
        e = p.elemento
        if not p.medido:
            continue
        if p.retraso == 0 and e.subclave == "Retrasado":
            avisar(f"Quitando el retraso de {e.nombre}…")
            inicio.quitar_retraso(e)
            hechos.append(f"{e.nombre}: al iniciar sesión, sin espera")
        elif p.retraso > 0 and p.retraso != e.retraso:
            avisar(f"Retrasando {e.nombre} {p.retraso} s…")
            inicio.retrasar(e, p.retraso)
            hechos.append(f"{e.nombre}: {p.retraso} s después de iniciar sesión")
    return hechos
