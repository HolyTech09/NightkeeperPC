# NightkeeperPC

*El que cuida la PC mientras nadie la usa.* Mantenimiento preventivo de software para
computadoras viejas y no tan viejas, pensado para dejarse instalado y funcionar solo.
(Antes se llamaba CleanPC; al abrirse migra las tareas y la carpeta de datos de esa versión.)

Programa de mantenimiento para Windows que reemplaza a IObit Advanced SystemCare, Driver Booster
e IObit Uninstaller, con las funciones «Pro» incluidas y sin anuncios. Usa solo herramientas
que Windows ya trae: no instala nada extra ni descarga drivers de páginas raras.

![NightkeeperPC en uso: análisis del Panel, secciones y modo oscuro](docs/img/demo.gif)

**[Descargar la última versión](https://github.com/HolyTech09/NightkeeperPC/releases/latest)**: instalador para Windows 10 y 11, o el `.exe` portable.

| | |
|---|---|
| ![Panel](docs/img/panel.png) | ![Panel en modo oscuro](docs/img/panel_oscuro.png) |
| **Panel**: revisa la PC en un minuto y dice qué está bien y qué no. | **Modo oscuro**: automático con Windows, o claro u oscuro a mano. |
| ![Limpieza](docs/img/limpieza.png) | ![Espacio en disco](docs/img/espacio.png) |
| **Limpiar**: temporales, cachés y restos de actualizaciones. | **Espacio en disco**: qué llena el disco y la hibernación. |
| ![Programas](docs/img/desinstalador.png) | ![Al iniciar Windows](docs/img/inicio.png) |
| **Programas**: desinstala y busca los restos que quedan. | **Al iniciar Windows**: qué se abre solo y cuánto pesa en el arranque. |

## Cómo abrirlo

- Doble clic en **`NightkeeperPC.exe`** (o en `NightkeeperPC.bat`, que hace lo mismo). Windows pedirá permiso
  de administrador: el `.exe` siempre abre como administrador, porque sin eso la mayoría de las
  funciones se desactivan. Si lo abriste sin permisos, el botón *Reabrir como administrador* de la
  barra de título lo cierra y lo vuelve a abrir con ellos (si dices que no, todo sigue igual).
- **En PCs de empresa** donde el administrador es otra cuenta: NightkeeperPC detecta quién tiene la
  sesión abierta y trabaja sobre *tu* perfil, tus carpetas (aunque estén en OneDrive) y tu parte
  del registro, no sobre la del administrador.
- Si quieres un acceso en el escritorio: clic derecho sobre `NightkeeperPC.exe` → *Mostrar más opciones*
  → *Enviar a* → *Escritorio (crear acceso directo)*.

Para correrlo desde el código hace falta Python 3.11 o más nuevo y `python -m pip install -r requirements.txt`.
Después de cambiar el código, `construir_exe.bat` vuelve a generar `NightkeeperPC.exe`
(antes hay que instalar PyInstaller una vez: `python -m pip install pyinstaller`).

## Qué hace cada sección

Cada sección tiene su color (Limpieza menta, Espacio en disco lima, Rendimiento ámbar, Programas
coral, Actualizar azul, Drivers violeta, Al iniciar Windows cielo, Privacidad índigo, Herramientas acero, Mi
equipo fucsia) y una cabecera con sus
datos clave, para ubicarte de un vistazo. El logo es un búho: el que cuida tu PC de noche.

**Panel.** La pantalla de inicio. El botón grande *Analizar* revisa todo a la vez (basura, RAM,
programas de arranque, restos de programas borrados y drivers con problemas) y da una
calificación de salud de 0 a 100. Mientras analiza, una bitácora muestra cada cosa que revisa
(cada carpeta de basura con lo que encontró, cada programa de arranque, cada resto, los drivers con
problema) y los cinco pasos se van marcando. *Limpiar y liberar memoria* borra la basura y libera la RAM; lo demás se
revisa en su sección con el botón de cada tarjeta. La ficha *Liberado* muestra cada limpieza con el
espacio libre del disco antes y después, y cuánto has liberado en total. Si al analizar queda
poco espacio en el disco de Windows, te ofrece ir a *Espacio en disco*.

**Limpieza.** Pulsa *Analizar* para ver cuánto ocupa cada cosa: temporales tuyos y de Windows,
descargas viejas de Windows Update, caché de optimización de distribución, informes de errores,
miniaturas, caché de navegadores (Chrome, Edge, Brave, Vivaldi, Opera, Firefox; no toca
contraseñas, historial ni sesiones), caché de gráficos y papelera. Marca lo que quieras y pulsa
*Limpiar lo marcado*. Los temporales de las últimas 2 horas se respetan y lo que está en uso se salta.
- **Navegadores: historial y cookies** de Chrome, Edge, Brave y Vivaldi, y cookies de Firefox.
  Vienen desmarcadas: borrar las cookies cierra tus sesiones en todas las páginas. No tocan
  favoritos ni contraseñas, y el mantenimiento automático nunca borra cookies.
- **Caché de apps**: Claude Desktop, Discord, Teams, Slack, VS Code, Cursor, Postman, Notion,
  Spotify y Steam. Solo aparecen las que tienes, y no se limpian mientras la app esté abierta.
- **Programación**: cachés de npm, pnpm, Yarn, pip, uv, NuGet, Cargo, Gradle, Go, y navegadores de
  Playwright y Puppeteer. pnpm y uv se *podan* con su propio comando (solo quitan lo que ningún
  proyecto usa). Vienen desmarcadas: se vuelven a descargar cuando un proyecto las pide.
- **Más programas…**: baja [winapp2.ini](https://github.com/MoscaDotTo/Winapp2) (lista
  comunitaria, CC BY-SA 4.0) y agrega los programas de esa lista que están en tu PC. Solo borra
  archivos (nunca el registro), vienen desmarcados y cada fila dice qué carpetas toca. Nunca toca
  contraseñas, certificados, favoritos ni la papelera aunque la lista lo pida; lo que cierra
  sesiones lleva ⚠ y el mantenimiento automático no lo hace. También puedes escribir tus propios
  limpiadores en `limpiadores.json` (formato en [docs/13](docs/13-winapp2-y-pasada-de-usuario.md)).
- NightkeeperPC recuerda lo que dejas marcado.
- **Mantenimiento automático** (arriba a la derecha): cada día, semana o mes, una tarea de Windows
  limpia sola lo marcado, menos la papelera y las cookies. Corre aunque NightkeeperPC esté cerrado; si
  la PC estaba apagada, al prenderla. Solo empieza cuando la PC lleva **10 minutos sin usarse**
  (espera hasta 8 h, y se detiene si alguien vuelve) y **se pospone** si Windows tiene un reinicio
  pendiente, se está instalando algo o la batería está baja. Queda en el historial como
  «Programada», y cada corrida deja un **informe**: qué limpió, qué se saltó y por qué (un
  programa abierto), qué falló, qué programas actualizó y cómo estaban los discos. El Panel
  muestra el último (en ámbar si hubo problemas); todos están en *Ver historial →
  Mantenimiento automático…*.

- **Restos de Windows**: `Windows.old`, `$WINDOWS.~BT`, `$Windows.~WS`, `$WINDOWS.~Q` y `ESD`, que
  dejan las actualizaciones grandes. Solo aparecen si existen, vienen siempre desmarcados, dicen
  cuántos días te quedan para volver a la versión anterior y nunca se borran solos. Se borran sin
  `takeown` ni `icacls`, para no tocar lo que hay al otro lado de sus enlaces ([docs/18](docs/18-funciones-nuevas.md)).

**Espacio en disco.** ¿Qué te llena el disco? Elige un disco o una carpeta y pulsa *Analizar* (C:
completo con medio millón de archivos tarda unos 15 segundos). Tres vistas: **Carpetas**, un árbol
de la más grande a la más chica con su porcentaje; **Archivos grandes**, los 500 más pesados; y
**Grandes y viejos**, los que llevan meses sin cambios (tú eliges cuántos meses y desde qué tamaño).
Lo que elijas va a la papelera, después de preguntarte. Windows, Archivos de programa, tu carpeta de
usuario completa y archivos como `pagefile.sys` no se pueden quitar desde aquí.
- *Archivo de hibernación* (franja bajo la tarjeta del disco): cuánto ocupa `hiberfil.sys` y botones
  para **reducirlo** (pierdes «Hibernar», conservas el Inicio rápido), **desactivarlo** o volver a
  activarlo. Siempre pregunta antes y dice qué pierdes. Necesita abrir NightkeeperPC como administrador.

**Rendimiento.**
- *Liberar RAM*: vacía la memoria que los programas tienen apartada y no usan, igual que RAMMap
  de Microsoft. También se puede hacer en automático al pasar de cierto porcentaje. Mientras esté
  activo, cerrar la ventana deja NightkeeperPC junto al reloj; para salir del todo, clic derecho en el
  icono → *Salir*.
- *Perfiles Normal / Trabajo / Gamer*: cada perfil cambia el plan de energía, cierra los
  programas que le digas, pausa servicios de fondo (búsqueda, SysMain, telemetría…), silencia
  notificaciones y activa el modo de juego de Windows. *Normal* deshace todo. Cada perfil se
  configura en la misma pantalla. Los perfiles también se cambian desde el icono junto al reloj.
  Además, un perfil puede **apagar WSL** (Docker, Podman y Linux, que se comen mucha RAM) y, al
  volver a *Normal*, **reabre** los programas que cerró. Antivirus, VPN, agentes de TI de la
  empresa, la terminal y WebView2 **nunca se cierran**; en *Nunca cerrar* puedes agregar otros.

**Programas.** Lista los programas y las apps de la Tienda con su tamaño y fecha.
- *Desinstalar* abre el desinstalador oficial y, al terminar, rastrea los restos. Con Ctrl+clic o
  Mayús+clic se eligen **varios programas**: sus desinstaladores se abren uno tras otro y al final
  se ven los restos de todos juntos.
- El rastreo busca: carpetas (Archivos de programa, ProgramData, AppData), accesos directos,
  claves del registro, **servicios de Windows, tareas programadas, programas de inicio, App Paths,
  componentes COM, tipos de archivo («abrir con») y reglas del firewall**. Además de buscar por
  nombre, revisa todo lo que en Windows apunta a un archivo dentro de la carpeta del programa.
- *Desinstalación forzada*: para programas cuyo desinstalador está roto o ya no existe. Cierra el
  programa, y luego detiene y borra sus servicios junto con todo lo demás.
- *Restos de programas ya borrados*: revisa toda la PC buscando lo que dejaron programas que se
  quitaron hace tiempo o mal: entradas de la lista de programas sin programa, registros y reglas
  que apuntan a archivos que ya no existen, y carpetas en Archivos de programa que nadie usa. Lo
  seguro viene marcado; lo dudoso (carpetas con archivos, servicios, tareas) no.
- *Instalar con monitor*: elige el instalador de un programa nuevo. NightkeeperPC toma una foto de la PC
  (archivos, registro, servicios, tareas…), abre el instalador y, al pulsar *Ya terminó la
  instalación*, compara y guarda una **bitácora** con todo lo que se creó. Cuando después
  desinstales ese programa (aparece con ◉ en la lista), se usa la bitácora para borrar
  exactamente lo que dejó.
- En *Más opciones ▾* está *Avisar al instalar un programa nuevo*: NightkeeperPC se queda junto al
  reloj y muestra un aviso cuando aparece un programa instalado nuevo.
- Cada resto dice qué tan seguro es que sea del programa (*Muy alta*, *Alta*, *Media*, *Baja*);
  solo vienen marcados los de *Alta* para arriba.
- *Buscar restos sin desinstalar* (en *Más opciones ▾* o con clic derecho): si el programa sigue
  instalado, nada viene marcado.
- Tú eliges qué borrar. Las carpetas van a la papelera. Las claves y valores del registro y los
  servicios se respaldan antes en un `.reg` (doble clic sobre él para devolverlos) y las tareas
  programadas en un `.xml`. Antes de tocar el registro se crea un punto de restauración.

**Versión nueva.** Una vez al día, al abrirlo, NightkeeperPC pregunta a GitHub si hay versión
nueva (sin mandar nada de tu PC). Si la hay, aparece un botón arriba: baja el instalador y se
actualiza; tu configuración se queda igual.

**Actualizar programas.** Usa winget (el gestor de paquetes de Windows) para ver qué programas
tienen versión nueva y actualizarlos sin asistentes. Los que pueden dar problemas al subir de
versión mayor (Podman, Docker Desktop, Python) vienen desmarcados con un aviso. Con los
desmarcados: *Saltar versión* no la vuelve a proponer hasta que salga otra más nueva y *Nunca
actualizar* los saca de la lista para siempre. En *Excluidos y automático…*:
- programas que nunca se actualizan, con comodines (`Microsoft.*`, `*Podman*`);
- **actualizar solos en el mantenimiento automático**: solo versiones menores (3.1 → 3.2, nunca
  3 → 4), sin aviso y con el programa cerrado; opcionalmente, solo los de una lista;
- no actualizar con conexión medida (datos del celular o plan con límite).

Si abres NightkeeperPC con otra cuenta de administrador, también busca (y actualiza) lo que el
usuario de la sesión instaló solo para él, corriendo winget con su cuenta; esos aparecen como
«(de *usuario*)».

**Drivers.** *Buscar actualizaciones* busca drivers nuevos para tu equipo en una de dos fuentes,
las dos oficiales de Microsoft: **Windows Update** (funciona aunque tengas las actualizaciones en
pausa) o el **Catálogo de Microsoft** por internet, que no usa el servicio de Windows Update: busca
cada dispositivo por su Hardware ID y ofrece lo que tenga fecha más nueva que lo tuyo. La tabla
muestra la versión y fecha que **tienes** junto a la **nueva**. Marca e instala; antes se crea un
punto de restauración, y un paquete del catálogo solo se instala si su `.inf` nombra tu dispositivo.
*Drivers instalados* muestra todos, con los que tienen problemas hasta arriba. *Respaldar drivers*
copia todos a una carpeta y *Más > Restaurar un respaldo* los reinstala (útil después de formatear).
*Versiones viejas* lista las versiones anteriores que Windows guarda cada vez que se actualiza un
driver (las de video pesan cerca de 1 GB cada una) y las quita. Nunca toca la versión más nueva ni
una que esté en uso, y antes copia cada una a `%LOCALAPPDATA%\NightkeeperPC\respaldos\Drivers
quitados` (en tu PC, fuera de OneDrive): si no se pudo copiar, no se quita.

*Drivers de red en USB* (en *Más*): para PCs que se quedan sin red después de formatear (Windows ya trae video,
discos y USB; lo que suele faltar es el Wi-Fi o la Ethernet, y sin red no hay Windows Update).
- *Preparar kit en una USB…* (en una PC con internet) baja del Catálogo de Microsoft Update los
  drivers de red de 63 chips comunes (Intel, Realtek, MediaTek, Qualcomm/Killer, Broadcom y
  adaptadores USB) más los de esa PC, y revisa que cada uno de verdad sea para ese chip.
- En la PC sin red: si la carpeta «Drivers de red» está junto a `Instalar NightkeeperPC.exe`, se
  instala sola al instalar. También con *Instalar kit en esta PC…*. Solo se usan para
  dispositivos **sin driver**: lo que ya funciona no se toca.

**Al iniciar Windows.** Lo que arranca al prender la PC. Desmarca para que no arranque. Usa el
mismo sistema que el Administrador de tareas, así que no se borra nada y se puede revertir.
*Retrasar…* saca un programa del inicio normal y lo abre 30 segundos a 5 minutos después de
entrar, para que Windows responda antes (aparece como «Retrasado»). *Quitar retraso* lo devuelve
como estaba. *Escalonar automáticamente* abre y cierra cada programa para medir cuánto CPU y
disco gasta al arrancar, revisa los núcleos y el tipo de disco de la PC y propone cuánto retrasar
cada uno. En una PC sobrada propone no retrasar nada (solo harías esperar); en una vieja separa los
pesados y deja los ligeros al entrar.
También salen las **tareas programadas** de otros programas que corren al iniciar sesión o al prender
la PC (actualizadores de Chrome, Edge, Brave, launchers…), con la etiqueta «Tarea» y quién las
publica. Se activan o desactivan con la misma casilla; no se borran ni se retrasan.

**Privacidad.** Interruptores para el ID de publicidad, anuncios y sugerencias de Windows,
recomendaciones del menú Inicio, experiencias personalizadas, encuestas, Bing en la búsqueda,
Copilot, Recall, historial de actividad y datos de diagnóstico. Desmarcar uno lo deja como
estaba. Lo que ya controla tu empresa (políticas o Intune) aparece como *Lo controla tu
organización* y no se toca.

**Herramientas.**
- *Puntos de restauración*: la lista de puntos con su fecha, cuánto espacio ocupan y si la
  Protección del sistema está encendida. *Crear uno ahora* (te avisa si Windows no lo creó porque ya
  había uno de hoy), *Abrir Restaurar sistema*, *Encender la protección* si está apagada y *Borrar los
  viejos*, que siempre conserva el más reciente. Aquí ves los puntos que NightkeeperPC crea antes de
  tocar el registro o los drivers.
- *Reparaciones rápidas*: **Sin sonido** reinicia los servicios de audio. **Sin internet** limpia la
  caché DNS y restablece Winsock y TCP/IP (no borra redes Wi-Fi; hay que reiniciar). **DLL de
  juegos** revisa Visual C++ 2005–2022 (32 y 64 bits) y DirectX 9 e instala con winget los que
  falten.
- *Salud de los discos*: estado, temperatura, desgaste de los SSD, horas encendido y errores de
  cada disco, más los datos SMART de los discos SATA (sectores reasignados, pendientes,
  irrecuperables, errores de cable). Guarda una revisión por día (también el mantenimiento automático)
  y **avisa cuando algo empeora**, aunque Windows siga diciendo «Sano»; el Panel muestra el aviso.
  *Buscar errores* revisa el sistema de archivos sin
  reiniciar (chkdsk en línea).
- *Extensiones de navegadores*: lista las de Chrome, Edge, Brave, Vivaldi y Firefox y avisa cuáles
  no vienen de la tienda oficial. Las marcadas se abren en el navegador, justo en la extensión,
  para quitarlas ahí (quitarlas por fuera hace que el navegador las marque como dañadas).
- Lo que es difícil de deshacer o es para programadores va en el grupo **Avanzado**, al final y
  cerrado (se abre con *Mostrar ▾* y recuerda cómo lo dejaste): *Reparar Windows*, *Limpieza
  profunda*, *Comprimir Windows*, *Firmas*, *Proyectos y modelos* y *Discos virtuales*.
- *Firmas de lo que corre solo*: revisa la firma digital de cada servicio, driver y tarea
  programada (también las de Windows) y muestra arriba lo que no tiene firma, la tiene rota,
  apunta a un archivo que ya no existe o usa PowerShell/cmd para correr algo desde AppData o
  Temp, como hace el malware. Lo de Microsoft no se muestra. Solo revisa: no cambia nada.
- *Archivos duplicados*: busca archivos de 1 MB o más con el mismo contenido en tus carpetas
  personales (o en *Otra carpeta…*). En cada grupo propone conservar el más viejo y nunca el de
  Descargas; el resto va a la papelera, y nunca todas las copias. No abre los archivos que están
  solo en OneDrive (se descargarían) ni entra en carpetas de programas o juegos.
- *Proyectos y modelos de programación*: busca en tu perfil, Escritorio y Documentos (o en *Otra
  carpeta…*) `node_modules`, entornos `.venv`, compilados de Rust/.NET/Next.js, worktrees de git y
  modelos de Hugging Face. Solo viene marcado lo que se regenera y es de proyectos sin tocar en
  30 días. Los worktrees con cambios sin guardar o sin subir nunca se borran; los demás se
  quitan con `git worktree remove`.
- *Discos virtuales*: compacta los discos de WSL, Docker y Podman (crecen y nunca se encogen solos).
  Apaga WSL mientras tanto: respalda tus bases de datos de contenedores antes.
- *Limpieza profunda de Windows*: quita componentes viejos que dejan las actualizaciones (DISM).
- *OneDrive: liberar espacio*: deja una carpeta solo en la nube, sin borrarla.
- *Reparar Windows* (DISM + SFC), *Optimizar discos* y *Accesos directos rotos*.
- *Comprimir Windows (CompactOS)*: libera de 2 a 4 GB comprimiendo los archivos de Windows; lo
  recomienda en discos de 64 GB o menos. Se deshace con el mismo botón.
- *Copiar la configuración a otras PCs*: *Exportar…* guarda en `nightkeeper.json` qué limpiar,
  perfiles, privacidad, reglas para actualizar y la frecuencia del mantenimiento, y si quieres la
  **lista de programas** (eliges cuáles; las dependencias vienen desmarcadas). *Importar…* la
  aplica en otra PC y ofrece instalar con winget los programas que falten.
- *Lo que decidí conservar*: lo que marcaste para que no se vuelva a proponer (restos, proyectos,
  actualizaciones). Desde ahí se devuelve a la lista.

**Mi equipo.** La ficha de tu PC: Windows (edición, versión y compilación), procesador, RAM
(tipo, velocidad y ranuras libres), gráfica con su driver, placa, BIOS y discos (SSD o disco duro).
*Copiar ficha* la pasa al portapapeles, útil para pedir ayuda o vender la PC. En portátiles muestra
la **salud de la batería** (cuánto le queda comparada con la de fábrica, y ciclos). En **Windows
Update** dice si hay un reinicio pendiente, si las actualizaciones están en pausa (y hasta cuándo),
cuándo se instaló algo por última vez y qué falta por instalar; *Buscar ahora* pregunta otra vez.
Solo lee: no pausa, no reanuda y no instala nada.

## Instalar en otras computadoras

`Instalar NightkeeperPC 2.0.0.exe` es el instalador para cualquier PC con **Windows 10 (1809 o más
nuevo) u 11 de 64 bits**; no necesita Python. Instala en Archivos de programa, crea los accesos
del menú Inicio (y del escritorio, si se elige) y aparece en *Configuración → Aplicaciones* para
desinstalarlo.

- **Mantenimiento automático**: viene marcado *cada semana*. La PC se limpia sola aunque nadie
  abra NightkeeperPC (si estaba apagada, al prenderla). Se puede cambiar a diario o mensual, o apagar.
- Instalación sin preguntas (para varias PCs):
  `"Instalar NightkeeperPC 2.0.0.exe" /VERYSILENT /TASKS="automatica\semanal,escritorio"`
- **Misma configuración en varias PCs**: exporta `nightkeeper.json` en una PC ya configurada y
  ponlo junto al instalador (por ejemplo en una USB): al instalar se aplica solo.
- **USB de mantenimiento completa**: `Instalar NightkeeperPC.exe` + `nightkeeper.json` + la
  carpeta `Drivers de red` (Drivers → Más → Drivers de red en USB). Al instalar, primero se instala la red,
  después la configuración y, al final, si dejas marcada la casilla, se abre NightkeeperPC para
  reinstalar los programas de la lista.
- Al desinstalarlo quita el mantenimiento automático y devuelve al inicio normal los programas que
  estaban retrasados. Los datos en `Documentos\NightkeeperPC` se quedan.
- Para generar un instalador nuevo: sube `__version__` en `nightkeeper\__init__.py` y ejecuta
  `construir_instalador.bat` (necesita Inno Setup 6: `winget install JRSoftware.InnoSetup`).

`NightkeeperPC.exe` (un solo archivo, `construir_exe.bat`) sigue sirviendo como versión portátil, por
ejemplo en una USB.

## Aspecto

Modo claro u oscuro (o el de Windows), con el botón de la barra de título; ya no está en
Herramientas. Barra de título propia y botones con brillo. Se mueve arrastrando la parte de arriba, se
maximiza con doble clic ahí y se cambia de tamaño desde los bordes.

## Lo que no incluye a propósito

- *Limpiador de registro*: borrar claves «huérfanas» no acelera Windows y a veces rompe programas.
  Solo se borran claves de programas que desinstalas, con respaldo.
- *Optimizador de internet* o *acelerador de juegos* milagrosos: lo que sí sirve (plan de energía,
  cerrar cosas en segundo plano, pausar servicios, modo de juego) está en el perfil Gamer.
- Drivers de bases de datos de terceros (como la de IObit en Driver Booster): solo Windows Update y el
  Catálogo de Microsoft Update.

## Dónde guarda cosas

En `Documentos\NightkeeperPC` (tu carpeta Documentos real, aunque esté en otra unidad u OneDrive):
`perfiles.json` (tu configuración y lo que hay que deshacer al volver a Normal), `historial.jsonl`
(limpiezas), `corridas_programadas.jsonl` (informes del mantenimiento automático), `conservar.json` (lo que decidiste conservar), `limpieza.json` (lo que dejas
marcado), `Winapp2.ini` y `limpiadores.json` (si los usas), `privacidad.json` (cómo estaba cada ajuste antes de cambiarlo), `Respaldos del
registro`, `Bitacoras de instalacion`, `registro.log` (errores con su detalle, para reportarlos) y,
si eliges esa carpeta, los respaldos de drivers. Las versiones viejas de drivers que se quitan se
respaldan en `%LOCALAPPDATA%\NightkeeperPC\respaldos` (pesan mucho: así no se suben a OneDrive).

## Pruebas

`python -m pytest tests` revisa la lógica sin borrar nada fuera de carpetas temporales.

## Documentación técnica e investigación

[`docs/`](docs/README.md) tiene la documentación técnica con formato de artículo (resumen, método,
resultados, amenazas a la validez): arquitectura, limpieza, desinstalación, elevación, los
experimentos, ingeniería inversa, lecciones (fallos, red/green flags, caminos descartados) y
trabajo relacionado.

[`investigacion/`](investigacion/) tiene el código y los datos de los experimentos con Gurobi:

| | Pregunta | Resultado | Lo que cambió en la app |
|---|---|---|---|
| [E1](docs/05-inicio-escalonado.md) | ¿Cuánto retrasar cada programa de inicio? | voraz a < 1 % del MILP; en PC moderna, no retrasar | *Escalonar automáticamente* |
| [E2](docs/06-ventana-mantenimiento.md) | ¿A qué hora conviene el mantenimiento? | la «hora óptima» del historial generaliza peor que una fija | mantenimiento al estar inactiva + comprobación previa |

Para reproducirlos: `pip install gurobipy psutil` (la licencia restringida de PyPI alcanza para
estos modelos; para modelos más grandes activa tu licencia con `grbgetkey`).
