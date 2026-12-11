# 18. Lo nuevo de la 1.9: espacio, Mi equipo, restauración, hibernación y más

La auditoría de la 1.8.0 dejó seis puntos de «falta esto»: cosas que un usuario espera de
un programa de mantenimiento. Para la 1.9.0 las hicieron cinco agentes al mismo tiempo, uno por
función y cada uno en sus propios archivos. Después, otro agente las conectó al menú, al tema y al
Panel, y revisó cada sección en capturas a 1400×900 y a 1060×560.

| Punto de la auditoría | Función | Dónde vive | ¿Cambia el sistema? |
|---|---|---|---|
| n=17 | Analizador de espacio | sección nueva **Espacio en disco** | solo manda a la papelera lo que elijas |
| n=40, n=52 | Ficha del equipo, batería y Windows Update | sección nueva **Mi equipo** | no: solo lee |
| n=39 | Gestor de puntos de restauración | Herramientas → *Puntos de restauración* | crear, borrar viejos o encender la protección, siempre preguntando antes |
| n=18 | Restos de actualizaciones de Windows | Limpieza, grupo *Restos de Windows* | borra, desmarcado y con advertencia |
| n=74 | Archivo de hibernación | Rendimiento, tarjeta *Archivo de hibernación* | `powercfg`, solo con un botón |
| n=19 | Tareas programadas que arrancan con la sesión | Inicio de Windows | activa o desactiva (reversible) |

## 18.1 Cómo entraron al menú y al resto de la app

- **Menú.** Ahora hay 11 secciones: Panel, Limpieza, **Espacio en disco**, Rendimiento,
  Desinstalador, Actualizar programas, Drivers, Inicio de Windows, Privacidad, Herramientas y **Mi
  equipo**. «Espacio en disco» va junto a Limpieza porque se usa igual: para recuperar espacio.
  «Mi equipo» va al final porque solo informa.
- **Atajos.** Ctrl+1 a Ctrl+9, y Ctrl+0 para la décima sección (Herramientas). La undécima no tiene
  atajo: `QKeySequence("Ctrl+10")` no existe (`ventana.atajo`).
- **Alto mínimo.** Para que 11 botones quepan en 560 px de alto, el botón del menú bajó de 40 a 34 px
  y el espacio entre botones de 4 a 2. El aviso «Sin administrador» se acortó a dos renglones; la explicación completa quedó en su tooltip. Sin ese recorte, el aviso se encimaba
  con la nota de la carpeta de datos.
- **Colores** (`tema.SECCIONES`). Los dos agentes propusieron lima por su cuenta. Se quedó así:

  | Sección | Colores | Tono | Por qué |
  |---|---|---|---|
  | Espacio en disco | lima `#A3E635` / `#65A30D`, texto oscuro | 82° | el único hueco entre el ámbar (43°) y el VERDE de «bien» (158°) |
  | Mi equipo | fucsia `#E879F9` / `#C026D3`, texto oscuro | 292° | entre el violeta de Drivers (258°) y el coral del Desinstalador (330°), lejos del ROJO de error (351°) |

  `tests/test_f_integracion.py` revisa que cada color nuevo quede a 30° o más de las demás secciones
  y de VERDE, AMBAR y ROJO. En Mi equipo, «la batería está bien» y «0 por instalar» usan VERDE,
  porque son estados, no adorno.
- **Iconos** (`efectos._TRAZOS` y `comunes.ICONOS`): «espacio», un pastel con una rebanada separada,
  y «equipo», un monitor con un chip. Los arreglos temporales que tenían las páginas mientras no
  existía el icono (`setdefault` en `_TRAZOS` y un mosaico propio) se quitaron.
- **Enlaces.**
  - Panel: el análisis mide el espacio libre del disco de Windows. Si queda menos del 10 % o menos
    de 5 GB, aparece en ámbar «Queda poco espacio en C:» con el botón *Ver qué lo ocupa*.
  - Herramientas, grupo «Recuperar espacio»: tarjeta *¿Qué me llena el disco?*, que abre la sección.
  - `ventana.ir_a_nombre("Puntos de restauración")` lleva a la tarjeta de Herramientas, igual que ya
    se hacía con «Salud de los discos».
  - En la bitácora del Panel, las tareas de inicio salen como «Tarea:» y la ficha dice «programas y
    tareas».

## 18.2 Espacio en disco: qué te llena el disco (`core/espacio.py`, `gui/pagina_espacio.py`)

**Cómo funciona.**
- Recorre con `os.scandir` y una pila propia, sin recursión, y avisa el avance cada 0.15 s.
- No sigue enlaces ni uniones (reutiliza `duplicados._es_enlace`), pero sí entra en los reparse
  points de OneDrive. Los archivos que están solo en la nube se cuentan aparte y no se descargan.
- Arma un árbol de `Nodo` con el tamaño total y el propio, archivos, subcarpetas y último cambio.
  Guarda los 500 archivos más grandes y hasta 3000 candidatos de 20 MB o más para «grandes y
  viejos». Ese filtro (meses sin cambios y tamaño mínimo) se recalcula sin volver a leer el disco.
- La vista de carpetas es un `QTreeView` con un modelo propio que solo pide las filas visibles.
- *Mandar a la papelera* pregunta con `peligro=True` y «Cancelar» por defecto, y corre con
  `en_fondo(ocupado=…)`. Al terminar, descuenta del árbol solo lo que de verdad ya no existe.

**Lo que nunca deja quitar** (`protegida`):
- discos completos, pagefile, hiberfil y swapfile;
- Windows, Program Files, ProgramData, Recovery, `$Recycle.Bin` y `$Windows.~BT`/`~WS`;
- `C:\Users`, la raíz de cada perfil y las carpetas principales completas (Documentos, AppData…);
- los respaldos de NightkeeperPC;
- en cualquier disco, `$Recycle.Bin` y `System Volume Information`;
- los registros de un perfil (`NTUSER.DAT*`, `UsrClass.dat*`): el de otro usuario no está abierto
  y se podría mover, y ese perfil ya no entraría.

Los nombres cortos 8.3 (`PROGRA~1`) se pasan a su nombre largo antes de revisar. Además se revisa
la ruta real: si la carpeta analizada pasa por una unión o un enlace (por ejemplo `D:\atajo` que
apunta a `C:\ProgramData`), cuenta a dónde apunta, no el nombre del atajo.

**Medición en la PC de desarrollo** (solo lectura):

| Qué | Archivos | Carpetas | Primera vez | Después |
|---|---|---|---|---|
| Perfil del usuario (40.6 GB) | 167 852 | 27 764 | 6.1 s | 4.7 s |
| C: completo | 465 831 | 82 774 | 15.1 s | 10.1–10.4 s |

## 18.3 Mi equipo: la ficha de tu PC, la batería y Windows Update (`core/equipo.py`, `gui/pagina_equipo.py`)

- `leer_ficha()` hace **una** llamada a PowerShell (unos 4 s). Cada parte va en su propio `try`:
  Windows (la edición sale de `Caption`, porque `ProductName` dice «Windows 10» en Windows 11), CPU,
  RAM (tipo DDR por SMBIOS, MT/s y ranuras), gráficas, placa, BIOS, discos (`Get-PhysicalDisk`; si
  falla, `Win32_DiskDrive`), último arranque, batería y Windows Update.
- **Batería.** Usa la capacidad de diseño y la de carga completa de `root\wmi`. Si faltan, recurre
  a `powercfg /batteryreport /xml`, que escribe a un archivo temporal propio y luego lo borra. Los
  niveles: 80 % o más está bien; de 50 a 79 % está gastada; menos de 50 %, conviene cambiarla.
- **Windows Update.** Lee el reinicio pendiente (las mismas claves que `programada`), las pausas
  (`UX\Settings Pause*`; las vencidas no cuentan), la política NoAutoUpdate, el inicio de `wuauserv`
  y la última instalación y búsqueda. *Buscar ahora* pregunta en línea, sin descargar ni instalar.
  En la PC de desarrollo tardó de unos segundos a 49 s.
- Ningún botón pausa, reanuda ni instala. Si las actualizaciones están en pausa hasta 2077, la
  página lo avisa y sugiere reanudarlas desde Configuración.

## 18.4 Ver, crear y borrar puntos de restauración (`core/restauracion.py`, Herramientas)

- `leer()` hace una llamada a PowerShell (0.8 s) con `Get-ComputerRestorePoint`, `Win32_ShadowStorage`
  y `Win32_ShadowCopy`. No usa `vssadmin list`, que escribe en el idioma de Windows y con fechas
  regionales. Que la protección esté encendida se lee del registro (`SPP\Clients`), solo lectura.
- *Crear uno ahora* usa `sistema.crear_punto_restauracion` y compara el número del último punto
  antes y después. Así detecta cuando Windows no crea uno porque ya hay otro de las últimas 24 horas,
  algo que Windows no reporta como error.
- *Borrar los viejos* conserva siempre la instantánea más reciente de C:. Pregunta con el número
  exacto y «No» por defecto, y antes de borrar vuelve a leer: si la lista cambió desde que el
  usuario la vio, no borra nada.
  - **Diferencia con lo que pedía la auditoría:** n=39 pedía no ofrecer borrar. Se ofreció con esas protecciones;
    para quitarlo basta con ocultar `b_borrar`.
- De paso se arregló un bug de estilo: un `background: transparent` sin selector se heredaba a todos
  los hijos de Herramientas. Por eso los botones de peligro salían sin rojo y las tarjetas sin vidrio.

## 18.5 Borrar Windows.old y los restos de actualizaciones (`core/limpieza.py`)

- Hay cinco categorías nuevas: `Windows.old`, `$WINDOWS.~BT`, `$Windows.~WS`, `$WINDOWS.~Q` y `ESD`,
  en la letra de `%SystemDrive%`. Solo aparecen si la carpeta existe.
  - Siempre empiezan desmarcadas y piden administrador.
  - Llevan advertencia, así que el Panel y la tarea automática nunca las incluyen.
  - Se saltan si está abierto un instalador de Windows (SetupHost, MediaCreationTool…).
- **Por qué no `takeown`/`icacls`.** Se probaron en carpetas de prueba con un *junction* que apuntaba
  fuera:
  - `takeown /R /D Y` cambió el dueño de lo que había al otro lado;
  - `icacls /T` cambió sus permisos;
  - `robocopy /MIR /B /XJ` lo borró.

  `Windows.old` tiene *junctions* así hacia `C:\ProgramData` y `C:\Users` del Windows actual.
- **Cómo se borra.** `borrar_arbol` usa la API de Windows en modo respaldo (SeBackup y SeRestore),
  sin cambiar dueños ni permisos. Cada enlace se abre como enlace, así que se borra el enlace y no
  su destino. `comprobar_raiz` solo acepta exactamente una de las rutas de `rutas_restos()` y
  rechaza enlaces y rutas que pasen por uno.

## 18.6 Achicar o apagar el archivo de hibernación (`core/rendimiento.py`, Rendimiento)

- `hibernacion()` solo lee el registro, el tamaño de `hiberfil.sys` y si hay batería.
- Los botones cambian según el estado:

  | Estado | Botones |
  |---|---|
  | Completa | *Reducir* · *Apagar hibernación* |
  | Reducida | *Volver a completa* · *Apagar hibernación* |
  | Apagada | *Encender* · *Encender reducida* |

  Cada uno corre `powercfg /hibernate on|off` y `/type reduced|full`, y se detiene en el primer
  error.
- La confirmación dice que *Reducir* quita «Hibernar» del menú de apagado y que *Apagar* quita también
  el Inicio rápido. En portátiles avisa en ámbar. Nunca corre desde «Arreglar todo» ni desde la
  tarea automática.

## 18.7 Tareas de otros programas que arrancan con Windows (`core/inicio.py`, Inicio de Windows)

- Lee `System32\Tasks` directo (0.09 s); sin permiso, usa `Get-ScheduledTask` (1.6 s). Solo entran:
  - tareas con LogonTrigger o BootTrigger encendido;
  - con acción Exec;
  - fuera de `\Microsoft\`, `\NightkeeperPC\` y `\CleanPC\`.
- El editor sale de la firma del ejecutable. Si no hay firma válida, del autor de la tarea.
- Se activan y desactivan con `Enable-`/`Disable-ScheduledTask`, que es reversible. Desactivar una
  tarea «al arrancar Windows» pide confirmación con «No» por defecto.
- `retrasar` y `quitar_retraso` rechazan tareas ajenas: nunca se borra (Unregister) una tarea de
  otro programa. El escalonado (cap. 5) no las mide.
- En la PC de desarrollo aparecen 4: Brave, Google Updater, Edge Update y el watchdog de Proton VPN.
  El conteo del Panel subió de 6 a 8 activos, lo cual es correcto: también arrancan solas.

## 18.8 Cómo lo probamos

- **Pruebas unitarias.** `python -m pytest tests -q` da 274 pasadas:
  - `test_f_espacio` (38) y `test_f_equipo` (33);
  - `test_f_restauracion` (20) y `test_f_inicio` (20);
  - `test_f_limpieza` (15), con *junction*, enlace duro y archivo de solo lectura reales en una
    carpeta temporal;
  - `test_f_integracion` (6).
- **Prueba rápida de que todo abre** (prueba de humo). `VentanaPrincipal` offscreen recorre las 11 secciones y los enlaces nuevos sin
  excepciones ni tareas colgadas. Se arregló una advertencia de Qt previa: Limpieza calculaba la
  letra de los títulos de grupo con `pointSizeF()`, que vale −1 cuando la letra se fija en píxeles.
- **Capturas** con `herramientas_dev/capturas.py` a 1400×900 y 1060×560, más el menú sin
  administrador. `NK_ESPERA=7000` deja que Mi equipo termine de leer.

## 18.9 Lo que no pudimos probar de verdad y dónde las cifras pueden engañar

- **Nada que cambie el sistema se corrió de verdad.** Ni crear o borrar puntos, ni `powercfg`, ni
  `Enable-`/`Disable-ScheduledTask`, ni borrar Windows.old. Todo eso está probado con
  `monkeypatch` o en carpetas temporales. La PC de desarrollo no tiene Windows.old ni batería, y
  tiene la hibernación apagada.
- **Enlaces duros.** El analizador de espacio cuenta dos veces los enlaces duros de WinSxS con
  System32: en C: sumó 130.5 GB con 114.4 GB usados. La página lo explica cuando el total pasa lo
  usado.
- **Una sola PC.** Las cifras de batería, de los discos y de Windows Update salen de una PC de
  escritorio. Una portátil o un Windows en otro idioma pueden dar datos distintos. Por eso las
  lecturas no dependen de textos localizados.
- **Revisión visual.** Las capturas no pulsan botones: los estados después de analizar, borrar o
  cambiar se revisaron con datos de prueba en la prueba rápida de cada agente.
