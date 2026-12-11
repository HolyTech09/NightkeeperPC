# 2. Cómo limpia sin borrar de más

**En pocas palabras.** Cada tipo de «basura» es una categoría que se describe con datos, no con
código: `(objetivos, edad_mínima, procesos, requiere_admin, marcada_por_defecto, grupo)`. Primero
se *analiza* (se hace una lista de lo que hay, sin tocar nada) y después se *limpia* (se borra esa
lista, nunca algo que se encuentre en un recorrido nuevo). Tres reglas que nunca se rompen hacen
seguro el modo automático: (I1) nunca se borra la carpeta base de un objetivo, solo lo que tiene
adentro; (I2) no se borra nada más nuevo que la edad mínima; (I3) no se borra nada si el programa
dueño está abierto. La papelera y las cookies quedan fuera del modo automático a propósito.

## 2.1 Cómo se describe una categoría

```python
Categoria("navegadores", "Caché de navegadores", "…",
          objetivos=[(r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Cache\Cache_Data", "contenido"), …],
          edad_minima_horas=0, procesos=(), marcada=True, grupo="Windows")
```

- `modo="contenido"` vacía las carpetas que coinciden con el glob (sin seguir *junctions*:
  `is_junction()` evita salirse de la carpeta — una junction a `C:\` vaciaría el disco).
- `modo="archivos"` borra los archivos que coinciden (historial y cookies de Chromium:
  `History`, `Network\Cookies` y sus `-journal`).
- Lo que tiene comando oficial usa ese comando: `Delete-DeliveryOptimizationCache`,
  `pnpm store prune`, `uv cache prune` (quitan solo lo que nadie usa: mejor que borrar todo).
- `opcional=True`: la categoría solo aparece si su glob existe en esta PC.

## 2.2 Por qué analizar y limpiar por separado

El usuario decide viendo una lista concreta (tamaño y número de archivos). Borrar *esa* lista —y no
volver a recorrer— asegura que no se borre algo que apareció entre el análisis y el clic en
«limpiar». Es el problema clásico de «revisar y luego usar» (TOCTOU): así queda limitado a
archivos que ya existían al analizar.

## 2.3 Qué se pierde si se borra cada grupo

| Grupo | Por defecto | Qué se pierde si se borra | Cuánto cuesta que vuelva |
|---|---|---|---|
| Windows (temporales, WU, miniaturas, informes) | marcado | nada | poco |
| Navegadores: historial / cookies | **desmarcado** | sesiones cerradas, historial perdido | — (no vuelve) |
| Caché de apps Electron | desmarcado | nada (requiere app cerrada) | medio (red) |
| Cachés de programación | desmarcado | nada | **mucho** (GB de descargas) |
| Prefetch | desmarcado | las apps abren más lento unos días | medio |
| Restos de Windows (Windows.old, $WINDOWS.~BT, ~WS, ~Q, C:\ESD; 1.9) | **desmarcado siempre** | ya no se puede volver a la versión anterior | — (no vuelve) |

En modo automático se limpian las categorías que marcó el usuario, menos {papelera, cookies, todo
lo que lleva advertencia}. Los restos de Windows llevan advertencia, así que nunca corren solos.
Cómo se borran sin `takeown`/`icacls`: [cap. 18](18-funciones-nuevas.md).

## 2.4 Cuánto había en la PC de desarrollo (sin borrar)

Caché de apps: Teams 527 MB, Steam 585 MB, Discord 304 MB, Claude 88 MB. Programación: pip 3.99 GB,
Playwright 1.29 GB, npm 473 MB. Por eso se separa por lo que cuesta que vuelva: lo más grande es
justo lo más caro de volver a descargar.

## 2.5 Qué se anota y qué no se vuelve a proponer

Cada limpieza escribe en `historial.jsonl` el espacio libre antes y después; lo que el usuario
rechaza se guarda en `conservar.json` con una clave normalizada y no se vuelve a proponer.
