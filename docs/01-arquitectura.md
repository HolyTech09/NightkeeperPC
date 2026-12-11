# 1. Cómo está armada la app (sin nada corriendo de fondo)

**En pocas palabras.** NightkeeperPC es una app de escritorio para Windows 10/11 que reemplaza a
tres productos comerciales (un optimizador, un desinstalador y un actualizador de drivers) con
~7 900 líneas de Python. La idea de fondo: **casi todo lo que hacen esos productos ya viene en
Windows** (Task Scheduler, `StartupApproved`, DISM, SFC, winget, Windows Update Agent,
`Get-StorageReliabilityCounter`, `Optimize-Volume`). Lo que aporta la app es (a) usar esas
herramientas con opciones seguras de entrada, (b) poder **revertir** todo lo que cambia y (c) no
dejar procesos corriendo de fondo. Los productos que reemplaza, en cambio, instalan 7 controladores
de kernel, 2 servicios y 7 tareas programadas (sección 7).

## 1.1 Lo que pedimos de la app

| Id | Qué tiene que cumplir | De dónde sale |
|----|-----------|--------|
| R1 | Correr sola en PCs de otras personas (mantenimiento «sin estar pegado») | usuario |
| R2 | Todo cambio se puede deshacer o va a la papelera / a un `.reg` de respaldo | lección de §8 |
| R3 | Ningún proceso de fondo, servicio ni driver propio | contraste con §7 |
| R4 | Funcionar bien cuando el administrador es otra cuenta (PCs de empresa) | caso real |
| R5 | Windows 10 1809+ y 11, x64 | límite de Python 3.14 / Qt 6 |
| R6 | Nada de pago; todo lo que baja de internet viene de Microsoft (winget, WU) | seguridad |

## 1.2 Qué hace cada parte del código

```
app.py                      punto de entrada: elevación, perfil real, modos sin ventana
 ├─ nightkeeper/core/           lógica pura, sin Qt (probada con pytest)
 │   sistema      PowerShell/procesos sin consola, papelera (SHFileOperation), carpeta de datos
 │   autoregistro registro.log en la carpeta de datos: errores con traceback (1 MB, 2 copias)
 │   perfil       detección del usuario real y reasignación HKCU→HKU\SID (§4)
 │   limpieza     categorías declarativas (patrón glob + modo) con edad mínima y procesos
 │   historial    bitácora de limpiezas (JSONL), lista «conservar», marcas del usuario
 │   desinstalador / rastreo / monitor   desinstalación, índice de referencias, foto-diferencia (§3)
 │   inicio       StartupApproved + inicio retrasado por tareas (§5) + tareas de otros programas
 │                al iniciar sesión o al arrancar (Enable/Disable-ScheduledTask, reversible; §18)
 │   programada   mantenimiento desatendido por Task Scheduler (§6)
 │   actualizador winget;  drivers  WUA COM;  privacidad  DWORDs con respaldo
 │   arreglos     reparaciones, salud de discos, extensiones;  discos  VHDX/DISM/OneDrive
 │   espacio      analizador de espacio: árbol de carpetas, archivos grandes, grandes y viejos
 │                (solo lee; lo que se quita va a la papelera; §18)
 │   equipo       ficha del PC, salud de la batería y estado de Windows Update (solo lee; §18)
 │   restauracion puntos de restauración: Get-ComputerRestorePoint + Win32_ShadowCopy/ShadowStorage
 │                (WMI, no vssadmin, que depende del idioma); protección vía SPP\Clients (§18)
 │   rendimiento  RAM, perfiles y archivo de hibernación (powercfg /hibernate, /type; §18)
 └─ nightkeeper/gui/            PySide6; una página por módulo; trabajo pesado en hilos (en_fondo)
```

Hay una regla que no se rompe: `core` nunca importa `gui`. Gracias a eso el mismo código corre de
tres formas: con ventana, con `--limpieza-programada` (tarea de Windows, sin Qt) y desde los
ganchos del instalador (`--programar`, `--al-desinstalar`).

## 1.3 Qué elegimos y qué descartamos

| Decisión | Lo que descartamos | Por qué |
|---|---|---|
| Python + PySide6, empaquetado PyInstaller | C#/.NET, Electron | se avanza rápido; Qt da vidrio/DWM; lo que cuesta: 36–50 MB y R5 |
| `onedir` dentro del instalador; `onefile` solo portátil | solo `onefile` | `onefile` se descomprime en cada arranque: 2.3 s vs 1.6 s medidos en NVMe; peor en disco duro |
| PowerShell como «syscall» de alto nivel | WMI/COM directo con `pywin32` | menos dependencias; lo que cuesta: ~300 ms por llamada, así que se agrupan |
| Tareas programadas para todo lo que se hace después | servicio propio | R3; el Programador de tareas ya sabe de inactividad, batería y arranques perdidos |
| `StartupApproved` para desactivar inicio | borrar la entrada `Run` | es lo que hace el Administrador de tareas: se puede deshacer y el usuario lo ve |
| Papelera para archivos; `.reg` para registro | borrar directo | R2; el usuario puede deshacer sin NightkeeperPC |
| Manifiesto `requireAdministrator` | `asInvoker` + autoelevación | probamos las dos (§8): en PC personal, siempre admin es más simple. La tarea del mantenimiento automático corre con la cuenta de la sesión: si esa cuenta es administradora, con `/RL HIGHEST`; si no (o si el administrador es otra cuenta), la tarea abre el `.exe` con `conhost --headless` + PowerShell y `__COMPAT_LAYER=RunAsInvoker`, para que arranque con permisos normales (sin eso daría el error 740, porque nadie ve el aviso de UAC) y lo que necesita administrador queda en «saltadas» del informe |

## 1.4 Qué puede salir mal y cómo se evita

- **Que la propia app borre de más.** Un limpiador borra cosas, así que cada categoría dice *qué*
  borra (glob), *cómo* (vaciar carpeta o borrar archivos), *qué tan viejo* tiene que ser y *qué
  programas deben estar cerrados*. Si el programa dueño está abierto no se borra nada (así no se
  corrompen las bases SQLite de los navegadores).
- **Que alguien use las tareas para ganar permisos.** Las tareas de la app viven en
  `\NightkeeperPC\`, apuntan a la ruta instalada (en `Archivos de programa`, donde solo escriben los
  administradores) y nunca a `%TEMP%`. Con una cuenta estándar, la tarea corre sin elevar
  (`RunAsInvoker`): no le da a esa cuenta más permisos de los que ya tiene.
- **Que se baje algo de donde no debe.** No se descarga nada que no venga de winget (fuente
  Microsoft) o de Windows Update.

## 1.5 Tamaño del código y pruebas

7 868 líneas (core ≈ 4 500, GUI ≈ 3 200), 16 pruebas unitarias que no tocan nada fuera de carpetas
temporales, 2 experimentos que se pueden repetir (`investigacion/`).
