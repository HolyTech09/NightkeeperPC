# 7. Lo que instala un «optimizador» comercial: inventario forense antes de quitarlo

**Resumen.** Antes de desinstalar los tres productos que NightkeeperPC reemplaza, inventariamos lo que
habían instalado y configurado, sin desensamblar código: archivos ejecutables y sus descripciones
de versión, servicios, controladores, tareas, extensiones de shell y archivos de configuración
del usuario. El objetivo era doble: (1) no perder configuración del usuario que dependiera de ellos
y (2) decidir qué funciones valía la pena replicar. El hallazgo principal es una **dependencia
oculta**: el optimizador había sacado 8 programas del inicio de Windows para lanzarlos él mismo con
retraso; desinstalarlo los habría dejado sin arrancar, sin aviso.

## 7.1 Método

1. Claves `Uninstall` (versión, desinstalador, `QuietUninstallString`).
2. `VersionInfo.FileDescription` de cada `.exe` bajo la carpeta del editor (172 ejecutables).
3. Servicios (`Win32_Service`), controladores (`Win32_SystemDriver`), tareas (`Get-ScheduledTask`),
   módulos cargados en `explorer.exe`.
4. Datos en `%ProgramData%\<editor>` y `%APPDATA%\<editor>` con tamaños.
5. Lectura de archivos `.ini` de configuración del usuario (UTF-16 LE con BOM).

## 7.2 Hallazgos

| Categoría | Encontrado | Comentario |
|---|---|---|
| Controladores de kernel | 7 minifiltros (archivos, registro, procesos, red) | 3 en ejecución; 4 de un producto ya desinstalado seguían registrados |
| Tareas «SkipUAC» | 3 (`…SkipUac_Administrator`) | ejecutan el producto con privilegios máximos sin el diálogo de UAC |
| Tareas promocionales | `… BF2026Sale (One-time)` | publicidad programada |
| Ejecutables de «tips»/promoción | ≥ 12 (`*Tips.exe`, `TrialPromote.exe`, `UninstallPromote.exe`) | |
| Componentes de estadística | `ProductStat3.exe`, `DSPut.exe` | telemetría |
| Extensiones de shell | 3 DLL en `explorer.exe` | impiden borrar la carpeta sin reiniciar |
| Inicio retrasado | 8 entradas `ItemDelayState:1` en `OptimizeRecord.ini` | **dependencia oculta** (7.3) |
| Servicios cambiados a Manual | p. ej. el de dispositivos móviles de Apple | el desinstalador no los revierte |
| Respaldos de drivers | 3.7 GB + 1.5 GB de descargas | no se borran al desinstalar |
| Driver quitado por «incompatible con integridad de memoria» | 1 (filtro de un ratón) | respaldo en JSON con hash |

## 7.3 La dependencia oculta del inicio retrasado

Formato observado (una línea por elemento, campos `clave:valor` separados por `|`):

```
<timestamp OLE>=ItemHash:07C5486C|ItemType:1|RegPathType:1|RegFullPath:HKEY_CURRENT_USER\…\Run|
                RegKeyName:Steam|RegCmdLine:"…\steam.exe" -silent|…|ItemDelayState:1|…
```

`ItemType` 1 = valor `Run`, 2 = servicio, 3 = tarea, 5 = tarea de inicio de app de la Tienda. Con
`ItemDelayState:1` la entrada original se **elimina** de `Run` y el producto la lanza tras el inicio.
Al desinstalar el producto, esos programas dejan de arrancar. NightkeeperPC implementó el inicio retrasado
con tareas programadas propias (`AtLogOn` + `Delay`), importó los 5 que seguían instalados y guarda
el valor original para devolverlo (`inicio_retrasado.json`); su desinstalador también los devuelve.

## 7.4 Implicaciones de diseño para NightkeeperPC

- **Red flag**: una herramienta de mantenimiento que, al quitarla, rompe el sistema. NightkeeperPC deja
  todo como estaba al desinstalarse (gancho `--al-desinstalar`).
- **Red flag**: controladores de kernel para tareas que la API de usuario resuelve (monitorear una
  instalación se hace bien con fotos antes/después; §3.4).
- **Red flag**: tareas que saltan la UAC. NightkeeperPC se eleva con la UAC normal; solo su tarea de
  mantenimiento corre elevada, apuntando a `Archivos de programa`.
- **Green flag a copiar**: el inicio retrasado (ver §5 para el experimento que lo optimiza),
  respaldo de drivers, reparaciones de un clic, salud de discos.

## 7.5 Ética y alcance

No se desensambló ni se copió código, recursos ni marcas. Se leyeron metadatos públicos de
archivos y la configuración del propio usuario en su propio equipo, con el fin de migrarla.
