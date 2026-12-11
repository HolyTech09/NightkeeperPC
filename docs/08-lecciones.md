# 8. Errores, aprendizajes y caminos que descartamos

Aquí va todo lo que salió mal mientras hacíamos la app, sin maquillar. Cada fallo dice **qué se
veía → por qué pasaba → cómo lo arreglamos → qué aprendimos**. Lo contamos porque casi nadie lo
cuenta, y es justo lo que más le sirve a quien intente algo parecido.

## 8.1 Bugs y cómo los arreglamos

| # | Síntoma | Causa raíz | Corrección | Lección |
|---|---|---|---|---|
| F1 | Las capturas de pantalla de prueba mostraban otras ventanas | `ImageGrab` captura el escritorio, no la ventana | `QWidget.grab()` | captura lo que pruebas, no la pantalla |
| F2 | Parches de Python generados por la terminal rompían cadenas `\N`, `\n`, `\\` | el *heredoc* de Bash en Windows reinterpreta barras | escribir los parches como archivos y ejecutarlos | nunca metas código con barras invertidas en un heredoc |
| F3 | `setSpan` con 3 argumentos | firma de Qt es `(fila, col, filas, cols)` | `(f, 0, 1, 4)` | |
| F4 | La tabla de winget se leía corrida | winget dibuja progreso con `\r` y anchos variables por idioma | normalizar `\r\n`, quedarse con el último segmento `\r`, columnas por posición del encabezado | parsear salida «para humanos» exige pruebas con la salida real (`test_tabla_de_winget`) |
| F5 | `_rutas()` devolvía `{}` | `Get-Process -Name a,b` sale con código ≠ 0 si falta uno | `; exit 0` | en PowerShell, «sin resultados» y «error» se mezclan en el código de salida |
| F6 | Advertencias de escape inválido | `'\NightkeeperPC\'` en cadena normal | cadenas crudas | |
| F7 | Borrado con comodín bloqueado por el entorno | ruta protegida | borrar archivo por archivo | |
| F8 | La migración de datos no ocurría | ya existía una carpeta destino vacía | quitarla y migrar | las migraciones deben tratar «destino vacío» como inexistente |
| F9 | El Escritorio «no existía» | estaba redirigido a otra unidad | leer `User Shell Folders` | nunca construyas rutas de carpetas conocidas a mano |
| F10 | La configuración de inicio retrasado se leía vacía | `.ini` en UTF-16 LE con BOM | `encoding="utf-16"` | revisa los bytes (`od -c`) antes de suponer codificación |
| F11 | Un desinstalador silencioso terminaba con código 1 | su script `InitializeUninstall` rechaza correr sin su UI | desinstalación forzada (§3.6) | los códigos de Inno: 1 = «no se pudo inicializar» |
| F12 | `fltmc unload` no encontraba los minifiltros | el nombre de altitud ≠ nombre del servicio | marcar servicio para borrar + archivos al reiniciar | |
| F13 | DLL imborrables | extensiones de shell cargadas en `explorer.exe` | `MoveFileEx(DELAY_UNTIL_REBOOT)` en vez de reiniciar el Explorador | no interrumpas al usuario para algo que el reinicio resuelve |
| F14 | El instalador salió como «Instalar NightkeeperPC .exe» | `for /f` + sustituciones con comillas en `cmd` | pedir la versión a Python | evita la aritmética de cadenas en `cmd` |
| F15 | Un programa medido creó una carpeta `sentry_db_*` en el directorio de trabajo | hereda el `cwd` del lanzador | lanzar con `cwd` neutro | los procesos hijos heredan tu `cwd` |
| F17 | Al reinstalar programas «faltaban» 43 de 46 que sí estaban | el lector de tablas de winget cortaba en el primer renglón sin la última columna; en `winget list` los programas sin origen no la tienen | una fila es fila si hay un espacio justo antes de la columna del id (§14.1) | prueba un lector con todas las salidas que va a leer, no solo con la que lo motivó |
| F18 | `Get-AuthenticodeSignature` fallaba con «el módulo no se pudo cargar» | `powershell.exe` lanzado desde PowerShell 7 hereda su `PSModulePath` y carga el módulo equivocado | verificar con `WinVerifyTrust` + catálogos por ctypes (§15.2), 3.8 s para 869 archivos | no dependas del entorno del proceso padre para llamar a una herramienta |
| F19 | El buscador de duplicados propuso borrar videos de un juego | la carpeta «Música» del usuario apuntaba a `Z:\` y los juegos repiten archivos a propósito | no usar raíces de disco como carpeta personal; no entrar en carpetas con `.dll`/`.sys` (§15.3) | «duplicado» no significa «sobra»: depende de quién lo usa |
| F16 | El código de salida de winget en la cuenta del usuario llegaba vacío | `echo %errorlevel%> f` con código 0 es `echo 0> f`: cmd redirige el descriptor 0 | `>"f" echo %errorlevel%` (§13.2) | en cmd, un dígito pegado a `>` es un descriptor |

## 8.2 Decisiones de diseño que nos salieron caras

- **D1. `asInvoker` + autoelevación vs. `requireAdministrator`.** Para PCs de empresa pasamos a
  `asInvoker` (así la tarea programada podía correr como usuario normal). En PCs personales eso
  solo complicaba las cosas sin ganar nada, y volvimos a `requireAdministrator`. *Lección:* quién
  va a usar la app decide cómo se manejan los permisos; déjalo escrito en lo que pedimos de la app
  (R4/R5) antes de programar.
- **D2. «La mejor hora» para el mantenimiento.** Usamos Gurobi (un programa que encuentra la
  solución óptima de un problema matemático) para calcular la mejor hora a partir del historial
  de encendido de la PC. Con días nuevos acertó **menos** que una hora fija (64 % vs. 88 %, §6).
  *Lección:* Gurobi responde exactamente la pregunta que le haces; si la respuesta correcta cambia
  de una semana a otra, la «hora óptima» solo se aprende de memoria los días pasados. Lo que
  funcionó fue **cambiar la pregunta**: correr cuando la PC lleva un rato sin usarse.
- **D3. Medir la CPU en un equipo rápido para decidir sobre equipos lentos.** En §5 está explicado
  por qué esa medición tiene límites.

## 8.3 Señales de alarma (cosas que no haremos nunca)

1. Controladores de kernel para lo que se puede hacer desde un programa normal.
2. Tareas que saltan la UAC para la interfaz.
3. Borrar entradas de inicio en vez de desactivarlas (`StartupApproved`).
4. «Limpiadores de registro» que borran claves por corazonada: mucho riesgo y ningún beneficio que
   se pueda medir.
5. Desactivar servicios de Windows Update, Defender o SmartScreen «para rendimiento».
6. Borrar cookies o vaciar la papelera sin que el usuario esté presente (lo toma por sorpresa).
7. Quitar extensiones de navegador borrando su carpeta (el navegador las marca dañadas o las
   reinstala; se abre su página de extensiones).
8. Tocar políticas puestas por la organización (se detectan y se muestran como tales).
9. Que desinstalar la herramienta rompa algo (la dependencia escondida de §7.3).
10. Ajustar algo para que mejore un número sin comprobar que sigue funcionando con datos que no se
    usaron para ajustarlo (§6).
11. Ejecutar listas de limpieza de la comunidad tal cual: winapp2.ini trae entradas que borran
    contraseñas (`logins.json`, `key4.db`), certificados o la papelera directamente (§13.1). Una
    lista de terceros se filtra con vetos propios y entra desmarcada.

## 8.4 Señales buenas (lo que funcionó)

1. Usar lo que Windows ya trae (Task Scheduler, DISM, winget, WUA, StartupApproved).
2. Respaldar antes de tocar: `.reg`, XML de tareas, papelera, punto de restauración.
3. Pruebas con la salida real de las herramientas (winget, `ImagePath` con `\??\`).
4. Buscar restos por lo que apunta a la carpeta del programa y no solo por nombre (§3.3): una
   lista de servicios, tareas, etc. con el ejecutable al que apunta cada uno, para poder preguntar
   «¿qué apunta a esta carpeta?» (un «índice invertido»).
5. Medir antes de opinar: la versión `onedir` abre 30 % más rápido (1.6 s vs. 2.3 s).
6. Gurobi como **juez**, no dentro de la app: nos dice cuándo una regla simple ya da la mejor
   respuesta posible (§5, §6), y así no hay que meter en la app un programa con licencia.
7. Registrar las condiciones de cada corrida desatendida (`corridas_programadas.jsonl`) para poder
   revisar después, con datos reales, si la regla de cuándo correr funciona.

## 8.5 Caminos y variantes que consideramos

| Variante | Estado | Motivo |
|---|---|---|
| Reescribir en C#/.NET para un exe de 5 MB | descartada (por ahora) | costo de reescritura; Python permitió iterar 10× más rápido |
| Servicio residente para monitorear instalaciones en tiempo real | descartada | R3; fotos antes/después bastan |
| Hora «inteligente» aprendida | descartada por evidencia (§6) | se reemplazó por disparo por inactividad |
| Escalonado óptimo del inicio con un modelo de optimización exacto (MILP) en la app | descartada | la regla simple queda cerca del óptimo (§5); sin licencia que embarcar |
| Soporte Windows 7/8 | descartada | Python ≥ 3.9 y Qt 6 no lo soportan |
| Panel web para administrar varias PCs | futura | encaja con «mantenimiento sin estar pegado» |
