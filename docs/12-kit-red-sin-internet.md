# 12. Drivers de red para una PC sin internet

**En pocas palabras.** El caso típico de una PC vieja recién formateada: Windows instala video
genérico, almacenamiento y USB, pero no reconoce la tarjeta Wi-Fi o Ethernet, y sin red no hay
Windows Update que traiga lo demás. Hicimos un kit que se arma en una PC con internet y se instala
en la que no tiene: drivers de red de 63 chips comunes, bajados del Catálogo de Microsoft Update,
revisados contra el chip y guardados comprimidos. En la PC de desarrollo: 62 de 63 chips cubiertos
con 36 paquetes, 269 MB, 13.5 minutos. Al instalarlo solo cambian los dispositivos que no tenían
driver.

## 12.1 De dónde sacar los drivers y por qué de ahí

| Alternativa | Por qué no |
|---|---|
| Meter los drivers en el instalador o el repo | licencias: varios fabricantes no permiten redistribuirlos; además inflaría el instalador para todos |
| «Driver pack» completo (video, audio, chipset…) | decenas de GB; Windows ya trae lo genérico y, con red, Windows Update trae lo específico |
| Bajar de las páginas de los fabricantes | cada uno con formato distinto, instaladores .exe con extras, enlaces que cambian |
| **Catálogo de Microsoft Update, solo red** | misma fuente que Windows Update (paquetes firmados por Microsoft/WHQL), `.cab` con `.inf` puro, se puede buscar por hardware ID |

El kit se **baja en la máquina del usuario**: este proyecto no redistribuye ningún driver.

## 12.2 Cómo se arma el kit

1. **Chips**: lista hecha a mano de 63 hardware IDs (`PCI\VEN_xxxx&DEV_yyyy`,
   `USB\VID_xxxx&PID_yyyy`) de Wi-Fi y Ethernet de 2010 a hoy, más los de la propia PC
   (`Get-PnpDevice -Class Net`).
2. **Búsqueda**: `Search.aspx?q=<hardware ID>` devuelve una tabla HTML (título, productos,
   clasificación, fecha, versión, tamaño por fila `<guid>_C<k>_R<n>`).
3. **Elección**: de clasificación *Networking*; entre los que listan *Windows 10* (instalan
   también en 11 y cubren las PCs viejas), el de versión **numérica** más alta (10.75 > 10.8) y
   luego fecha. Si ninguno lista Windows 10, el más nuevo de red.
4. **Descarga**: `DownloadDialog.aspx` (POST con el id) devuelve el enlace al `.cab`. Un paquete
   que sirve para varios chips se baja una sola vez (36 paquetes para 62 chips).
5. **Revisión**: se extrae a una carpeta temporal y algún `.inf` debe contener el ID buscado
   (`VEN_10EC&DEV_8168`; se leen INF en UTF-16 y ANSI). Si no, se descarta.
6. **Qué se guarda**: el `.cab` tal cual (en una prueba de 3 paquetes: 31 MB comprimidos vs 126
   MB extraídos) + `kit.json` (qué paquete cubre qué chip) + `LEEME.txt` con los pasos para
   hacerlo a mano (`expand` + `pnputil`).

## 12.3 Instalación sin internet

`expand` de cada `.cab` → `pnputil /add-driver <tmp>\*.inf /subdirs` (solo al almacén) →
`pnputil /scan-devices` (Windows vuelve a revisar los dispositivos y los que están **sin driver**
toman el mejor del almacén). Los que ya funcionan no cambian. En Windows 10 anterior a 2004, que no
tiene `/scan-devices`, se usa `/install`. Antes y después se listan los dispositivos con código 1,
10, 18 o 28 para informar qué se arregló y qué sigue sin driver.

El instalador ejecuta `--instalar-kit "{src}\Drivers de red"` si la carpeta está junto a él,
**antes** de importar la configuración: con una USB que lleve instalador + kit + `nightkeeper.json`,
una PC formateada queda con red, configurada y con mantenimiento automático.

## 12.4 Lo que medimos

- Kit completo: 812 s, 36 paquetes, 62/63 chips, 269 MB; la revisión no descartó ningún paquete.
  Sin resultado: MediaTek MT7921AU (USB), que el catálogo no lista con ese ID.
- Instalación probada con el paquete Intel AX200 en una PC **sin** ese hardware: agregó 2 paquetes
  (`netwtw08.inf`, `netwtw6e.inf`), no cambió ningún dispositivo, el Ethernet siguió arriba;
  luego se quitaron con `pnputil /delete-driver`.

## 12.5 Qué puede fallar y lo que falta probar

- **No se probó en una PC que de verdad no tenga driver de red.** Es la prueba que falta: formatear
  una PC vieja (o deshabilitar el driver de la tarjeta en una VM con passthrough) y correr el
  instalador desde la USB.
- La página del catálogo no es una API: si Microsoft cambia el HTML, la búsqueda deja de
  encontrar filas. Se notaría como «sin driver» en todos los chips (no instala nada incorrecto).
- La lista de chips está hecha a mano; chips menos comunes (Marvell, Aquantia, Realtek USB 2.5G)
  quedan fuera, aunque los de la PC que arma el kit siempre se incluyen.
- `scan-devices` sobre dispositivos que ya tienen driver: no vimos cambios, pero Windows podría
  preferir un driver del almacén con mejor rango si el dispositivo se reinstala más adelante. Son
  drivers del mismo catálogo que usa Windows Update.
