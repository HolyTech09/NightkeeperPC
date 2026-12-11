# 5. Cuánto retrasar los programas que arrancan con Windows

**En corto.** Los «optimizadores» retrasan los programas de inicio con el mismo espacio entre cada
uno (10 s). Medimos cuánto CPU y disco usa de verdad cada uno de los 5 programas de inicio de la PC
de desarrollo al arrancar (40 s, 2 repeticiones). Con eso armamos un modelo de optimización exacto
(MILP) que reparte los retrasos para que la PC se trabe lo menos posible, sin hacer esperar de más,
y lo resolvimos con Gurobi 14 para dos tipos de PC. Lo que salió:

1. Solo 2 de los 5 programas (Discord y Steam) hacen > 99 % del trabajo de arranque.
2. En un equipo moderno **lo mejor es no retrasar nada**: retrasar solo agrega espera.
3. En un equipo viejo simulado (2 núcleos, disco duro) el mejor plan reduce la saturación 69 %
   frente a no hacer nada y 54 % frente al espaciado uniforme.
4. Una regla simple queda a 0.05 %–0.65 % del mejor plan, y es la que va en la app como
   «Escalonar automáticamente». Gurobi lo usamos para comprobar qué tan buena es la regla; la app
   no lo necesita.

## 5.1 Cómo medimos cada programa

`investigacion/e1_inicio/medir_perfiles.py`: lanza el comando de inicio tal cual y, cada 0.5 s,
suma el tiempo de CPU (en núcleos) y los bytes de disco de **todos los procesos del programa**:
los que tienen su ejecutable bajo la carpeta del programa y nacieron después del lanzamiento. Así
se cuentan los hijos aunque el padre muera, como en `Update.exe → Discord.exe`. Al final cierra
todo lo que abrió.

| Programa | CPU (núcleo·s) | Disco (MB) | Pico CPU (núcleos) | RAM (MB) | Procesos |
|---|---|---|---|---|---|
| Discord | 18.3 – 32.8 | 460 – 505 | 4.3 – 4.9 | 1 290 – 1 350 | 9–10 |
| Steam | 10.8 – 18.8 | 275 – 697 | 3.2 – 4.1 | 1 010 – 1 100 | 9 |
| Logi Download Assistant | 0.1 | ≈ 0 | 0.1 | 48 | 2 |
| PDF24 | ≤ 0.1 | ≈ 0 | 0.2 | 16 | 1 |
| Lightshot | ≈ 0 | ≈ 0 | 0.06 | 12 | 1 |

(Los rangos son las dos repeticiones; en la primera la caché de disco está más «fría».)

## 5.2 El modelo, paso a paso

El tiempo va en pasos de 1 s hasta un límite *T*; los retrasos posibles son *D* = {0, 5, …, 180}.
Hay dos recursos *r* ∈ {cpu, disco}, cada uno con capacidad *C_r*. Suponemos que el propio inicio
de sesión de Windows carga *b_r(t)* = 0.6 *C_r* e^{−t/20} (esto no lo medimos).

```
min   Σ_t Σ_r o[r,t]  +  λ Σ_i w_i Σ_d (d/60) x[i,d]
s.a.  o[r,t] ≥ ( b_r(t) + Σ_i Σ_d x[i,d] · p_{i,r}(t−d) ) / C_r − 1      ∀ r,t
      Σ_d x[i,d] = 1                                                    ∀ i
      o ≥ 0,  x ∈ {0,1}
```

*o[r,t]* es cuánto se pasa el recurso *r* de su capacidad en el segundo *t*. Sumado en todos los
segundos da lo que llamamos **saturación total**: junta cuánto tiempo y qué tan fuerte se traba la
PC. λ = 0.05 es el peso de la espera; *w_i* es la prioridad de cada programa (Discord 3, Steam y
Lightshot 2, el resto 1). Son 627–747 variables y 447–567 restricciones: cabe en la licencia
limitada de `gurobipy` que viene en PyPI.

Dos tipos de PC: **actual** (16 hilos, NVMe 1 500 MB/s, perfiles tal cual) y **vieja** (2 núcleos,
disco duro 80 MB/s, perfiles estirados ×2.5 en el tiempo: el mismo trabajo en un CPU más lento).

## 5.3 Qué tan bien sale cada forma de retrasar

| Política | Saturación actual | Saturación vieja | Objetivo vieja | Retrasos (vieja) |
|---|---|---|---|---|
| Todos a 0 s (Windows) | **0.000** | 33.79 | 33.79 | — |
| Uniforme 10 s (optimizador comercial) | 0.000 | 22.72 | 22.83 | 0/10/20/30/40 |
| Importado (30–80 s) | 0.000 | 13.02 | 13.41 | 30/40/50/70/80 |
| Regla simple con prioridades | 0.000 | 10.01 | 10.49 | Discord 95, Steam 145, resto 0 |
| **Modelo exacto (Gurobi, gap 0)** | **0.000** | 10.05 | **10.488** | Discord 85, Steam 135, resto 0 |
| Regla simple de la app (sin prioridades) | 0.000 | **9.97** | 10.56 | Discord 120, Steam 170, resto 0 |

Tiempo para resolverlo: modelo exacto 0.3 s, regla simple 0.05 s.

(«Objetivo» es la saturación más la penalización por espera; por eso la regla de la app puede tener
menos saturación y aun así un objetivo un poco peor.)

## 5.4 Qué aprendimos

1. **El mejor plan tiene una forma sencilla:** los programas ligeros a 0 s y los pesados separados
   por más tiempo del que cada uno pasa trabajando. Por eso la regla simple (acomodar primero los
   pesados, cada uno en el retraso que menos empeora las cosas) queda a < 1 %.
2. **Espaciar todo por igual casi no sirve**: 10 s es menos de lo que tarda en calmarse un programa
   Electron/CEF (~20–40 s), así que los picos se siguen encimando.
3. **Hay un límite que ningún retraso rompe**: en la PC vieja el pico de disco sigue en 2.4× la
   capacidad aun con el mejor plan, porque un solo programa (Discord) pide más de lo que da un disco
   duro. Ahí lo que sirve es quitar el programa del inicio, no retrasarlo. La app lo dice.
4. **En una PC con recursos de sobra, retrasar solo hace perder tiempo** (objetivo 0 contra 0.39 de
   lo importado). La app lo detecta y lo explica en vez de poner retrasos por costumbre.

## 5.5 Dónde pueden fallar estos números

- Los perfiles se midieron en un Ryzen 7 3700X + NVMe; la PC «vieja» es una **estimación** lineal
  (estirar ×2.5) que no toma en cuenta la competencia por la caché, el uso del archivo de paginación
  con 4 GB de RAM (Discord + Steam ya suman 2.4 GB) ni lo lento que es un disco duro para buscar.
  Por eso la app **mide en tu propia PC** en vez de usar estos perfiles.
- Solo dos repeticiones, y hay mucha diferencia entre arranque en frío y en caliente.
- *b(t)* es un supuesto; no medimos la carga del inicio de sesión.
- Medimos los programas con la sesión ya iniciada, no durante un arranque real.

## 5.6 Cómo quedó en la app

`nightkeeper/core/escalonado.py` → botón *Escalonar automáticamente* (Inicio de Windows): mide cada
programa que no esté abierto (40 s), detecta los núcleos y el tipo de disco del sistema
(`Get-PhysicalDisk`), corre la regla simple y propone el plan. Prueba:
`test_escalonado_voraz_separa_los_pesados_solo_si_hace_falta`.

## 5.7 Cómo repetirlo

```
pip install gurobipy psutil
python investigacion/e1_inicio/medir_perfiles.py 2     # abre y cierra tus programas de inicio
python investigacion/e1_inicio/modelo_escalonado.py
```
