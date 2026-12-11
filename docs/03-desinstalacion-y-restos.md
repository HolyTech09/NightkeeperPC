# 3. Cómo encuentra lo que deja un programa al desinstalarlo

**En pocas palabras.** Los desinstaladores comerciales «avanzados» buscan restos por el *nombre*
del programa. Eso falla de dos maneras: marca cosas que no debe (borrar `%APPDATA%\Google` al
quitar Chrome) y se le escapan otras (servicios con un nombre distinto al del producto, p. ej.
`NetDataFlow` de un optimizador). NightkeeperPC junta tres fuentes: (1) búsqueda por nombre, con
una lista de editores genéricos que nunca se tratan como restos; (2) una lista de **todo lo que en
el sistema apunta a un ejecutable** (servicios, tareas, inicio…), donde se busca qué apunta dentro
de la carpeta del programa; y (3) si se vigiló la instalación, la **diferencia exacta entre dos
fotos** del sistema, antes y después. Al desinstalar de verdad tres productos IObit (§7), la
fuente (2) encontró 7 servicios-controlador y 3 componentes COM que no llevan el nombre del
producto.

## 3.1 Qué hay que encontrar

Tenemos un programa *P* instalado en la carpeta *I(P)*. Hay que encontrar *R(P)*: todo lo que *P*
creó en el sistema y que sigue ahí después de su desinstalador, sin incluir cosas que comparte con
otros programas. Puede ser: archivos/carpetas, claves y valores del registro, servicios y
controladores, tareas programadas, entradas de inicio, `App Paths`, clases COM, asociaciones de
archivo y reglas del firewall.

## 3.2 Fuente 1 — buscar por el nombre

`nombre_base()` limpia el nombre visible («7-Zip 26.03 (x64)» → «7-Zip») y con él se arman tres
listas de claves: *raíz* (pueden ser el nombre de una carpeta de primer nivel), *sub* (solo cuentan
dentro de la carpeta del editor) y *editores*. Los editores genéricos (`google`, `microsoft`, …)
**nunca** son raíz: se busca *dentro* de ellos. Prueba: `test_claves_no_marcan_editores_genericos`.

## 3.3 Fuente 2 — qué apunta a la carpeta del programa (`rastreo.py`)

Una sola vez se arma una lista `Referencia(tipo, ruta, objetivo)`, donde *objetivo* es la ruta
normalizada del ejecutable al que apunta cada cosa. Es un «índice invertido»: en vez de preguntar
«¿a qué apunta este servicio?», permite preguntar «¿qué apunta a esta carpeta?».

| Fuente | De dónde se saca el objetivo |
|---|---|
| Servicios y controladores | `ImagePath` (con `\??\`, `system32\drivers` y comillas normalizados) |
| Tareas programadas | XML de `C:\Windows\System32\Tasks`, `<Exec><Command>` |
| Inicio | valores `Run`/`RunOnce` (HKLM, HKCU, WOW6432Node) |
| App Paths | valor por defecto |
| COM | `InprocServer32` / `LocalServer32` |
| Tipos de archivo | `shell\open\command` |
| Firewall | campo `App=` de la regla serializada |

La búsqueda es: `R₂(P) = { r ∈ índice : objetivo(r) ⊂ I(P) }`, o sea, todo lo que apunta a algo
dentro de la carpeta del programa (se compara el inicio de la ruta incluyendo el separador, para
que `C:\X` no cuente como dueña de `C:\XY`; prueba `test_ruta_de_comando`). La misma lista sirve
para lo contrario, encontrar **restos viejos**: `{ r : ¬existe(objetivo(r)) ∧ unidad_presente(objetivo(r)) }`,
es decir, cosas que apuntan a un archivo que ya no existe en una unidad que sí está conectada (la
segunda condición evita marcar como huérfano lo que vive en una USB desconectada — nos pasó en las
pruebas).

Cuánto tarda: armar la lista es O(N) (N ≈ 3–6 k objetos en una PC típica, ~2 s) y cada búsqueda
también es O(N); se reutiliza al desinstalar varios programas de una vez.

## 3.4 Fuente 3 — comparar fotos de antes y después (`monitor.py`)

Antes de instalar se toma una foto *F₀* = (árbol de archivos hasta profundidad 4 en las carpetas
base conocidas, registro hasta profundidad 3, servicios, tareas, programas instalados); después,
*F₁*. `R₃(P) = colapsar(F₁ \ F₀ − ruido)`: lo que está en la segunda foto y no en la primera, menos
el *ruido* (una expresión regular con rutas que cambian solas: cachés, telemetría, la propia carpeta
de NightkeeperPC). `colapsar` quita lo que está dentro de algo ya incluido (`_quitar_anidados`, con
su prueba del mismo nombre). La bitácora se guarda en JSON y al desinstalar se toma como la
referencia buena.

**Lo que se sabe que falla.** Si se instala otra cosa al mismo tiempo (Windows Update, por
ejemplo), la diferencia se ensucia. Para eso la bitácora se muestra para revisarla y no se borra
nada sin el usuario.

## 3.5 Cómo se juntan las tres fuentes y en qué orden se borra

`R = R₁ ∪ R₂ ∪ R₃`, sin repetidos por (tipo, ruta). Orden de borrado: servicios → tareas → firewall
→ valores → claves → archivos (primero lo que corre, para que suelte los archivos bloqueados).
Antes de borrar: punto de restauración, exportación `.reg` de todas las claves y servicios, XML de
cada tarea. Los archivos van a la papelera (`SHFileOperation` con `FOF_ALLOWUNDO`).

## 3.6 Un desinstalador que se negaba a irse

El desinstalador Inno Setup de un producto respondió `InitializeUninstall returned False` en modo
silencioso (solo acepta que lo abran desde su propia ventana). La desinstalación forzada (R₁ ∪ R₂
+ carpetas raíz del editor) quitó 3 minifiltros de kernel (`IUFileFilter`, `IUProcessFilter`,
`IURegistryFilter`), 4 de otro producto que su desinstalador había dejado registrados
(`AscFileFilter`, `AscRegistryFilter`, `AscFileControl`, `NetDataFlow`), tareas de «saltar UAC» y
una tarea de publicidad. Quedaron 3 DLL de extensión de shell cargadas en `explorer.exe`: se
programaron para borrarse al reiniciar con `MoveFileEx(…, MOVEFILE_DELAY_UNTIL_REBOOT)` en vez de
reiniciar el Explorador.

## 3.7 Lo que falta

Un puntaje de confianza para cada resto (como hace Bulk Crap Uninstaller), y firmas por editor.
