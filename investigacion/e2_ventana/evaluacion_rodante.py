"""E2b - Evaluacion rodante (walk-forward) de las politicas de ventana de mantenimiento.

Para cada semana w (desde la 6.a): se ajusta con todas las semanas anteriores y se prueba en w.
Se comparan:
  H0     fija domingo 12-14 h
  OPT    optimo exacto (Gurobi; coincide con el barrido en cadena) sobre puntajes crudos
  OPT-R  optimo «robusto»: puntajes con decaimiento exponencial (vida media 3 semanas) y
         suavizado de +-1 h, y prohibidas las horas 00-06 (la PC prendida de madrugada suele ser
         alguien usandola)
Metricas por politica: a_tiempo (PC encendida a la hora de la tarea) y la media +- error estandar
entre semanas.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path

import modelo_ventana as mv

AQUI = Path(__file__).parent


def puntajes_robustos(ints, desde, hasta, vida_media_sem=3.0):
    on = mv.horas_encendidas(ints, desde, hasta)
    num, den = [0.0] * mv.H, [0.0] * mv.H
    h = desde.replace(minute=0, second=0, microsecond=0)
    while h < hasta:
        edad = (hasta - h).days / 7
        peso = 0.5 ** (edad / vida_media_sem)
        i = h.weekday() * 24 + h.hour
        den[i] += peso
        if on.get(h, 0) >= 50 and on.get(h - timedelta(hours=1), 0) >= 50:
            num[i] += peso
        h += timedelta(hours=1)
    a = [num[i] / den[i] if den[i] else 0.0 for i in range(mv.H)]
    suave = [(a[(i - 1) % mv.H] + 2 * a[i] + a[(i + 1) % mv.H]) / 4 for i in range(mv.H)]
    return [0.0 if (i % 24) < 6 else x for i, x in enumerate(suave)]


def main():
    ints = mv.cargar_intervalos()
    inicio = min(a for a, _, _ in ints)
    lunes0 = (inicio - timedelta(days=inicio.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    fin = datetime.now()
    semanas = int((fin - lunes0).days // 7)
    filas = {"H0": [], "OPT": [], "OPT-R": []}
    detalle = []
    for w in range(6, semanas):
        corte, prueba_fin = lunes0 + timedelta(weeks=w), lunes0 + timedelta(weeks=w + 1)
        a = mv.puntajes(ints, inicio, corte)
        ar = puntajes_robustos(ints, inicio, corte)
        politicas = {"H0": mv.h0(a), "OPT": mv.resolver_milp(a)[0], "OPT-R": mv.resolver_milp(ar)[0]}
        fila = {"semana": w}
        for n, horas in politicas.items():
            r, _ = mv.evaluar(ints, horas, corte, prueba_fin)
            filas[n].append(r)
            fila[n] = {"horas": horas, "a_tiempo": r}
        detalle.append(fila)
    resumen = {}
    for n, xs in filas.items():
        media = sum(xs) / len(xs)
        de = math.sqrt(sum((x - media) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0
        resumen[n] = {"media": round(media, 3), "error_estandar": round(de / math.sqrt(len(xs)), 3),
                      "semanas": len(xs)}
        print(f"{n:6} a tiempo {media:.0%} ± {de / math.sqrt(len(xs)):.0%}  ({len(xs)} semanas)")
    (AQUI / "evaluacion_rodante.json").write_text(json.dumps({"resumen": resumen, "detalle": detalle},
                                                             indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
