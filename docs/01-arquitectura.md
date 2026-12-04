# 1. Arquitectura de un sistema de mantenimiento preventivo de Windows sin agentes residentes

**Resumen.** Describimos la arquitectura de NightkeeperPC, una aplicación de escritorio para Windows 10/11
que reemplaza a tres productos comerciales (un optimizador, un desinstalador y un actualizador de
drivers) con ~7 900 líneas de Python. La tesis de diseño es que **casi toda la funcionalidad de
estos productos ya existe en Windows** (Task Scheduler, `StartupApproved`, DISM, SFC, winget,
Windows Update Agent, `Get-StorageReliabilityCounter`, `Optimize-Volume`) y que el valor real está
en (a) orquestarla con decisiones seguras por defecto, (b) **revertir** todo lo que se cambia y
(c) no dejar procesos residentes. Contrastamos con los productos reemplazados, que instalan
7 controladores de kernel, 2 servicios y 7 tareas programadas (sección 7).

## 1.1 Requisitos

| Id | Requisito | Origen |
|----|-----------|--------|
| R1 | Correr desatendido en PCs de terceros (mantenimiento «sin estar pegado») | usuario |
| R2 | Todo cambio es reversible o va a la papelera / a un `.reg` de respaldo | lección de §8 |
| R3 | Ningún proceso residente, servicio ni driver propio | contraste con §7 |
| R4 | Correcto cuando el administrador es otra cuenta (PCs corporativas) | caso real |
| R5 | Windows 10 1809+ y 11, x64 | límite de Python 3.14 / Qt 6 |
| R6 | Sin dependencias de pago; todo lo de red viene de Microsoft (winget, WU) | seguridad |

## 1.2 Capas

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

La regla de dependencia es estricta: `core` nunca importa `gui`. Eso permite tres modos de
ejecución con el mismo código: ventana, `--limpieza-programada` (tarea de Windows, sin Qt) y los
ganchos del instalador (`--programar`, `--al-desinstalar`).

## 1.3 Decisiones y alternativas descartadas

| Decisión | Alternativas | Por qué |
|---|---|---|
| Python + PySide6, empaquetado PyInstaller | C#/.NET, Electron | iteración rápida; Qt da vidrio/DWM; costo: 36–50 MB y R5 |
| `onedir` dentro del instalador; `onefile` solo portátil | solo `onefile` | `onefile` se descomprime en cada arranque: 2.3 s vs 1.6 s medidos en NVMe; peor en disco duro |
| PowerShell como «syscall» de alto nivel | WMI/COM directo con `pywin32` | menos dependencias; costo: ~300 ms por llamada, se agrupan |
| Tareas programadas para todo lo diferido | servicio propio | R3; el Programador de tareas ya sabe de inactividad, batería y arranques perdidos |
| `StartupApproved` para desactivar inicio | borrar la entrada `Run` | es lo que hace el Administrador de tareas: reversible y visible para el usuario |
| Papelera para archivos; `.reg` para registro | borrar directo | R2; el usuario puede deshacer sin NightkeeperPC |
| Manifiesto `requireAdministrator` | `asInvoker` + autoelevación | se probaron ambos (§8): en PC personal, siempre admin es más simple. La tarea del mantenimiento automático corre con la cuenta de la sesión: si esa cuenta es administradora, con `/RL HIGHEST`; si no (o si el administrador es otra cuenta), la tarea abre el `.exe` con `conhost --headless` + PowerShell y `__COMPAT_LAYER=RunAsInvoker`, para que arranque con permisos normales (sin eso daría el error 740, porque nadie ve el aviso de UAC) y lo que necesita administrador queda en «saltadas» del informe |

## 1.4 Modelo de amenazas (resumido)

- **El programa mismo como riesgo.** Un limpiador borra cosas: cada categoría declara *qué*
  (glob), *cómo* (vaciar carpeta vs. archivos), *edad mínima* y *procesos que deben estar
  cerrados*. Nada se borra si el proceso dueño está abierto (evita bases SQLite corruptas en
  navegadores).
- **Escalada por tareas.** Las tareas propias viven en `\NightkeeperPC\`, apuntan a la ruta instalada
  (en `Archivos de programa`, solo escribible por administradores) y nunca a `%TEMP%`. Con una
  cuenta estándar, la tarea corre sin elevar (`RunAsInvoker`): no le da a esa cuenta más permisos
  de los que ya tiene.
- **Instrucciones externas.** No se descarga nada que no venga de winget (fuente Microsoft) o de
  Windows Update.

## 1.5 Métricas del código

7 868 líneas (core ≈ 4 500, GUI ≈ 3 200), 16 pruebas unitarias sin efectos fuera de carpetas
temporales, 2 experimentos reproducibles (`investigacion/`).
