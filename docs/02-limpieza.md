# 2. Limpieza declarativa con invariantes de seguridad

**Resumen.** Modelamos cada clase de «basura» como una categoría declarativa
`(objetivos, edad_mínima, procesos, requiere_admin, marcada_por_defecto, grupo)` y separamos
*análisis* (inventario sin efectos) de *limpieza* (borrado del inventario, nunca de un nuevo
recorrido). Tres invariantes hacen seguro el modo desatendido: (I1) nunca se borra la base de un
objetivo, solo su contenido; (I2) nada más nuevo que la edad mínima; (I3) nada si el proceso dueño
está corriendo. La categoría «papelera» y las cookies se excluyen del modo desatendido por diseño.

## 2.1 Modelo

```python
Categoria("navegadores", "Caché de navegadores", "…",
          objetivos=[(r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Cache\Cache_Data", "contenido"), …],
          edad_minima_horas=0, procesos=(), marcada=True, grupo="Windows")
```

- `modo="contenido"` vacía carpetas que coinciden con el glob (sin seguir *junctions*:
  `is_junction()` evita escapar de la carpeta — una junction a `C:\` vaciaría el disco).
- `modo="archivos"` borra archivos que coinciden (historial y cookies de Chromium:
  `History`, `Network\Cookies` y sus `-journal`).
- Subclases para lo que tiene comando oficial: `Delete-DeliveryOptimizationCache`,
  `pnpm store prune`, `uv cache prune` (podan solo lo no referenciado: mejor que borrar).
- `opcional=True`: la categoría solo aparece si su glob existe en esta PC.

## 2.2 Por qué analizar y limpiar por separado

El usuario decide sobre un inventario concreto (tamaño y número). Borrar *ese* inventario —y no
recorrer de nuevo— garantiza que no se borre lo que apareció entre el análisis y la confirmación
(condición de carrera clásica TOCTOU, acotada a archivos que ya existían).

## 2.3 Riesgo por grupo

| Grupo | Por defecto | Riesgo si se borra | Costo de regenerar |
|---|---|---|---|
| Windows (temporales, WU, miniaturas, informes) | marcado | nulo | bajo |
| Navegadores: historial / cookies | **desmarcado** | sesiones cerradas, historial perdido | — (no se regenera) |
| Caché de apps Electron | desmarcado | nulo (requiere app cerrada) | medio (red) |
| Cachés de programación | desmarcado | nulo | **alto** (GB de descargas) |
| Prefetch | desmarcado | arranque de apps más lento unos días | medio |
| Restos de Windows (Windows.old, $WINDOWS.~BT, ~WS, ~Q, C:\ESD; 1.9) | **desmarcado siempre** | ya no se puede volver a la versión anterior | — (no se regenera) |

La política del modo desatendido es: categorías marcadas por el usuario − {papelera, cookies, todo
lo que lleva advertencia}. Los restos de Windows llevan advertencia, así que nunca corren solos.
Cómo se borran sin `takeown`/`icacls`: [cap. 18](18-funciones-nuevas.md).

## 2.4 Medición en la PC de desarrollo (sin borrar)

Caché de apps: Teams 527 MB, Steam 585 MB, Discord 304 MB, Claude 88 MB. Programación: pip 3.99 GB,
Playwright 1.29 GB, npm 473 MB. Esto motiva la separación por costo de regeneración: lo más grande
es justamente lo más caro de volver a descargar.

## 2.5 Bitácora y conservación

Cada limpieza escribe `historial.jsonl` con espacio libre antes/después; lo que el usuario
rechaza se guarda en `conservar.json` con una clave normalizada y no se vuelve a proponer.
