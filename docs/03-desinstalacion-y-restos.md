# 3. Detección de restos de desinstalación: nombre, grafo de referencias y diferencia de fotos

**Resumen.** Los desinstaladores comerciales «avanzados» buscan restos por *nombre* del programa,
lo que produce falsos positivos peligrosos (borrar `%APPDATA%\Google` al quitar Chrome) y falsos
negativos (servicios llamados distinto que el producto, p. ej. `NetDataFlow` de un optimizador).
Proponemos combinar tres fuentes de evidencia: (1) búsqueda por claves de nombre con una lista de
editores genéricos, (2) un **índice invertido de referencias** del sistema (todo lo que apunta a un
ejecutable) consultado por *contención de ruta*, y (3) cuando hubo monitoreo de la instalación,
la **diferencia exacta de dos fotos** del sistema. En la desinstalación real de tres productos
IObit (§7), la fuente (2) encontró 7 servicios-controlador y 3 componentes COM que no llevan el
nombre del producto.

## 3.1 Problema

Dado un programa *P* con carpeta de instalación *I(P)*, encontrar el conjunto *R(P)* de objetos
del sistema creados por *P* que sobreviven a su desinstalador, sin incluir objetos compartidos.
Tipos de objeto: archivos/carpetas, claves y valores del registro, servicios y controladores,
tareas programadas, entradas de inicio, `App Paths`, clases COM, asociaciones de archivo y reglas
del firewall.

## 3.2 Fuente 1 — claves de nombre

`nombre_base()` normaliza el nombre visible («7-Zip 26.03 (x64)» → «7-Zip») y se generan tres
conjuntos: claves *raíz* (pueden nombrar una carpeta de primer nivel), *sub* (solo dentro de la
carpeta del editor) y *editores*. Los editores genéricos (`google`, `microsoft`, …) **nunca** son
raíz: se busca *dentro* de ellos. Prueba: `test_claves_no_marcan_editores_genericos`.

## 3.3 Fuente 2 — índice invertido de referencias (`rastreo.py`)

Se construye una sola vez un índice `Referencia(tipo, ruta, objetivo)` donde *objetivo* es la ruta
normalizada del binario al que apunta cada objeto:

| Fuente | Cómo se obtiene el objetivo |
|---|---|
| Servicios y controladores | `ImagePath` (con `\??\`, `system32\drivers` y comillas normalizados) |
| Tareas programadas | XML de `C:\Windows\System32\Tasks`, `<Exec><Command>` |
| Inicio | valores `Run`/`RunOnce` (HKLM, HKCU, WOW6432Node) |
| App Paths | valor por defecto |
| COM | `InprocServer32` / `LocalServer32` |
| Tipos de archivo | `shell\open\command` |
| Firewall | campo `App=` de la regla serializada |

Consulta: `R₂(P) = { r ∈ índice : objetivo(r) ⊂ I(P) }` (contención de prefijo con separador, para
que `C:\X` no contenga `C:\XY`; prueba `test_ruta_de_comando`). El mismo índice resuelve el problema
inverso, **restos antiguos**: `{ r : ¬existe(objetivo(r)) ∧ unidad_presente(objetivo(r)) }` (la
segunda condición evita marcar como huérfano lo que vive en una USB desconectada — fallo real
observado en las pruebas).

Complejidad: O(N) para construir (N ≈ 3–6 k objetos en una PC típica, ~2 s) y O(N) por consulta;
se reutiliza para la desinstalación por lotes.

## 3.4 Fuente 3 — diferencia de fotos (`monitor.py`)

Antes de instalar se toma una foto *F₀* = (árbol de archivos hasta profundidad 4 en las bases
conocidas, registro hasta profundidad 3, servicios, tareas, programas instalados); después *F₁*.
`R₃(P) = colapsar(F₁ \ F₀ − ruido)`, donde *ruido* es una expresión regular de rutas que cambian
solas (cachés, telemetría, la propia carpeta de NightkeeperPC) y `colapsar` quita descendientes de
objetos ya incluidos (`_quitar_anidados`, prueba homónima). La bitácora se guarda en JSON y se usa
como verdad al desinstalar.

**Limitación conocida.** Una instalación concurrente (Windows Update a la vez) contamina la
diferencia. Mitigación: la bitácora se muestra para revisión, nada se borra sin el usuario.

## 3.5 Fusión y seguridad

`R = R₁ ∪ R₂ ∪ R₃`, deduplicado por (tipo, ruta). Orden de borrado: servicios → tareas → firewall →
valores → claves → archivos (lo que corre primero, para liberar archivos bloqueados). Antes:
punto de restauración, exportación `.reg` de todas las claves y servicios, XML de cada tarea.
Archivos a la papelera (`SHFileOperation` con `FOF_ALLOWUNDO`).

## 3.6 Caso de estudio: un desinstalador que se niega

El desinstalador Inno Setup de un producto respondió `InitializeUninstall returned False` en modo
silencioso (solo acepta ser lanzado desde su propia interfaz). La desinstalación forzada (R₁ ∪ R₂
+ carpetas raíz del editor) quitó 3 minifiltros de kernel (`IUFileFilter`, `IUProcessFilter`,
`IURegistryFilter`), 4 de otro producto que su desinstalador había dejado registrados
(`AscFileFilter`, `AscRegistryFilter`, `AscFileControl`, `NetDataFlow`), tareas de «saltar UAC» y
una tarea promocional. Quedaron 3 DLL de extensión de shell cargadas en `explorer.exe`: se
programaron con `MoveFileEx(…, MOVEFILE_DELAY_UNTIL_REBOOT)` en vez de reiniciar el Explorador.

## 3.7 Trabajo futuro

Puntaje de confianza por resto (como hace Bulk Crap Uninstaller), y firmas por editor.
