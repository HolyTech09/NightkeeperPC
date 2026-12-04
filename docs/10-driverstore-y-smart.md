# 10. Dos tareas de mantenimiento que no se ven: versiones viejas de drivers y SMART con historial

**Resumen.** Dos mantenimientos que ningún usuario hace a mano pero que importan en PCs viejas.
(a) Cada actualización de un driver deja la versión anterior en el *DriverStore*; los de video
pesan de 0.5 a 1.5 GB cada uno. Formulamos qué paquetes sobran como una regla sobre grupos
(mismo INF original, proveedor y clase) con dos invariantes: nunca la versión más nueva y nunca
una en uso; y añadimos un tercero que Driver Store Explorer no tiene: **sin respaldo no se borra**.
(b) La salud de un disco se lee mejor como **derivada** que como valor: guardamos una foto diaria
de la tabla SMART cruda y avisamos cuando un atributo grave sube. Ambas cosas se probaron en la
PC de desarrollo; la primera encontró un fallo real (pnputil exige que la carpeta de destino
exista) que el tercer invariante convirtió en un «no hizo nada» en vez de un borrado sin respaldo.

## 10.1 Versiones viejas en el DriverStore

### Problema
`C:\Windows\System32\DriverStore\FileRepository` guarda todos los paquetes de drivers de
terceros (`oemN.inf`) que se han instalado. Windows no borra los anteriores al actualizar porque
sirven para *revertir*. En una PC con varios años de drivers de NVIDIA el almacén crece a 5–15 GB.

### Método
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

`elegir_viejos` es una función pura (lista de diccionarios → lista) y tiene prueba unitaria con
los tres casos que importan: versión numérica, una versión vieja en uso, impresoras.

### Resultado en la PC de desarrollo
30 paquetes de terceros, 64 dispositivos con driver, 1 grupo duplicado: el filtro Bluetooth de
Mediatek (`1.927.0.202` de 2022, sin uso, 2.8 MB; se queda `1.1147.0.618` de 2026). Detección:
3.0 s. Primera ejecución: `pnputil /export-driver` respondió *Missing or invalid target
directory* (no crea la carpeta) → el invariante 3 lo detectó y **no borró**. Con la carpeta creada
antes: respaldado (9 archivos), quitado, el adaptador Bluetooth sigue `OK`.

### Amenazas a la validez
- `Win32_PnPSignedDriver` solo reporta el driver *principal* de cada dispositivo; un INF de clase
  `Extension` en uso podría verse «sin uso». Lo mitiga que la versión más nueva de cada grupo
  nunca se toca (Windows aplica la de mayor rango, normalmente la más nueva) y el respaldo.
- Agrupar por nombre de INF supone que un fabricante no reutiliza el nombre para drivers
  distintos de la misma clase. No vimos contraejemplos, pero es un supuesto.
- No está en el mantenimiento automático: quitar drivers sin que nadie mire es el tipo de acción que
  §9.4 desaconseja. Variante posible: automático solo para clases `Display` con > 2 versiones.

## 10.2 SMART con historial

### Problema
`Get-PhysicalDisk.HealthStatus` dice «Healthy» hasta muy tarde: depende del umbral del
fabricante, que se cruza cuando el disco ya está fallando. Los atributos que predicen la falla
(sectores reasignados, pendientes, irrecuperables) solo están en la tabla SMART cruda, y su valor
absoluto dice poco: 8 sectores reasignados estables durante años es normal; pasar de 0 a 8 en una
semana no.

### Fuentes
| Fuente | Discos | Qué da |
|---|---|---|
| `Get-StorageReliabilityCounter` | todos (NVMe incluido) | temperatura, desgaste, horas, errores sin corregir |
| `root\wmi MSStorageDriver_FailurePredictData` | SATA/ATA | tabla SMART cruda (512 B) |
| `MSStorageDriver_FailureThresholds` | SATA/ATA | umbrales del fabricante |
| `MSStorageDriver_FailurePredictStatus` | SATA/ATA | el disco predice su propia falla |

Formato de la tabla: 2 bytes de versión y 30 atributos de 12 bytes — id, banderas (2), valor
actual, peor, crudo (6 bytes, little-endian), reservado. Varios fabricantes empaquetan más datos en
los bytes altos del crudo (la temperatura 194 lleva mínimo y máximo), así que se enmascara: 1 byte
para 194, 4 para el resto. La instancia WMI trae el modelo cortado a 16 caracteres
(`Prod_ST1000DM010-2EP1`): se empareja con el disco por prefijo normalizado del nombre.

### Reglas
- **Aviso por valor**: estado ≠ Sano, el disco predice falla, algún atributo con valor actual ≤
  umbral, > 0 en 5/187/197/198, errores sin corregir, ≥ 60 °C, desgaste ≥ 80 %.
- **Aviso por cambio** (contra la foto anterior): sube 5, 187, 197 o 198; suben los errores sin
  corregir; el ritmo de desgaste del SSD (desde la primera foto) lo agota en menos de un año.
- Informativo: sube 199 (errores CRC: casi siempre el cable SATA, no el disco).

Una foto por día en `salud_discos.jsonl`; la toma tanto la pantalla como el mantenimiento automático,
así que el historial se llena aunque nadie abra la app. El panel lee la última foto (sin volver a
consultar los discos) y muestra «⚠ Disco con aviso».

### Resultado en la PC de desarrollo
Seagate ST1000DM010 (SATA): 5 = 0, 187 = 0, 197 = 0, 198 = 0, 199 = 0, 4 937 h, 613 encendidos,
35 °C. Micron NVMe: solo contadores de Windows (31 °C, desgaste 0 %); el NVMe expone su propio log
SMART por `IOCTL_STORAGE_QUERY_PROPERTY`, que queda como variante.

### Amenazas a la validez
- Una foto: la regla por cambio se probó con historial sintético en la prueba unitaria, no con un
  disco degradándose de verdad.
- Los umbrales de «ritmo de desgaste» y 60 °C son de la literatura de foros/fabricantes, no
  calibrados.
- Detrás de controladoras RAID o algunos USB no hay tabla SMART.
