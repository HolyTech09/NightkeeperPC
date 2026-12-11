# 11. Actualizar solo, restos seguros, comprimir Windows y pasar la configuración a otra PC

**En pocas palabras.** Cuatro ideas tomadas de proyectos libres (§9) y adaptadas a la regla de la
casa: lo que corre sin nadie enfrente solo hace lo que es seguro sin que nadie mire. De cada una
contamos la regla que nunca se rompe, cómo la comprobamos en la PC de desarrollo y qué queda
fuera.

## 11.1 Qué actualiza solo y qué no (idea de Winget-AutoUpdate y UniGetUI)

`actualizador.json`:

| Campo | Efecto |
|---|---|
| `bloquear` | comodines (`Microsoft.*`, `*Podman*`) contra id o nombre: nunca se proponen |
| `saltar` | `{id: versión}`: esa versión no se propone; vuelve a salir cuando hay otra más nueva |
| `automatico` | el mantenimiento automático también actualiza |
| `solo` | si no está vacía, en automático solo estos |
| `medida` | no actualizar en automático con conexión medida |

**Lo que el modo automático nunca toca**: además de lo que deja fuera `solo`, se excluye todo lo
que tiene aviso (versiones mayores de Podman, Docker, Python), **cualquier cambio de versión
mayor** (2.x → 3.x suele cambiar la interfaz o la configuración) y los programas abiertos (proceso
con el último segmento del id o la primera palabra del nombre). La conexión medida se lee de WinRT
(`NetworkInformation.GetInternetConnectionProfile().GetConnectionCost()`): cuenta como medida si el
costo no es *Unrestricted*, si hay *roaming* o si se pasó del límite.

**En la PC de desarrollo**: 27 actualizaciones; el automático habría tomado 23 (se excluyeron
Bitwarden, FxSound y Python por estar abiertos) y, con la regla de versión mayor, también
Logitech Options+ 2.9 → 3.0. Conexión: no medida. Cada corrida automática queda en
`actualizaciones.jsonl`.

Después se agregó la segunda pasada de WAU en la cuenta del usuario (para programas instalados
solo para ese usuario cuando la app corre con otra cuenta de administrador): §13.2.

## 11.2 Qué tan seguro es borrar cada resto (idea de Bulk Crap Uninstaller)

`Resto.confianza` es una función pura (solo depende de su entrada) del motivo por el que se
encontró el resto:

| Nivel | Cuándo |
|---|---|
| Muy alta | lo grabó la bitácora del instalador, entrada de la lista de programas, apunta a la carpeta del programa, carpeta de instalación, datos de app de la Tienda, carpeta vacía |
| Alta | el nombre coincide (carpeta, clave, acceso), está dentro de la carpeta/clave del editor, referencia rota que no es servicio ni tarea |
| Media | servicio o tarea que solo se llama parecido; nombre de menos de 4 letras («Go», «VLC» coinciden por casualidad) |
| Baja | carpeta en Archivos de programa que ningún programa instalado usa |

**La regla**: solo viene marcado lo de *Alta* para arriba (antes venía marcado todo lo del
programa). En la PC de desarrollo, «Restos de programas ya borrados» dio 1 muy alta, 4 altas y 5
bajas; las bajas son carpetas como `Program Files (x86)\IObit` (DLLs en espera de borrarse al
reiniciar) que el usuario debe revisar.

## 11.3 Comprimir Windows (CompactOS)

`compact /compactos:always` comprime los binarios de Windows con WOF/XPRESS4K (2–4 GB). Para saber
si ya está activo no usamos la salida de `compact` (cambia con el idioma), sino
`GetCompressedFileSizeW` sobre 4 binarios grandes del sistema: están comprimidos si ocupan < 80 % de
su tamaño (en la PC de desarrollo: 0.53–0.63, ya estaba comprimido). La app lo recomienda con disco
del sistema ≤ 70 GB o < 10 GB libres. No se hace en automático: tarda 10–30 min y en CPUs muy
lentas cuesta algo de rendimiento.

## 11.4 Exportar/importar configuración (idea de winutil y UniGetUI)

`nightkeeper.json` lleva qué limpiar (lo que se ve marcado, guardado o de fábrica), perfiles de
rendimiento, reglas del actualizador, programas que no se actualizan, ajustes de privacidad
activos (sin los que pone la empresa) y la frecuencia del mantenimiento. **No viaja** lo que es de
la máquina: programas retrasados, historial, respaldos, restos conservados por ruta.

**Configurar varias PCs igual**: el instalador ejecuta `--importar "{src}\nightkeeper.json"` si el
archivo está junto a él. Decidimos que un mantenimiento *apagado* en la PC de origen no apaga el
de la PC destino (el instalador lo acaba de prender); todo lo demás se aplica tal cual. Lo
comprobamos exportando e importando en la misma PC (8 de 20 categorías, 2 ajustes de privacidad).
