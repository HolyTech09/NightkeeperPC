# 15. Informe del mantenimiento, quién firma lo que arranca solo y archivos repetidos

**En corto.** Las tres ideas que quedaban de la revisión de programas parecidos (cap. 9):
un **informe de cada mantenimiento automático** (Tron), la **revisión de firmas digitales** de
servicios, drivers y tareas (System Informer, Sigcheck) y un **buscador de archivos duplicados**
(czkawka). En la PC de desarrollo: 869 servicios, drivers y tareas verificados en 3.8 s
(813 de Microsoft, 4 para revisar); 126 grupos de duplicados (3.4 GB repetidos) en 13 s.

## 15.1 Qué hizo el mantenimiento mientras no estabas

**El problema.** El mantenimiento corre sin nadie mirando. Antes dejaba una línea en el historial
(«Programada», tantos MB) y las condiciones de arranque en `corridas_programadas.jsonl`, pero no
qué se saltó, qué falló ni qué se actualizó.

**Cómo lo hace la app.** `programada.correr()` arma un registro por corrida y lo agrega al mismo
`corridas_programadas.jsonl` (los campos que usaba el experimento del horario, cap. 6, siguen
ahí; las corridas viejas se leen igual, «sin detalle»):

| Campo | Contenido |
|---|---|
| `limpiadas` | `[nombre, bytes]` de lo que liberó algo |
| `saltadas` | `[nombre, motivo]`: «estaba abierto: chrome», «necesita administrador» |
| `fallidas` | `[nombre, error]`: una categoría que falla ya no se pierde en silencio |
| `actualizacion` | lo que devuelve `actualizador.correr_automatico()` (actualizados, fallidos, pospuesta) |
| `discos` | discos con aviso en la revisión SMART de esa corrida |
| `pospuesta` | motivo, si la comprobación previa la detuvo |
| `errores`, `version`, `duracion_s` | lo demás |

El archivo se recorta a las últimas 500 corridas. **Dónde se ve:** el Panel muestra la última
(en ámbar si tuvo problemas) y *Ver historial → Mantenimiento automático…* lista todas con el
informe completo de la elegida.

**Por qué no manda notificaciones.** Tron manda el informe por correo. Aquí no: no hay cuenta de correo
que configurar, y una notificación de Windows a las 3 a. m. no la ve nadie. El aviso aparece
donde el usuario ya mira: al abrir NightkeeperPC.

## 15.2 Quién firma lo que Windows arranca solo

**Qué se revisa.** Todo lo que Windows arranca sin que el usuario lo abra:

- **Servicios y drivers**: `HKLM\SYSTEM\CurrentControlSet\Services` con `Type` de driver (1, 2) o
  de servicio (0x10, 0x20). Para servicios en `svchost` se verifica su `ServiceDll`, no
  `svchost.exe`. Un driver sin `ImagePath` está en `System32\drivers\<nombre>.sys`.
- **Tareas programadas**: los XML de `System32\Tasks`, **incluidas las de `\Microsoft\`**, porque
  es justo donde se esconde el malware. Si la tarea usa PowerShell, cmd, wscript, mshta,
  rundll32 o regsvr32 para correr un archivo fuera de Windows, se verifica **ese archivo**, no el
  intérprete (que siempre está firmado por Microsoft).

**Cómo se verifica.** `WinVerifyTrust` con la firma de adentro del archivo y, si no tiene, con
los **catálogos** de Windows (`CryptCATAdmin…`, SHA-256 y luego SHA-1): así vienen firmados casi
todos los archivos de Windows. Sin consultar revocaciones en internet. El firmante sale del
certificado (`WTHelperGetProvCertFromChain` → `CertGetNameStringW`). 8 hilos en paralelo.

**Qué se marca.**

| Gravedad | Cuándo |
|---|---|
| ⚠ sospechoso | firma rota (archivo modificado después de firmarlo, certificado no confiable, revocado); o un patrón de malware sin firma válida |
| • mirar | sin firma; el archivo ya no existe (resto de algo desinstalado); firma vencida sin sello de tiempo; un patrón de malware aunque esté firmado |
| nada | firmado; o una tarea de Windows que apunta a un archivo que el propio Windows ya quitó |

**Patrones de malware**: una tarea que usa un intérprete con algo de `AppData`, `Temp`,
`Users\Public`, `Downloads` o un ejecutable suelto en `ProgramData`, o con `-EncodedCommand`,
`FromBase64String`, `DownloadString`, `iex(`; un servicio o driver cuyo archivo vive en una
carpeta donde cualquiera escribe.

**Lo que encontró en la PC de desarrollo** (869 elementos, 3.8 s): 813 de Microsoft (no se muestran),
52 de otros fabricantes, y 4 para revisar, todos explicables: `bthmodem.sys` sin firma (Windows
lo confirma: `Get-AuthenticodeSignature` da *NotSigned*), el driver de HWiNFO de una versión ya
desinstalada, el asistente de descargas de Logitech sin firma, y el driver de CPU-Z firmado por
Microsoft (WHCP) pero cargado desde `Windows\Temp` (así lo hace CPU-Z; es el tipo de cosa que hay
que poder ver).

**Solo mira, no toca.** Desde aquí no se desactiva ni se borra nada: *Abrir la ubicación* lleva al
archivo. Sin firma no significa virus (muchos drivers viejos y programas pequeños no la tienen);
la tabla lo dice.

## 15.3 Encontrar archivos repetidos

**Cómo los busca** (igual que czkawka, pero sin caché):

1. Recorrer las carpetas personales (Documentos, Descargas, Escritorio, Imágenes, Música,
   Videos) u *Otra carpeta…*; quedarse con archivos de **1 MB o más**, agrupados por tamaño.
2. Dentro de cada tamaño repetido, quitar los **enlaces duros** (mismo `st_dev`/`st_ino`: es un
   solo archivo, no ocupa doble).
3. Hash BLAKE2b de los primeros y últimos 64 KB; solo los que empatan se leen completos.
4. En cada grupo se propone **conservar** el que no está en Descargas/Escritorio/Temp, luego el
   más viejo (suele ser el original) y luego el de ruta más corta. El resto viene marcado.
5. *Mandar a la papelera*: nunca todas las copias de un grupo (si se marcan todas, se conserva
   la sugerida) y nada que haya cambiado de tamaño o fecha desde la búsqueda.

**Lo que no se toca.**

- Archivos **solo en la nube** (OneDrive: atributos `RECALL_ON_DATA_ACCESS`, `RECALL_ON_OPEN`,
  `OFFLINE`): leerlos para compararlos los descargaría.
- Enlaces simbólicos y uniones, archivos de sistema.
- `node_modules`, `.git`, entornos de Python, cachés, `AppData`, carpetas de Windows y de
  programas.
- **Carpetas de programas y juegos**: las que traen `.dll` o `.sys`. Ver F19.

**Lo que encontró.** Carpetas personales de la PC de desarrollo: 126 grupos, 256 archivos, 3.4 GB
repetidos en 13 s. Los más grandes eran grabaciones de pantalla recuperadas de una USB
(«Recovered_mp4_file(15).mp4» = «Screenrecorder-…mp4») y un video de cámara copiado a un
proyecto de DaVinci.

### Un error que apareció: la carpeta «Música» era el disco entero y aparecieron juegos

La primera corrida tardó 92 s y propuso borrar videos de Halo: en esta PC la carpeta conocida
«Música» apunta a `Z:\`, así que se revisó el disco completo, incluida la carpeta de juegos, y
los juegos traen el mismo video para cada variante de idioma (`fr\story_60.bik` =
`fr_no_esrb\story_60.bik`). Borrar uno rompe el juego. Correcciones: una carpeta personal que es
la raíz de un disco no se usa, y no se entra en carpetas con `.dll`/`.sys` (carpetas de
programas). Con eso: 13 s y ningún archivo de juego.

## 15.4 Lo que no está probado y lo que puede fallar

- Las firmas se verifican sin revocación en línea: un certificado revocado después de la última
  actualización de Windows se ve como válido.
- La regla «carpeta con `.dll` = programa» puede saltarse una carpeta de usuario que tenga una DLL
  suelta (por ejemplo, Descargas con una DLL bajada). Se prefiere no encontrar un duplicado a
  romper un programa.
- No probamos el informe con una corrida programada real en esta sesión (probamos `correr()` con
  categorías simuladas para no limpiar la PC de desarrollo; la escritura es la misma).
