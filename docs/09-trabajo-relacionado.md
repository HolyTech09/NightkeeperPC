# 9. Qué hacen bien otros programas libres parecidos

Revisamos 18 proyectos de código abierto que hacen cosas parecidas (datos de la API de GitHub a
dic-2026) y anotamos funciones concretas que NightkeeperPC no tenía. Las ordenamos según cuánto le
sirven y qué tan seguras son para alguien que no sabe de computadoras, con PCs viejas y con la
limpieza corriendo sola. Algunos detalles salen de la documentación de cada proyecto y hay que
confirmarlos en su código antes de copiarlos.

## 9.1 Los proyectos que revisamos

| Proyecto | ★ | Lenguaje | Licencia | Qué destaca |
|---|---|---|---|---|
| [BleachBit](https://github.com/bleachbit/bleachbit) | 7.7k | Python | GPL-3.0 | limpiadores declarativos (CleanerML) con `warning`; no limpiar si la app corre; importa winapp2.ini |
| [Bulk Crap Uninstaller](https://github.com/BCUninstaller/Bulk-Crap-Uninstaller) | 23k | C# | Apache-2.0 | confianza por resto; huérfanos; desinstalación silenciosa por tipo de instalador |
| [winutil](https://github.com/ChrisTitusTech/winutil) | 67k | PowerShell | MIT | tweaks en JSON con `OriginalValue`/`UndoScript`; presets; export/import |
| [Optimizer](https://github.com/hellzerg/optimizer) | 18k | C# | GPL-3.0 | plantillas JSON para modo silencioso |
| [Win11Debloat](https://github.com/Raphire/Win11Debloat) | 64k | PowerShell | MIT | aplicar al perfil *Default* y a otros usuarios; `.reg` de deshacer |
| [Sophia Script](https://github.com/farag2/Sophia-Script-for-Windows) | 10k | PowerShell | MIT | comprobaciones previas; cada ajuste con `-Enable/-Disable` |
| [privacy.sexy](https://github.com/undergroundwires/privacy.sexy) | 6.2k | TypeScript | AGPL-3.0 | `code` + `revertCode` obligatorios; niveles standard/strict |
| [UniGetUI](https://github.com/Devolutions/UniGetUI) | 27k | C# | MIT | saltar versión; respaldo de la lista de paquetes |
| [Winget-AutoUpdate](https://github.com/Romanitho/Winget-AutoUpdate) | 2k | PowerShell | MIT | listas con comodines; no correr con conexión medida; pasada de usuario |
| [Tron](https://github.com/bmrf/tron) | 6.6k | Batch | MIT | comprobaciones previas (SMART, reinicio pendiente); ejecuciones reanudables; informe |
| [Driver Store Explorer](https://github.com/lostindark/DriverStoreExplorer) | 12k | C# | GPL-2.0 | borrar versiones viejas de drivers no usadas |
| [CrystalDiskInfo](https://github.com/hiyohiyo/CrystalDiskInfo) | 3.5k | C++ | MIT | SMART crudo con umbrales; historial |
| [czkawka](https://github.com/qarmin/czkawka) | 36k | Rust | MIT/GPL | duplicados con prehash + caché |
| [WinDirStat](https://github.com/windirstat/windirstat) | 4.7k | C++ | GPL-3.0 | compresión NTFS / CompactOS |
| [System Informer](https://github.com/winsiderss/systeminformer) | 17k | C | MIT | firma digital de servicios, tareas y drivers |

## 9.2 Lo que ya copiamos

| Idea | Origen | Estado en NightkeeperPC |
|---|---|---|
| Comprobación previa a la ejecución desatendida (reinicio pendiente, instalación en curso, batería) | Tron, Sophia, WAU | **implementada** (`programada.comprobar_antes`): una instalación en curso hace esperar (3 veces, cada 5 min) y la batería baja pospone; un reinicio pendiente ya no pospone todo, solo salta las categorías que lo necesitan (`REQUIEREN_REINICIO`: Windows Update y optimización de distribución) |
| No limpiar una app abierta | BleachBit | ya existía (`Categoria.procesos`) |
| Deshacer garantizado por ajuste | winutil, privacy.sexy | ya existía (privacidad guarda el valor original) |
| Ejecución solo con PC inactiva | (Task Scheduler) | **implementada** a partir de nuestro experimento §6 |
| Quitar versiones viejas del DriverStore | Driver Store Explorer | **implementada** con respaldo obligatorio (§10.1) |
| SMART crudo con historial y alerta por cambio | CrystalDiskInfo | **implementada** (§10.2) |
| Políticas del actualizador (comodines, saltar versión, conexión medida) | Winget-AutoUpdate, UniGetUI | **implementada** (§11.1) |
| Confianza por resto | Bulk Crap Uninstaller | **implementada** (§11.2) |
| CompactOS | WinDirStat | **implementada** (§11.3) |
| Exportar/importar configuración | winutil, UniGetUI | **implementada** (§11.4) |
| Limpiadores declarativos e importación de winapp2.ini | BleachBit | **implementada** con vetos propios (§13.1) |
| Pasada del actualizador con la cuenta del usuario | Winget-AutoUpdate | **implementada** (§13.2) |
| Respaldo de la lista de paquetes para reinstalar | UniGetUI | **implementada** (§14.1) |
| Informe de cada ejecución desatendida | Tron | **implementada** (§15.1), sin correo |
| Firma digital de servicios, drivers y tareas | System Informer, Sigcheck | **implementada** (§15.2), solo lectura |
| Duplicados con prehash | czkawka | **implementada** (§15.3), sin caché |

## 9.3 Lo que falta copiar

Nada de la lista original: winapp2.ini y la pasada de usuario quedaron hechas en el capítulo 13;
el informe de Tron, las firmas de System Informer y los duplicados de czkawka, en el capítulo 15.

## 9.4 Lo que la comunidad reporta que rompe Windows (y NightkeeperPC no hace)

Quitar Defender; desactivar Windows Update o pasar servicios a Manual en masa; quitar Edge/WebView2;
bloquear telemetría por `hosts` (Defender lo detecta como *HostsFileHijack*); desactivar Reserved
Storage antes de una actualización grande; limpiadores de registro; correr con reinicio pendiente;
combinar varios «tweakers».
