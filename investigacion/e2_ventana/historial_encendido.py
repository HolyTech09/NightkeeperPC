"""E2 - Cuando esta prendida la PC: reconstruye intervalos «encendida y despierta» a partir del
registro de eventos de Windows (System):

  arranque  Kernel-General 12      apagado   Kernel-General 13, EventLog 6006/6008
  suspender Kernel-Power 42        despertar Power-Troubleshooter 1

Salida: encendido.json con los intervalos y la matriz 7x24 de probabilidad de estar encendida
(fraccion de semanas observadas en que esa hora estuvo encendida al menos 50 minutos).
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

PS = r"""
$f = @{LogName='System'; Id=12,13,6006,6008,42,1; StartTime=(Get-Date).AddDays(-120)}
Get-WinEvent -FilterHashtable $f -ErrorAction SilentlyContinue |
  Where-Object { $_.ProviderName -in 'Microsoft-Windows-Kernel-General','EventLog',
                 'Microsoft-Windows-Kernel-Power','Microsoft-Windows-Power-Troubleshooter' } |
  ForEach-Object { [pscustomobject]@{t=$_.TimeCreated.ToString('o'); id=$_.Id; p=$_.ProviderName} } |
  ConvertTo-Json -Compress
"""

SUBE = {("Microsoft-Windows-Kernel-General", 12), ("Microsoft-Windows-Power-Troubleshooter", 1)}
BAJA = {("Microsoft-Windows-Kernel-General", 13), ("EventLog", 6006), ("EventLog", 6008),
        ("Microsoft-Windows-Kernel-Power", 42)}


def eventos():
    r = subprocess.run(["powershell", "-NoProfile", "-Command", PS], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    datos = json.loads(r.stdout or "[]")
    datos = datos if isinstance(datos, list) else [datos]
    salida = []
    for d in datos:
        t = datetime.fromisoformat(d["t"][:26]).replace(tzinfo=None)
        clave = (d["p"], d["id"])
        if clave in SUBE:
            salida.append((t, +1))
        elif clave in BAJA:
            salida.append((t, -1))
    return sorted(salida)


def intervalos(evs):
    """Empareja subidas y bajadas. Una subida sin bajada antes de la siguiente subida = corte de luz:
    se cierra en el ultimo evento conocido (se anota como incierto)."""
    out, inicio = [], None
    for t, s in evs:
        if s > 0:
            if inicio is not None:
                out.append((inicio, t, True))
            inicio = t
        elif inicio is not None:
            out.append((inicio, t, False))
            inicio = None
    if inicio is not None:
        out.append((inicio, datetime.now(), False))
    return [(a, b, inc) for a, b, inc in out if b > a]


def matriz(ints):
    if not ints:
        return [[0.0] * 24 for _ in range(7)], 0
    desde = min(a for a, _, _ in ints).replace(minute=0, second=0, microsecond=0)
    hasta = datetime.now().replace(minute=0, second=0, microsecond=0)
    on = {}
    for a, b, _ in ints:
        h = a.replace(minute=0, second=0, microsecond=0)
        while h < b:
            fin = h + timedelta(hours=1)
            minutos = (min(b, fin) - max(a, h)).total_seconds() / 60
            on[h] = on.get(h, 0) + minutos
            h = fin
    cuenta = [[0] * 24 for _ in range(7)]
    total = [[0] * 24 for _ in range(7)]
    h = desde
    while h < hasta:
        total[h.weekday()][h.hour] += 1
        if on.get(h, 0) >= 50:
            cuenta[h.weekday()][h.hour] += 1
        h += timedelta(hours=1)
    semanas = round((hasta - desde).days / 7, 1)
    return [[round(cuenta[d][x] / total[d][x], 3) if total[d][x] else 0.0 for x in range(24)]
            for d in range(7)], semanas


def main():
    evs = eventos()
    ints = intervalos(evs)
    m, semanas = matriz(ints)
    Path(__file__).with_name("encendido.json").write_text(json.dumps({
        "semanas_observadas": semanas, "eventos": len(evs), "intervalos": len(ints),
        "cortes_inciertos": sum(1 for *_, inc in ints if inc),
        "prob_encendida": m, "dias": ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]}, indent=1), encoding="utf-8")
    print(f"{len(evs)} eventos, {len(ints)} intervalos, {semanas} semanas")
    for d, fila in zip("LMXJVSD", m):
        print(d, "".join(" .:-=+*#%@"[min(9, int(p * 9.99))] for p in fila))


if __name__ == "__main__":
    main()
