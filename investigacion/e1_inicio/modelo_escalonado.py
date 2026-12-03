"""E1 - Escalonado optimo de los programas de inicio (Gurobi) vs heuristicas.

Datos: perfiles.json (CPU en nucleos y disco en MB/s de cada programa en sus primeros 40 s).

Escenarios de hardware:
  actual  Ryzen 7 3700X (16 hilos), NVMe          capacidad CPU 16, disco 1500 MB/s, f = 1
  vieja   2 nucleos, disco duro mecanico          capacidad CPU 2,  disco 80 MB/s,   f = 2.5
          (el perfil se estira en el tiempo por f: la misma cantidad de trabajo en un CPU mas
          lento; es una aproximacion de primer orden, ver «amenazas a la validez» en el articulo)

Carga del propio inicio de sesion (explorer, servicios): b(t) = B0 * exp(-t/20 s), con B0 = 60 %
de la capacidad. No la medimos: es un supuesto.

Modelo (tiempo discreto, 1 s, horizonte T; retrasos posibles D = {0, 5, ..., 180} s):
  x[i,d] = 1 si el programa i arranca con retraso d
  carga_r(t) = b_r(t) + sum_i sum_d x[i,d] * p_i,r(t - d)          r en {cpu, disco}
  o_r(t) >= carga_r(t)/C_r - 1, o_r(t) >= 0                        «sobrecarga» normalizada
  min  sum_t sum_r o_r(t)  +  lambda * sum_i w_i * sum_d d x[i,d] / 60
  s.a. sum_d x[i,d] = 1
La sobrecarga integrada es el tiempo (en «capacidades-segundo») en que la PC no da abasto: lo que
se siente como «se traba al prender». lambda pondera que cada programa este listo pronto.

Politicas comparadas:
  TODOS-0     sin retraso (como Windows)
  UNIFORME    10 s entre cada uno (lo que hacia Advanced SystemCare)
  ACTUAL      los retrasos que puso NightkeeperPC al importar (30, 40, 50, 70, 80 s)
  VORAZ       en orden de prioridad, cada uno en el retraso que menos empeora el objetivo
  MILP        optimo de Gurobi
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import gurobipy as gp
from gurobipy import GRB

AQUI = Path(__file__).parent
DELAYS = list(range(0, 181, 5))
LAMBDA = 0.05
ESCENARIOS = {"actual": {"cpu": 16.0, "disco": 1500.0, "f": 1.0},
              "vieja": {"cpu": 2.0, "disco": 80.0, "f": 2.5}}
# prioridad: que tanto importa que este listo pronto (mayor = antes)
PRIORIDAD = {"Discord": 3, "Steam": 2, "Logi Download Assistant": 1, "PDF24": 1, "Lightshot": 2}
ACTUAL = {"Steam": 30, "PDF24": 40, "Discord": 50, "Lightshot": 70, "Logi Download Assistant": 80}


def perfiles_promedio():
    datos = json.loads((AQUI / "perfiles.json").read_text(encoding="utf-8"))
    por = {}
    for p in datos["perfiles"]:
        por.setdefault(p["nombre"], []).append(p["muestras"])
    salida = {}
    for nombre, reps in por.items():
        n = min(len(r) for r in reps)
        # de muestras cada 0.5 s a segundos
        cpu = [sum(r[i]["cpu"] for r in reps) / len(reps) for i in range(n)]
        dis = [sum(r[i]["disco_mb_s"] for r in reps) / len(reps) for i in range(n)]
        salida[nombre] = {"cpu": [(cpu[i] + cpu[i + 1]) / 2 for i in range(0, n - 1, 2)],
                          "disco": [(dis[i] + dis[i + 1]) / 2 for i in range(0, n - 1, 2)]}
    return salida


def estirar(serie, f):
    """Misma area (trabajo) repartida en f veces mas tiempo."""
    if f == 1:
        return serie[:]
    largo = math.ceil(len(serie) * f)
    return [serie[min(len(serie) - 1, int(t / f))] / 1 for t in range(largo)]


def base(T, cap):
    return [0.6 * cap * math.exp(-t / 20) for t in range(T)]


def preparar(perf, esc):
    p = {n: {r: estirar(v[r], esc["f"]) for r in ("cpu", "disco")} for n, v in perf.items()}
    largo = max(len(v["cpu"]) for v in p.values())
    T = max(DELAYS) + largo + 1
    return p, T


def cargas(p, T, esc, retrasos):
    c = {r: base(T, esc[r]) for r in ("cpu", "disco")}
    for n, d in retrasos.items():
        for r in ("cpu", "disco"):
            for k, v in enumerate(p[n][r]):
                if d + k < T:
                    c[r][d + k] += v
    return c


def objetivo(p, T, esc, retrasos):
    c = cargas(p, T, esc, retrasos)
    sobre = sum(max(0.0, c[r][t] / esc[r] - 1) for r in ("cpu", "disco") for t in range(T))
    espera = sum(PRIORIDAD.get(n, 1) * d / 60 for n, d in retrasos.items())
    return sobre + LAMBDA * espera, sobre, espera


def voraz(p, T, esc):
    retrasos = {}
    for n in sorted(p, key=lambda n: -PRIORIDAD.get(n, 1)):
        mejor = min(DELAYS, key=lambda d: objetivo(p, T, esc, {**retrasos, n: d})[0])
        retrasos[n] = mejor
    return retrasos


def milp(p, T, esc, limite=120):
    m = gp.Model("escalonado")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = limite
    nombres = list(p)
    x = m.addVars(nombres, DELAYS, vtype=GRB.BINARY)
    o = m.addVars(["cpu", "disco"], range(T), lb=0)
    b = {r: base(T, esc[r]) for r in ("cpu", "disco")}
    for r in ("cpu", "disco"):
        for t in range(T):
            expr = gp.quicksum(x[n, d] * p[n][r][t - d] for n in nombres for d in DELAYS
                               if 0 <= t - d < len(p[n][r]) and p[n][r][t - d] > 1e-6)
            m.addConstr(o[r, t] >= (b[r][t] + expr) / esc[r] - 1)
    m.addConstrs(x.sum(n, "*") == 1 for n in nombres)
    m.setObjective(o.sum() + LAMBDA * gp.quicksum(PRIORIDAD.get(n, 1) * d / 60 * x[n, d]
                                                  for n in nombres for d in DELAYS), GRB.MINIMIZE)
    t0 = time.perf_counter()
    m.optimize()
    sol = {n: next(d for d in DELAYS if x[n, d].X > 0.5) for n in nombres}
    return sol, time.perf_counter() - t0, m.MIPGap, m.NumVars, m.NumConstrs


def main():
    perf = perfiles_promedio()
    resultados = {}
    for nombre_esc, esc in ESCENARIOS.items():
        p, T = preparar(perf, esc)
        nombres = list(p)
        politicas = {"TODOS-0": {n: 0 for n in nombres},
                     "UNIFORME 10 s": {n: 10 * i for i, n in enumerate(sorted(nombres, key=lambda n: -PRIORIDAD.get(n, 1)))},
                     "ACTUAL": {n: ACTUAL.get(n, 0) for n in nombres}}
        t0 = time.perf_counter()
        politicas["VORAZ"] = voraz(p, T, esc)
        t_voraz = time.perf_counter() - t0
        sol, t_milp, gap, nv, nc = milp(p, T, esc)
        politicas["MILP"] = sol
        # la version que embarca la app: sin prioridades (no las conoce), pesados primero
        sys.path.insert(0, str(AQUI.parents[1]))
        from nightkeeper.core import escalonado
        politicas["VORAZ-APP"] = escalonado.voraz(p, {"cpu": esc["cpu"], "disco": esc["disco"]})
        res = {}
        for n, r in politicas.items():
            obj, sobre, espera = objetivo(p, T, esc, r)
            pico_cpu = max(cargas(p, T, esc, r)["cpu"]) / esc["cpu"]
            pico_dis = max(cargas(p, T, esc, r)["disco"]) / esc["disco"]
            res[n] = {"retrasos": r, "objetivo": round(obj, 3), "sobrecarga": round(sobre, 3),
                      "espera_ponderada_min": round(espera, 3), "pico_cpu": round(pico_cpu, 3),
                      "pico_disco": round(pico_dis, 3)}
        res["_tiempos"] = {"voraz_s": round(t_voraz, 3), "milp_s": round(t_milp, 3), "gap": gap,
                           "variables": nv, "restricciones": nc}
        resultados[nombre_esc] = res
        print(f"\n== {nombre_esc} ==  (MILP {nv} vars, {nc} restr, {t_milp:.2f} s; voraz {t_voraz:.2f} s)")
        for n, r in res.items():
            if n.startswith("_"):
                continue
            print(f"{n:14} obj={r['objetivo']:8.3f} sobrecarga={r['sobrecarga']:8.3f} "
                  f"pico cpu={r['pico_cpu']:.2f} disco={r['pico_disco']:.2f}  {r['retrasos']}")
    (AQUI / "resultados.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False),
                                          encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
