# 11. Actualizar sin supervisión, confianza de los restos, CompactOS y clonar la configuración

**Resumen.** Cuatro mecanismos tomados de proyectos libres (§9) y adaptados a la regla de la
casa: lo desatendido solo hace lo que es seguro sin que nadie mire. Cada uno se describe con su
invariante, cómo se verificó en la PC de desarrollo y qué queda fuera.

## 11.1 Políticas del actualizador (de Winget-AutoUpdate y UniGetUI)

`actualizador.json`:

| Campo | Efecto |
|---|---|
| `bloquear` | comodines (`Microsoft.*`, `*Podman*`) contra id o nombre: nunca se proponen |
| `saltar` | `{id: versión}`: esa versión no se propone; vuelve a salir cuando hay otra más nueva |
| `automatico` | el mantenimiento automático también actualiza |
| `solo` | si no está vacía, en automático solo estos |
| `medida` | no actualizar en automático con conexión medida |

**Invariante del modo automático**: además de `solo`, se excluye todo lo que tiene aviso
(versiones mayores de Podman, Docker, Python), **cualquier cambio de versión mayor** (2.x → 3.x
suele cambiar la interfaz o la configuración) y los programas abiertos (proceso con el último
segmento del id o la primera palabra del nombre). La conexión medida se lee de WinRT
(`NetworkInformation.GetInternetConnectionProfile().GetConnectionCost()`): medida si el costo no es
*Unrestricted*, o hay *roaming*, o se pasó del límite.

**En la PC de desarrollo**: 27 actualizaciones; el automático habría tomado 23 (se excluyeron
Bitwarden, FxSound y Python por estar abiertos) y, con la regla de versión mayor, también
Logitech Options+ 2.9 → 3.0. Conexión: no medida. Cada corrida automática queda en
`actualizaciones.jsonl`.

La segunda pasada en contexto de usuario de WAU (programas instalados solo para el usuario cuando
la app corre con otra cuenta de administrador) se agregó después: §13.2.

## 11.2 Confianza por resto (de Bulk Crap Uninstaller)

`Resto.confianza` es una función pura del motivo por el que se encontró:

| Nivel | Cuándo |
|---|---|
| Muy alta | lo grabó la bitácora del instalador, entrada de la lista de programas, apunta a la carpeta del programa, carpeta de instalación, datos de app de la Tienda, carpeta vacía |
| Alta | el nombre coincide (carpeta, clave, acceso), está dentro de la carpeta/clave del editor, referencia rota que no es servicio ni tarea |
| Media | servicio o tarea que solo se llama parecido; nombre de menos de 4 letras («Go», «VLC» coinciden por casualidad) |
| Baja | carpeta en Archivos de programa que ningún programa instalado usa |

**Invariante**: solo viene marcado de *Alta* para arriba (antes todo lo del programa venía
marcado). En la PC de desarrollo, «Restos de programas ya borrados» dio 1 muy alta, 4 altas y 5
bajas; las bajas son carpetas como `Program Files (x86)\IObit` (DLLs en espera de borrarse al
reiniciar) que el usuario debe revisar.

## 11.3 CompactOS

`compact /compactos:always` comprime los binarios de Windows con WOF/XPRESS4K (2–4 GB). Para saber
si está activo no se usa la salida de `compact` (cambia con el idioma) sino
`GetCompressedFileSizeW` sobre 4 binarios grandes del sistema: comprimido si ocupan < 80 % de su
tamaño (en la PC de desarrollo: 0.53–0.63, ya estaba comprimido). Se recomienda con disco del
sistema ≤ 70 GB o < 10 GB libres. No se automatiza: tarda 10–30 min y en CPUs muy lentas cuesta
algo de rendimiento.

## 11.4 Exportar/importar configuración (de winutil y UniGetUI)

`nightkeeper.json` lleva qué limpiar (lo que se ve marcado, guardado o de fábrica), perfiles de
rendimiento, reglas del actualizador, programas que no se actualizan, ajustes de privacidad
activos (sin los que pone la empresa) y la frecuencia del mantenimiento. **No viaja** lo que es de
la máquina: programas retrasados, historial, respaldos, restos conservados por ruta.

**Clonar varias PCs**: el instalador ejecuta `--importar "{src}\nightkeeper.json"` si el archivo
está junto a él. Decisión: un mantenimiento *apagado* en el origen no apaga el destino (el
instalador lo acaba de prender); el resto se aplica tal cual. Verificado con ida y vuelta en la
misma PC (8 de 20 categorías, 2 ajustes de privacidad).
