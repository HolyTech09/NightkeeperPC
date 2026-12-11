# 10. Drivers viejos que ocupan espacio y salud de los discos

**En pocas palabras.** Dos tareas de mantenimiento que nadie hace a mano pero que importan en PCs
viejas.
(a) Cada vez que se actualiza un driver, Windows guarda la versión anterior en el *DriverStore*;
las de video pesan de 0.5 a 1.5 GB cada una. Para decidir qué paquetes sobran, los juntamos en
grupos (mismo INF original, proveedor y clase) y seguimos dos reglas que nunca se rompen: nunca se
quita la versión más nueva y nunca una que esté en uso. Agregamos una tercera que Driver Store
Explorer no tiene: **si no hay respaldo, no se borra**.
(b) Para saber si un disco se está muriendo sirve más ver **cuánto cambia** que el valor de hoy:
guardamos una foto diaria de la tabla SMART cruda y avisamos cuando sube un atributo grave. Las dos
cosas se probaron en la PC de desarrollo; la primera encontró un fallo real (pnputil exige que la
carpeta de destino ya exista), y gracias a la tercera regla eso terminó en un «no hizo nada» en
vez de un borrado sin respaldo.

## 10.1 Versiones viejas en el DriverStore

### Por qué crece tanto
`C:\Windows\System32\DriverStore\FileRepository` guarda todos los paquetes de drivers de
terceros (`oemN.inf`) que se han instalado. Windows no borra los anteriores al actualizar porque
sirven para *revertir*. En una PC con varios años de drivers de NVIDIA el almacén crece a 5–15 GB.

### Cómo decide la app qué sobra
1. `Get-WindowsDriver -Online` → paquetes de terceros: nombre publicado (`oem33.inf`), INF
   original (`mtkbtfilter.inf`), proveedor, clase, versión, fecha y carpeta (de la que se mide el
   tamaño). Los paquetes que vienen con Windows no aparecen: nunca se tocan.
2. `Win32_PnPSignedDriver.InfName` → paquetes **en uso** por algún dispositivo.
3. Agrupar por (INF original, proveedor, clase). En cada grupo con más de un paquete, ordenar por
   versión **numérica** (`32.0.15.6094 > 9.18.13.4000`, que como texto saldría al revés) y fecha;
   el primero se queda, y de los demás sobran los que no están en uso.
4. Excluir las clases `Printer`/`PrintQueue`: las colas de impresión usan el driver sin aparecer
   como dispositivo PnP, así que «no está en uso» sería falso.
5. Para quitar: `pnputil /export-driver oemN.inf <respaldo>` y, **solo si el respaldo tiene el
   `.inf`**, `pnputil /delete-driver oemN.inf` sin `/force` (si Windows lo está usando, se niega).
   El respaldo queda en `%LOCALAPPDATA%\NightkeeperPC\respaldos\Drivers quitados\<fecha>`, fuera
   de OneDrive (los de versiones anteriores siguen en `Documentos\NightkeeperPC`); *Restaurar
   respaldo* lo reinstala.

`elegir_viejos` es una función pura (recibe una lista de diccionarios y devuelve otra lista, sin
tocar nada del sistema) y tiene prueba unitaria con los tres casos que importan: versión numérica,
una versión vieja en uso, impresoras.

### Qué pasó en la PC de desarrollo
30 paquetes de terceros, 64 dispositivos con driver, 1 grupo duplicado: el filtro Bluetooth de
Mediatek (`1.927.0.202` de 2022, sin uso, 2.8 MB; se queda `1.1147.0.618` de 2026). Detección:
3.0 s. Primera ejecución: `pnputil /export-driver` respondió *Missing or invalid target
directory* (no crea la carpeta) → la regla 3 (sin respaldo no se borra) lo detectó y **no borró**.
Con la carpeta creada antes: respaldado (9 archivos), quitado, el adaptador Bluetooth sigue `OK`.

### Dónde se puede equivocar
- `Win32_PnPSignedDriver` solo reporta el driver *principal* de cada dispositivo; un INF de clase
  `Extension` en uso podría verse «sin uso». Lo compensan dos cosas: la versión más nueva de cada
  grupo nunca se toca (Windows aplica la de mayor rango, normalmente la más nueva) y el respaldo.
- Agrupar por nombre de INF da por hecho que un fabricante no reutiliza el nombre para drivers
  distintos de la misma clase. No vimos ningún caso así, pero no está comprobado.
- No está en el mantenimiento automático: quitar drivers sin que nadie mire es justo lo que §9.4
  recomienda no hacer. Se podría hacer automático solo para la clase `Display` con > 2 versiones.

## 10.2 SMART con historial

### Por qué «Healthy» no basta
`Get-PhysicalDisk.HealthStatus` dice «Healthy» hasta muy tarde: depende del umbral del
fabricante, que se cruza cuando el disco ya está fallando. Los atributos que anuncian la falla
(sectores reasignados, pendientes, irrecuperables) solo están en la tabla SMART cruda, y su valor
por sí solo dice poco: 8 sectores reasignados estables durante años es normal; pasar de 0 a 8 en
una semana no.

### De dónde salen los datos
| Fuente | Discos | Qué da |
|---|---|---|
| `Get-StorageReliabilityCounter` | todos (NVMe incluido) | temperatura, desgaste, horas, errores sin corregir |
| `root\wmi MSStorageDriver_FailurePredictData` | SATA/ATA | tabla SMART cruda (512 B) |
| `MSStorageDriver_FailureThresholds` | SATA/ATA | umbrales del fabricante |
| `MSStorageDriver_FailurePredictStatus` | SATA/ATA | el disco predice su propia falla |

Formato de la tabla: 2 bytes de versión y 30 atributos de 12 bytes — id, banderas (2), valor
actual, peor, crudo (6 bytes, little-endian), reservado. Varios fabricantes meten más datos en
los bytes altos del crudo (la temperatura 194 lleva mínimo y máximo), así que se enmascara: 1 byte
para 194, 4 para el resto. La instancia WMI trae el modelo cortado a 16 caracteres
(`Prod_ST1000DM010-2EP1`): para saber a qué disco corresponde se compara el inicio del nombre,
ya normalizado.

### Cuándo avisa
- **Aviso por valor**: estado ≠ Sano, el disco predice falla, algún atributo con valor actual ≤
  umbral, > 0 en 5/187/197/198, errores sin corregir, ≥ 60 °C, desgaste ≥ 80 %.
- **Aviso por cambio** (contra la foto anterior): sube 5, 187, 197 o 198; suben los errores sin
  corregir; al ritmo de desgaste del SSD (medido desde la primera foto) se agotaría en menos de un
  año.
- Solo informativo: sube 199 (errores CRC: casi siempre es el cable SATA, no el disco).

Una foto por día en `salud_discos.jsonl`; la toman tanto la pantalla como el mantenimiento
automático, así que el historial se llena aunque nadie abra la app. El panel lee la última foto
(sin volver a consultar los discos) y muestra «⚠ Disco con aviso».

### Qué pasó en la PC de desarrollo
Seagate ST1000DM010 (SATA): 5 = 0, 187 = 0, 197 = 0, 198 = 0, 199 = 0, 4 937 h, 613 encendidos,
35 °C. Micron NVMe: solo contadores de Windows (31 °C, desgaste 0 %); el NVMe tiene su propio log
SMART, accesible por `IOCTL_STORAGE_QUERY_PROPERTY`, que queda pendiente.

### Lo que todavía no está comprobado
- Solo hay una foto: el aviso por cambio se probó con historial inventado en la prueba unitaria,
  no con un disco que se esté degradando de verdad.
- Los límites de «ritmo de desgaste» y 60 °C salen de foros y fabricantes; no los ajustamos con
  datos propios.
- Detrás de controladoras RAID o de algunos adaptadores USB no hay tabla SMART.
