# 5. Escalonado óptimo de los programas de inicio de Windows

**Resumen.** Los «optimizadores» retrasan los programas de inicio con un espaciado uniforme (10 s
entre cada uno). Medimos el perfil real de arranque (CPU y disco, 40 s, 2 repeticiones) de los
5 programas de inicio de la PC de desarrollo, formulamos la asignación de retrasos como un MILP
que minimiza la *sobrecarga integrada* más una penalización por espera, y lo resolvimos con
Gurobi 14 en dos escenarios de hardware. Hallazgos: (1) solo 2 de 5 programas (Discord y Steam)
explican > 99 % del trabajo de arranque; (2) en un equipo moderno **lo óptimo es no retrasar
nada** — retrasar solo agrega espera; (3) en un equipo viejo simulado (2 núcleos, disco duro) el
óptimo reduce la sobrecarga 69 % frente a no hacer nada y 54 % frente al espaciado uniforme; (4)
una heurística voraz queda a 0.05 %–0.65 % del óptimo y se embarcó en la app como «Escalonar
automáticamente». Gurobi actuó como oráculo, no como dependencia.

## 5.1 Medición

`investigacion/e1_inicio/medir_perfiles.py`: lanza el comando de inicio tal cual, y cada 0.5 s
suma sobre el **árbol de procesos** (procesos cuyo ejecutable está bajo la carpeta del programa y
que nacieron tras el lanzamiento — así se cuentan hijos aunque el padre muera, como
`Update.exe → Discord.exe`) el tiempo de CPU (en núcleos) y los bytes de E/S. Al final cierra todo
lo que abrió.

| Programa | CPU (núcleo·s) | Disco (MB) | Pico CPU (núcleos) | RAM (MB) | Procesos |
|---|---|---|---|---|---|
| Discord | 18.3 – 32.8 | 460 – 505 | 4.3 – 4.9 | 1 290 – 1 350 | 9–10 |
| Steam | 10.8 – 18.8 | 275 – 697 | 3.2 – 4.1 | 1 010 – 1 100 | 9 |
| Logi Download Assistant | 0.1 | ≈ 0 | 0.1 | 48 | 2 |
| PDF24 | ≤ 0.1 | ≈ 0 | 0.2 | 16 | 1 |
| Lightshot | ≈ 0 | ≈ 0 | 0.06 | 12 | 1 |

(Rangos = las dos repeticiones; la primera es «más fría» en caché de disco.)

## 5.2 Modelo

Tiempo discreto de 1 s, horizonte *T*; retrasos *D* = {0, 5, …, 180}. Recursos *r* ∈ {cpu, disco}
con capacidad *C_r*. Carga del propio inicio de sesión *b_r(t)* = 0.6 *C_r* e^{−t/20} (supuesto).

```
min   Σ_t Σ_r o[r,t]  +  λ Σ_i w_i Σ_d (d/60) x[i,d]
s.a.  o[r,t] ≥ ( b_r(t) + Σ_i Σ_d x[i,d] · p_{i,r}(t−d) ) / C_r − 1      ∀ r,t
      Σ_d x[i,d] = 1                                                    ∀ i
      o ≥ 0,  x ∈ {0,1}
```

*o[r,t]* es la fracción en que el recurso *r* está sobrepasado en el segundo *t*; su suma es la
**sobrecarga integrada** («cuánto tiempo y cuánto se traba»). λ = 0.05; *w_i* prioridad (Discord 3,
Steam y Lightshot 2, resto 1). 627–747 variables, 447–567 restricciones: entra en la licencia
restringida de `gurobipy` de PyPI.

Escenarios: **actual** (16 hilos, NVMe 1 500 MB/s, perfiles tal cual) y **vieja** (2 núcleos,
disco duro 80 MB/s, perfiles estirados ×2.5 en el tiempo: el mismo trabajo en un CPU más lento).

## 5.3 Resultados

| Política | Sobrecarga actual | Sobrecarga vieja | Objetivo vieja | Retrasos (vieja) |
|---|---|---|---|---|
| Todos a 0 s (Windows) | **0.000** | 33.79 | 33.79 | — |
| Uniforme 10 s (optimizador comercial) | 0.000 | 22.72 | 22.83 | 0/10/20/30/40 |
| Importado (30–80 s) | 0.000 | 13.02 | 13.41 | 30/40/50/70/80 |
| Voraz con prioridades | 0.000 | 10.01 | 10.49 | Discord 95, Steam 145, resto 0 |
| **MILP (Gurobi, gap 0)** | **0.000** | 10.05 | **10.488** | Discord 85, Steam 135, resto 0 |
| Voraz de la app (sin prioridades) | 0.000 | **9.97** | 10.56 | Discord 120, Steam 170, resto 0 |

Tiempo de solución: MILP 0.3 s, voraz 0.05 s.

## 5.4 Discusión

1. **La estructura del óptimo es simple:** los ligeros a 0 s y los pesados separados por más que su
   propio periodo de actividad. Eso explica por qué el voraz (pesados primero, cada uno en el
   retraso que menos empeora) queda a < 1 %.
2. **El espaciado uniforme es casi inútil**: 10 s es menos que el periodo activo de un programa
   Electron/CEF (~20–40 s), así que los picos se siguen encimando.
3. **Hay un piso**: en la PC vieja el pico de disco sigue en 2.4× la capacidad aun en el óptimo,
   porque un solo programa (Discord) excede por sí mismo el ancho de banda de un disco duro.
   Ningún retraso arregla eso; desactivar el programa del inicio sí. La app lo dice.
4. **En hardware sobrado, retrasar es pura pérdida** (objetivo 0 vs 0.39 de lo importado). La app
   lo detecta y lo explica en vez de aplicar retrasos por costumbre.

## 5.5 Amenazas a la validez

- Perfiles medidos en un Ryzen 7 3700X + NVMe; el escenario «vieja» es una **extrapolación** lineal
  (estirar ×2.5) que ignora la contención de caché, el *paging* con 4 GB de RAM (Discord + Steam
  ya suman 2.4 GB) y la latencia de búsqueda del disco duro. Por eso la app **mide en la propia PC**
  en vez de usar estos perfiles.
- Dos repeticiones; variación grande entre arranque frío y caliente.
- *b(t)* es un supuesto; no medimos la carga del inicio de sesión.
- Programas medidos con la sesión ya iniciada, no durante un arranque real.

## 5.6 Embarcado

`nightkeeper/core/escalonado.py` → botón *Escalonar automáticamente* (Inicio de Windows): mide cada
programa no abierto (40 s), detecta núcleos y tipo de disco del sistema (`Get-PhysicalDisk`),
corre el voraz y propone el plan. Prueba: `test_escalonado_voraz_separa_los_pesados_solo_si_hace_falta`.

## 5.7 Reproducir

```
pip install gurobipy psutil
python investigacion/e1_inicio/medir_perfiles.py 2     # abre y cierra tus programas de inicio
python investigacion/e1_inicio/modelo_escalonado.py
```
