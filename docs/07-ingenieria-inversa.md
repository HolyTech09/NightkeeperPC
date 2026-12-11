# 7. Qué instala un «optimizador» comercial y cómo quitarlo todo

Antes de desinstalar los tres productos que NightkeeperPC reemplaza, hicimos una lista de todo lo
que habían instalado y cambiado. No desensamblamos código: miramos los ejecutables y sus
descripciones de versión, los servicios, los controladores, las tareas programadas, las extensiones
del Explorador y los archivos de configuración del usuario. Queríamos dos cosas: (1) no perder
configuración del usuario que dependiera de esos productos y (2) decidir qué funciones valía la pena
copiar. Lo más importante que encontramos fue una **dependencia escondida**: el optimizador había
sacado 8 programas del inicio de Windows para lanzarlos él mismo con retraso. Si lo desinstalábamos
sin más, esos programas dejaban de arrancar y nadie avisaba.

## 7.1 Dónde buscamos

1. Claves `Uninstall` (versión, desinstalador, `QuietUninstallString`).
2. `VersionInfo.FileDescription` de cada `.exe` bajo la carpeta del editor (172 ejecutables).
3. Servicios (`Win32_Service`), controladores (`Win32_SystemDriver`), tareas (`Get-ScheduledTask`),
   módulos cargados en `explorer.exe`.
4. Datos en `%ProgramData%\<editor>` y `%APPDATA%\<editor>` con tamaños.
5. Lectura de archivos `.ini` de configuración del usuario (UTF-16 LE con BOM).

## 7.2 Lo que encontramos instalado

| Categoría | Encontrado | Comentario |
|---|---|---|
| Controladores de kernel | 7 minifiltros (archivos, registro, procesos, red) | 3 en ejecución; 4 de un producto ya desinstalado seguían registrados |
| Tareas «SkipUAC» | 3 (`…SkipUac_Administrator`) | ejecutan el producto con privilegios máximos sin el diálogo de UAC |
| Tareas promocionales | `… BF2026Sale (One-time)` | publicidad programada |
| Ejecutables de «tips»/promoción | ≥ 12 (`*Tips.exe`, `TrialPromote.exe`, `UninstallPromote.exe`) | |
| Componentes de estadística | `ProductStat3.exe`, `DSPut.exe` | telemetría |
| Extensiones de shell | 3 DLL en `explorer.exe` | impiden borrar la carpeta sin reiniciar |
| Inicio retrasado | 8 entradas `ItemDelayState:1` en `OptimizeRecord.ini` | **dependencia escondida** (7.3) |
| Servicios cambiados a Manual | p. ej. el de dispositivos móviles de Apple | el desinstalador no los revierte |
| Respaldos de drivers | 3.7 GB + 1.5 GB de descargas | no se borran al desinstalar |
| Driver quitado por «incompatible con integridad de memoria» | 1 (filtro de un ratón) | respaldo en JSON con hash |

## 7.3 Los 8 programas que dejarían de arrancar

Así se ve el archivo (una línea por programa, campos `clave:valor` separados por `|`):

```
<timestamp OLE>=ItemHash:07C5486C|ItemType:1|RegPathType:1|RegFullPath:HKEY_CURRENT_USER\…\Run|
                RegKeyName:Steam|RegCmdLine:"…\steam.exe" -silent|…|ItemDelayState:1|…
```

`ItemType` 1 = valor `Run`, 2 = servicio, 3 = tarea, 5 = tarea de inicio de app de la Tienda. Con
`ItemDelayState:1` el producto **borra** la entrada original de `Run` y lanza el programa él mismo
después del inicio. Si quitas el producto, esos programas ya no arrancan. NightkeeperPC hace el
inicio retrasado con sus propias tareas programadas (`AtLogOn` + `Delay`), importó los 5 programas
que seguían instalados y guarda el valor original para poder devolverlo (`inicio_retrasado.json`).
Su desinstalador también los devuelve.

## 7.4 Qué copiamos y qué evitamos

- **Señal de alarma**: una herramienta de mantenimiento que, al quitarla, rompe el sistema.
  NightkeeperPC deja todo como estaba al desinstalarse (gancho `--al-desinstalar`).
- **Señal de alarma**: controladores de kernel para cosas que se resuelven sin ellos, desde un
  programa normal (para vigilar una instalación bastan fotos del sistema antes y después; §3.4).
- **Señal de alarma**: tareas que se saltan la UAC. NightkeeperPC pide permisos con la UAC normal;
  solo su tarea de mantenimiento corre elevada, apuntando a `Archivos de programa`.
- **Señal buena, para copiar**: el inicio retrasado (en §5 está el experimento que lo ajusta), el
  respaldo de drivers, las reparaciones de un clic y la salud de discos.

## 7.5 Qué no hicimos

No desensamblamos ni copiamos código, recursos ni marcas. Solo leímos metadatos públicos de los
archivos y la configuración del propio usuario en su propio equipo, para poder pasarla a NightkeeperPC.
