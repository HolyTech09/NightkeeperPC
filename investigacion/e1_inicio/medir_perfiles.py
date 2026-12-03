"""E1 - Perfil de arranque de los programas de inicio.

Lanza cada programa (como lo haria Windows al entrar), y durante VENTANA segundos muestrea cada
PASO segundos su arbol de procesos: CPU (en «nucleos»: 1.0 = un nucleo al 100 %), disco
(MB/s leidos + escritos) y memoria. Los procesos se identifican por estar bajo la carpeta del
programa y haber nacido despues del lanzamiento (asi se cuentan los hijos aunque el padre
muera, como Update.exe -> Discord.exe).

Uso: python medir_perfiles.py [repeticiones]   ->  perfiles.json
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from nightkeeper.core import inicio  # noqa: E402

VENTANA, PASO = 40.0, 0.5
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 2


def carpeta_de(exe: str) -> str:
    p = Path(exe)
    # Discord: Update.exe vive en la raiz y Discord.exe en app-x.y.z: medir toda la raiz
    return str(p.parent).lower()


def arbol(raiz: str, t0: float) -> list[psutil.Process]:
    salida = []
    for p in psutil.process_iter(["exe", "create_time"]):
        try:
            if p.info["exe"] and p.info["exe"].lower().startswith(raiz) and p.info["create_time"] >= t0 - 1:
                salida.append(p)
        except (psutil.Error, TypeError):
            continue
    return salida


def medir(nombre: str, comando: str) -> dict:
    exe, args = inicio.partir(comando)
    raiz = carpeta_de(exe)
    t0 = time.time()
    subprocess.Popen(f'"{exe}" {args}', creationflags=0x00000008)
    cpu_prev, io_prev, muestras = {}, {}, []
    ncpu = psutil.cpu_count()
    while time.time() - t0 < VENTANA:
        time.sleep(PASO)
        cpu = disco = mem = 0.0
        vivos = arbol(raiz, t0)
        for p in vivos:
            try:
                with p.oneshot():
                    ct = p.cpu_times()
                    c = ct.user + ct.system
                    io = p.io_counters()
                    b = io.read_bytes + io.write_bytes
                    mem += p.memory_info().rss
            except psutil.Error:
                continue
            cpu += c - cpu_prev.get(p.pid, c if p.pid in cpu_prev else 0.0)
            disco += b - io_prev.get(p.pid, b if p.pid in io_prev else 0)
            cpu_prev[p.pid], io_prev[p.pid] = c, b
        muestras.append({"t": round(time.time() - t0, 2), "cpu": round(cpu / PASO, 3),
                         "disco_mb_s": round(disco / PASO / 1048576, 3), "mem_mb": round(mem / 1048576, 1),
                         "procesos": len(vivos)})
    for p in arbol(raiz, t0):            # dejar la PC como estaba
        try:
            p.kill()
        except psutil.Error:
            pass
    return {"nombre": nombre, "comando": comando, "nucleos_pc": ncpu, "paso_s": PASO, "muestras": muestras}


def main():
    salida = []
    for e in inicio.listar():
        if e.subclave != "Retrasado":
            continue
        exe, _ = inicio.partir(e.comando)
        if any(p.info["exe"] and p.info["exe"].lower() == exe.lower()
               for p in psutil.process_iter(["exe"])):
            for p in psutil.process_iter(["exe"]):
                if p.info["exe"] and p.info["exe"].lower().startswith(carpeta_de(exe)):
                    p.kill()
            time.sleep(3)
        for r in range(REPS):
            print(f"{e.nombre} rep {r + 1}/{REPS}…", flush=True)
            m = medir(e.nombre, e.comando)
            m["rep"] = r + 1
            salida.append(m)
            time.sleep(5)
    destino = Path(__file__).with_name("perfiles.json")
    destino.write_text(json.dumps({"cpu": "AMD Ryzen 7 3700X (8 nucleos/16 hilos)", "ram_gb": 64,
                                   "disco": "NVMe", "medido": time.strftime("%Y-%m-%d %H:%M"),
                                   "perfiles": salida}, indent=1), encoding="utf-8")
    print("listo", destino)
    # Lightshot estaba abierto antes: volver a abrirlo
    for e in inicio.listar():
        if e.nombre == "Lightshot":
            exe, args = inicio.partir(e.comando)
            subprocess.Popen(f'"{exe}" {args}', creationflags=0x00000008)


if __name__ == "__main__":
    main()
