# 6. ¿Cuándo debe correr el mantenimiento desatendido? Un óptimo que generaliza peor que una constante

**Resumen.** El mantenimiento desatendido corre con el Programador de tareas. Si a la hora elegida
la PC está apagada, Windows lo corre al siguiente arranque (`StartWhenAvailable`), justo cuando
el equipo está más cargado: lo peor para una PC vieja. Formulamos la elección de horas para tres
tareas encadenadas (actualizar → limpiar → optimizar discos) como un programa lineal entero mixto
(MILP) a partir de 16.4 semanas de historial real de encendido (758 eventos, 362 intervalos) y lo
resolvimos con Gurobi 14. **El óptimo dentro de la muestra generaliza peor que una hora fija**:
en evaluación rodante sobre 11 semanas, la hora fija acierta 88 % ± 9 % y el óptimo 64 % ± 15 %
(una versión regularizada, 73 % ± 14 %). Concluimos que la pregunta estaba mal planteada y
cambiamos el disparador: el mantenimiento corre cuando la PC lleva 10 minutos inactiva.

## 6.1 Datos

Registro `System` de Windows, últimos 120 días: arranque (`Kernel-General` 12), apagado
(`Kernel-General` 13, `EventLog` 6006/6008), suspensión (`Kernel-Power` 42) y reanudación
(`Power-Troubleshooter` 1). Una subida sin bajada antes de la siguiente subida se trata como corte
de energía y se cierra en el siguiente evento. Se publica solo la matriz agregada 7×24 (sin fechas):
`investigacion/e2_ventana/encendido.json`.

```
      00h      06h      12h      18h   23h      (. raro → @ casi siempre)
Lun  #####*:::-----------==++
Mar  +++++++++++====+===+####
Mié  ****#+==-:::::::::::=+==
Jue  =====+=-------------=+==
Vie  =====--===-------=------
Sáb  ------+*+****====+====++
Dom  +++++++*+#*#############
```

## 6.2 Modelo

Ranuras horarias *h* ∈ {0,…,167} de la semana. Puntaje aprendido
*a(h)* = P(encendida en *h* ∧ encendida en *h−1*) (encendida y «asentada», no recién prendida).

```
max  Σ_k Σ_h a(h)·y[k,h]
s.a. Σ_h y[k,h] = 1                ∀k                  cada tarea una vez
     Σ_k y[k,h] ≤ 1                ∀h                  nunca dos a la vez
     s_k = Σ_h h·y[k,h]
     s_{k+1} ≥ s_k + 1                                 orden
     s_{K−1} − s_0 ≤ W  (W = 6 h)                      mismo «momento»
     y ∈ {0,1}^{3×168}
```

504 variables binarias, ≈ 175 restricciones; Gurobi lo resuelve en ~13 ms (licencia restringida
de `pip install gurobipy` basta).

**Observación (green flag).** Con estos datos la restricción *W* nunca es activa y el óptimo pone
las tareas consecutivas; entonces un **barrido exhaustivo** de las 168 horas de inicio (H1, 0.1 ms)
es exacto, y el voraz (H2) también lo alcanzó. Gurobi sirvió como *certificado* de optimalidad de
las heurísticas, no como componente a embarcar.

## 6.3 Evaluación

1. **Partición simple** (12 semanas de ajuste, 4 de prueba): el óptimo (lunes 00–02 h) acierta
   75 % de 12 corridas; la hora fija (domingo 12–14 h), 92 %.
2. **Evaluación rodante**: para cada semana *w* ≥ 6 se ajusta con las semanas < *w* y se prueba en
   *w* (11 pliegues, 33 corridas por política).

| Política | A tiempo (media ± e.e.) |
|---|---|
| H0 hora fija domingo 12:00 | **88 % ± 9 %** |
| OPT (MILP sobre puntajes crudos) | 64 % ± 15 % |
| OPT-R (decaimiento 3 sem., suavizado ±1 h, sin 00–06 h) | 73 % ± 14 % |

## 6.4 Discusión

- **No estacionariedad.** Los hábitos cambian semana a semana (vacaciones, exámenes); el óptimo
  persigue el ruido. La regularización ayuda (+9 pp) pero no alcanza a la constante.
- **Métrica equivocada.** «Encendida» no es «disponible»: la madrugada del lunes tiene alta
  probabilidad de encendido *porque alguien la está usando*, exactamente cuando no conviene
  mantenerla. Optimizar la métrica empeoró el objetivo real (ley de Goodhart).
- **Reformulación.** El Programador de tareas ya sabe esperar inactividad. La política final:
  disparo semanal + `RunOnlyIfIdle` (`IdleDuration=10 min`, `WaitTimeout=8 h`,
  `StopOnIdleEnd=false`, `RestartOnIdle=false`) + `StartWhenAvailable`. Un arranque perdido ya no
  corre en el arranque: espera a que la PC esté inactiva. Ya empezada, la corrida no se detiene si
  alguien vuelve a usar la PC (antes `StopOnIdleEnd=true` la cortaba, y con ella el instalador que
  winget hubiera dejado a medias); `programada.reparar` rehace las tareas viejas.
- **Instrumentación para validarlo.** Cada corrida escribe `corridas_programadas.jsonl` con minutos
  desde el arranque, energía y duración; con datos de varias PCs se podrá medir la política nueva.

## 6.5 Amenazas a la validez

Una sola PC y un solo usuario; 11 pliegues; la hora fija coincide por azar con un hábito del
usuario (domingo a mediodía), así que su 88 % no es generalizable a otras PCs — el argumento a favor
del disparo por inactividad es que **no depende** de ese azar.

## 6.6 Reproducir

```
pip install gurobipy
python investigacion/e2_ventana/historial_encendido.py
python investigacion/e2_ventana/modelo_ventana.py
python investigacion/e2_ventana/evaluacion_rodante.py
```
