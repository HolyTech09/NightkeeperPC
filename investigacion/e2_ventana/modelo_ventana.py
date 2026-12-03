"""E2 - Ventana de mantenimiento optima (Gurobi) vs heuristicas.

Problema. Hay K tareas semanales encadenadas (actualizar -> limpiar -> optimizar discos). Cada una
dura 1 hora-ranura. Se elige su hora de la semana (168 ranuras). Si a esa hora la PC esta apagada,
Windows la corre al siguiente arranque (StartWhenAvailable): justo cuando el equipo esta mas
cargado. Queremos que corran «a tiempo» y lejos del arranque.

Puntaje de una ranura h (aprendido del historial):
    a(h) = P(encendida en h  y  en h-1)       -> encendida y ya «asentada» (no recien prendida)
Modelo MILP:
    max  sum_k sum_h a(h) y[k,h]
    s.a. sum_h y[k,h] = 1                      cada tarea una vez
         sum_k y[k,h] <= 1                     nunca dos tareas a la vez
         s_k = sum_h h y[k,h]
         s_{k+1} >= s_k + 1                    orden: actualizar, limpiar, optimizar
         s_{K-1} - s_0 <= W                    todo dentro de W horas (mismo «momento»)
Heuristicas:
    H0  fija: domingo 12:00, 13:00, 14:00 (lo que hace hoy la app, en cadena)
    H1  barrido: probar las 168 horas de inicio con las tareas seguidas (h, h+1, h+2)
    H2  voraz: cada tarea en su mejor hora libre, en orden, respetando la cadena
Evaluacion fuera de muestra: se ajusta con las primeras semanas y se mide en las ultimas:
    a_tiempo = fraccion de (semana, tarea) en que la PC estaba encendida a esa hora.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import gurobipy as gp
from gurobipy import GRB

AQUI = Path(__file__).parent
K, W, H = 3, 6, 168
TAREAS = ["actualizar programas", "limpiar", "optimizar discos"]


def cargar_intervalos():
    """Vuelve a leer los intervalos crudos para poder partir en entrenamiento y prueba."""
    import historial_encendido as he
    return he.intervalos(he.eventos())


def horas_encendidas(ints, desde, hasta):
    """dict hora -> minutos encendida, solo entre desde y hasta."""
    on = {}
    for a, b, _ in ints:
        a, b = max(a, desde), min(b, hasta)
        h = a.replace(minute=0, second=0, microsecond=0)
        while h < b:
            fin = h + timedelta(hours=1)
            on[h] = on.get(h, 0) + (min(b, fin) - max(a, h)).total_seconds() / 60
            h = fin
    return on


def puntajes(ints, desde, hasta):
    """a(h) por hora de la semana (0 = lunes 00:00)."""
    on = horas_encendidas(ints, desde, hasta)
    num, den = [0] * H, [0] * H
    h = desde.replace(minute=0, second=0, microsecond=0)
    while h < hasta:
        i = h.weekday() * 24 + h.hour
        den[i] += 1
        if on.get(h, 0) >= 50 and on.get(h - timedelta(hours=1), 0) >= 50:
            num[i] += 1
        h += timedelta(hours=1)
    return [num[i] / den[i] if den[i] else 0.0 for i in range(H)]


def resolver_milp(a, limite_s=60):
    m = gp.Model("ventana")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = limite_s
    y = m.addVars(K, H, vtype=GRB.BINARY, name="y")
    s = m.addVars(K, lb=0, ub=H - 1, name="s")
    m.setObjective(gp.quicksum(a[h] * y[k, h] for k in range(K) for h in range(H)), GRB.MAXIMIZE)
    m.addConstrs(y.sum(k, "*") == 1 for k in range(K))
    m.addConstrs(y.sum("*", h) <= 1 for h in range(H))
    m.addConstrs(s[k] == gp.quicksum(h * y[k, h] for h in range(H)) for k in range(K))
    m.addConstrs(s[k + 1] >= s[k] + 1 for k in range(K - 1))
    m.addConstr(s[K - 1] - s[0] <= W)
    t = time.perf_counter()
    m.optimize()
    return [int(round(s[k].X)) for k in range(K)], m.ObjVal, time.perf_counter() - t, m.MIPGap


def h0(a):
    return [6 * 24 + 12 + k for k in range(K)]


def h1(a):
    mejor = max(range(H - K + 1), key=lambda i: sum(a[i + k] for k in range(K)))
    return [mejor + k for k in range(K)]


def h2(a):
    usadas, salida = set(), []
    for k in range(K):
        if k == 0:
            # la primera: la mejor hora desde la que quepa la cadena
            cand = [h for h in range(H - K + 1)]
        else:
            cand = [h for h in range(salida[0] + 1, min(H, salida[0] + W + 1)) if h > salida[-1]]
        h = max((h for h in cand if h not in usadas), key=lambda h: a[h])
        salida.append(h)
        usadas.add(h)
    return salida


def valor(a, horas):
    return sum(a[h] for h in horas)


def evaluar(ints, horas, desde, hasta):
    """Fuera de muestra: de cada semana de prueba, ¿la PC estaba encendida a la hora de cada tarea?"""
    on = horas_encendidas(ints, desde, hasta)
    lunes = (desde - timedelta(days=desde.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    ok = total = 0
    while lunes < hasta:
        for h in horas:
            t = lunes + timedelta(hours=h)
            if desde <= t < hasta:
                total += 1
                ok += on.get(t, 0) >= 30
        lunes += timedelta(days=7)
    return ok / total if total else 0.0, total


def main():
    ints = cargar_intervalos()
    inicio = min(a for a, _, _ in ints)
    fin = datetime.now()
    corte = fin - timedelta(weeks=4)
    a_ent = puntajes(ints, inicio, corte)
    resultados = {}
    for nombre, f in (("H0 fija domingo 12:00", h0), ("H1 barrido en cadena", h1), ("H2 voraz", h2)):
        t = time.perf_counter()
        horas = f(a_ent)
        dt = time.perf_counter() - t
        resultados[nombre] = {"horas": horas, "valor_entrenamiento": round(valor(a_ent, horas), 4),
                              "tiempo_ms": round(dt * 1000, 3)}
    horas, obj, dt, gap = resolver_milp(a_ent)
    resultados["MILP Gurobi (optimo)"] = {"horas": horas, "valor_entrenamiento": round(obj, 4),
                                          "tiempo_ms": round(dt * 1000, 1), "gap": gap}
    for r in resultados.values():
        r["a_tiempo_prueba"], r["n_prueba"] = evaluar(ints, r["horas"], corte, fin)
        r["texto"] = [f"{['lun','mar','mie','jue','vie','sab','dom'][h // 24]} {h % 24:02d}:00"
                      for h in r["horas"]]
    (AQUI / "resultados.json").write_text(json.dumps({
        # sin fechas absolutas: el repo es publico
        "semanas_entrenamiento": round((corte - inicio).days / 7, 1),
        "semanas_prueba": round((fin - corte).days / 7, 1),
        "W": W, "tareas": TAREAS, "puntajes_entrenamiento": [round(x, 3) for x in a_ent],
        "resultados": resultados}, indent=1, ensure_ascii=False), encoding="utf-8")
    for n, r in resultados.items():
        print(f"{n:24} {', '.join(r['texto']):40} entren={r['valor_entrenamiento']:.3f} "
              f"prueba={r['a_tiempo_prueba']:.0%} ({r['n_prueba']})  {r['tiempo_ms']} ms")


if __name__ == "__main__":
    main()
