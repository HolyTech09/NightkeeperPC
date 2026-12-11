# 6. A qué hora conviene el mantenimiento automático

**En corto.** El mantenimiento sin supervisión corre con el Programador de tareas. Si a la hora
elegida la PC está apagada, Windows lo corre en el siguiente arranque (`StartWhenAvailable`),
justo cuando el equipo está más cargado: lo peor para una PC vieja. Quisimos elegir las horas de
tres tareas en cadena (actualizar → limpiar → optimizar discos) con un modelo de optimización
exacto (MILP), usando 16.4 semanas de historial real de encendido (758 eventos, 362 intervalos),
y lo resolvimos con Gurobi 14. **La hora «óptima» según el historial le atina menos a las semanas
nuevas que una hora fija**: probando semana por semana durante 11 semanas, la hora fija acierta
88 % ± 9 % y la del modelo exacto 64 % ± 15 % (una versión suavizada, 73 % ± 14 %). La pregunta
estaba mal hecha, así que cambiamos el disparador: el mantenimiento corre cuando la PC lleva
10 minutos sin usarse.

## 6.1 De dónde salen los datos

Registro `System` de Windows, últimos 120 días: arranque (`Kernel-General` 12), apagado
(`Kernel-General` 13, `EventLog` 6006/6008), suspensión (`Kernel-Power` 42) y reanudación
(`Power-Troubleshooter` 1). Si la PC se prende y se vuelve a prender sin que haya un apagado en
medio, lo contamos como un corte de luz y lo cerramos en el siguiente evento. Solo publicamos la
tabla resumida de 7 días × 24 horas (sin fechas): `investigacion/e2_ventana/encendido.json`.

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

## 6.2 El modelo, paso a paso

La semana se parte en horas *h* ∈ {0,…,167}. A cada hora le damos un puntaje sacado del historial:
*a(h)* = P(encendida en *h* ∧ encendida en *h−1*), o sea, que esté prendida y ya «asentada», no
recién encendida.

```
max  Σ_k Σ_h a(h)·y[k,h]
s.a. Σ_h y[k,h] = 1                ∀k                  cada tarea una vez
     Σ_k y[k,h] ≤ 1                ∀h                  nunca dos a la vez
     s_k = Σ_h h·y[k,h]
     s_{k+1} ≥ s_k + 1                                 orden
     s_{K−1} − s_0 ≤ W  (W = 6 h)                      mismo «momento»
     y ∈ {0,1}^{3×168}
```

504 variables de sí/no y ≈ 175 restricciones; Gurobi lo resuelve en ~13 ms (basta la licencia
limitada que trae `pip install gurobipy`).

**Una buena señal.** Con estos datos la regla de las 6 horas (*W*) nunca llega a estorbar y el mejor
plan siempre pone las tareas una tras otra. Entonces basta con **probar las 168 horas de inicio una
por una** (H1, 0.1 ms) para dar con la respuesta exacta, y la regla simple (H2) también llegó a ella.
Gurobi sirvió para comprobar que esos atajos dan el mejor resultado, no como algo que vaya dentro
de la app.

## 6.3 Cómo lo probamos

1. **Una sola división** (12 semanas para aprender, 4 para probar): la hora del modelo (lunes
   00–02 h) atina en 75 % de 12 corridas; la hora fija (domingo 12–14 h), en 92 %.
2. **Semana por semana**: para cada semana *w* ≥ 6, el modelo aprende con las semanas anteriores
   y se prueba en la semana *w* (11 rondas, 33 corridas por política).

| Política | A tiempo (media ± e.e.) |
|---|---|
| H0 hora fija domingo 12:00 | **88 % ± 9 %** |
| OPT (modelo exacto sobre los puntajes tal cual) | 64 % ± 15 % |
| OPT-R (cada semana vieja pesa menos: a las 3 sem. vale la mitad; promedia ±1 h, sin 00–06 h) | 73 % ± 14 % |

## 6.4 Por qué ganó la hora fija y qué hicimos

- **Los hábitos cambian.** Cambian de una semana a otra (vacaciones, exámenes); el modelo termina
  persiguiendo el ruido. Suavizarlo ayuda (+9 puntos) pero no alcanza a la hora fija.
- **Medíamos lo que no era.** «Encendida» no es «libre»: la madrugada del lunes sale con mucha
  probabilidad de estar encendida *porque alguien la está usando*, justo cuando no conviene darle
  mantenimiento. Mejorar el número empeoró lo que de verdad queríamos (ley de Goodhart).
- **Cambiamos la pregunta.** El Programador de tareas ya sabe esperar a que la PC esté sin usarse.
  Así quedó: disparo semanal + `RunOnlyIfIdle` (`IdleDuration=10 min`, `WaitTimeout=8 h`,
  `StopOnIdleEnd=false`, `RestartOnIdle=false`) + `StartWhenAvailable`. Si se pierde la hora, ya no
  corre al arrancar: espera a que la PC esté sin usarse. Una vez empezada, la corrida no se detiene
  si alguien vuelve a usar la PC (antes `StopOnIdleEnd=true` la cortaba, y con ella el instalador
  que winget hubiera dejado a medias); `programada.reparar` rehace las tareas viejas.
- **Para comprobarlo después.** Cada corrida escribe en `corridas_programadas.jsonl` los minutos
  desde el arranque, la energía y la duración; con datos de varias PCs se podrá medir si la forma
  nueva funciona.

## 6.5 Dónde pueden fallar estos números

Una sola PC y un solo usuario; 11 rondas; y la hora fija coincide por suerte con un hábito del
usuario (domingo a mediodía), así que su 88 % no se puede esperar en otras PCs. Justo por eso
preferimos disparar por inactividad: **no depende** de esa suerte.

## 6.6 Cómo repetirlo

```
pip install gurobipy
python investigacion/e2_ventana/historial_encendido.py
python investigacion/e2_ventana/modelo_ventana.py
python investigacion/e2_ventana/evaluacion_rodante.py
```
