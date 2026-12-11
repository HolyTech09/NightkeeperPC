# 16. Drivers sin Windows Update y lo que muestra el análisis

Después de instalar la 1.6.0 en su PC, el usuario pidió dos cosas:
1. Poder buscar drivers aunque tenga Windows Update apagado.
2. Ver qué va revisando el análisis del Panel, como lo hace Advanced SystemCare.

Además, la tabla de actualizaciones de drivers ahora muestra la versión que **tienes** junto a la **nueva**.

## 16.1 ¿De dónde saca Driver Booster sus drivers, y de dónde los sacamos nosotros?

Driver Booster (IObit) usa **su propia base de datos en la nube**. El programa manda los Hardware ID
del equipo a los servidores de IObit y ellos responden con lo que tienen. IObit junta esos drivers
de los fabricantes y de otras fuentes, y los empaqueta a su manera. NightkeeperPC no hace eso, por
lo que ya explicaba el cap. 9: nadie puede revisar de dónde viene cada paquete. Nosotros usamos dos
fuentes de Microsoft.

| Fuente | Cómo | Ventaja | Límite |
|---|---|---|---|
| **Windows Update** | API `Microsoft.Update.Session`, búsqueda `Type='Driver'` | Windows elige lo que corresponde a tu PC (rango del driver, OEM) | Necesita el servicio `wuauserv` |
| **Catálogo de Microsoft Update** | `catalog.update.microsoft.com/Search.aspx?q=<HWID>` por HTTPS (el mismo código del kit de red, cap. 12) | No usa el servicio; trae versiones que Windows Update no ofrece | 25 resultados por búsqueda; NightkeeperPC elige el paquete por fecha |

**Lo que vimos: la pausa no bloquea la búsqueda.** En la PC del usuario las actualizaciones están
**en pausa hasta 2077**, a través de `HKLM\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings`, y el
servicio `wuauserv` está en *Manual*. Aun así, la búsqueda por API respondió en 7.5 s con 5 drivers:
la pausa detiene las instalaciones automáticas, no las consultas. Si alguien deshabilita el servicio,
la búsqueda falla, y el mensaje de error sugiere usar el Catálogo.

## 16.2 Cómo se buscan drivers en el Catálogo, paso a paso

1. **Dispositivos** (`Win32_PnPEntity` y `Win32_PnPSignedDriver`): todos los Hardware ID y
   Compatible ID de cada dispositivo, junto con la versión y la fecha de su driver.
2. **Candidatos.** Cuentan los dispositivos con bus PCI, USB, HDAUDIO o ACPI que cumplen alguna de
   estas condiciones:
   - usan un driver de fabricante;
   - tienen un problema;
   - son de video, red, sonido, Bluetooth o cámara, aunque usen el driver genérico.

   En la PC de desarrollo: 14 de 165.
3. **Dos búsquedas por dispositivo**:
   - el ID sin `SUBSYS` ni `REV` (`PCI\VEN_10EC&DEV_8168`), que trae más versiones;
   - el ID completo con `SUBSYS`, que trae los paquetes hechos para ese modelo de placa.

   Las búsquedas corren en 4 hilos; la pasada completa tardó de 20 a 26 s.
4. **Elegir el paquete.** Se queda el de **fecha** más nueva para Windows 10/11 (Windows Server no
   cuenta), y solo si es más nuevo que el instalado.
   - **Se compara por fecha y no por versión**: Realtek numera su driver de red 1168.x en su página
     y 10.x en Windows Update, así que comparar versiones daría un falso «hay uno nuevo».
5. **Instalar**:
   1. bajar el `.cab` y extraerlo con `expand`;
   2. revisar que algún `.inf` nombre el Hardware ID del dispositivo (si no, no se instala);
   3. correr `pnputil /add-driver … /install`. Windows solo lo aplica si su rango es mejor que el
      actual.

   Antes se crea un punto de restauración, igual que con Windows Update.

**Lo que encontró en la PC de desarrollo**:
- Catálogo: 1 driver más nuevo, *Realtek(R) Audio* 6.0.9980.1 (2026-04-20) → 6.0.10029.1
  (2026-08-10).
- Windows Update: 5, todos complementos (componentes de software de Realtek, una extensión del
  monitor LG y Voice Clarity de Microsoft).
- Las dos fuentes encuentran cosas distintas.

## 16.3 La tabla muestra la versión que tienes junto a la nueva

- **Windows Update.** Cada resultado trae `DriverHardwareID`. Se busca qué dispositivo tiene ese ID
  y se muestran la versión y la fecha de su driver. La versión nueva sale del título, porque la API
  no la da aparte.
- **Extensiones.** Una extensión se suma al driver del dispositivo, así que la versión de ese driver
  no es la de la extensión. Antes del arreglo, el monitor LG mostraba el genérico de Microsoft de
  2006. Ahora una extensión toma la versión del almacén de drivers (`Get-WindowsDriver`,
  mismo fabricante y clase); si no hay, la tabla dice «— no instalado».

## 16.4 El Panel enseña qué va revisando mientras analiza

El Panel muestra, mientras analiza, una caja con tres partes:

- **Los cinco pasos**: Basura, Memoria, Arranque, Restos y Drivers. Cada paso pasa de ○ a ◉ (en
  curso) y a ✓ con su resultado, en el color de su gravedad.
- **Lo que se revisa en este momento**: la categoría con su carpeta, o el paso de la búsqueda de
  restos.
- **Una lista con letra de terminal**: una línea por cada carpeta de basura (archivos y tamaño, o
  «limpio»), cada programa de arranque (activo o desactivado), cada resto seguro y cada driver con
  problema.

Cada tarjeta de abajo dice «Revisando…» mientras le toca. El hilo que hace el trabajo manda tuplas
(`("paso", clave)`, `("log", texto, color)`…) por la misma señal de avance que ya usaba `en_fondo`.

## 16.5 Qué puede fallar o quedar mal

- La página del Catálogo no es una API documentada: si Microsoft cambia el HTML, la búsqueda deja de
  encontrar cosas. Fallaría sin instalar nada, porque el código que lee la página no encontraría filas.
- Que un paquete tenga fecha más nueva no garantiza que sea mejor para un equipo de marca. Windows
  decide al final según el rango del driver, y queda el punto de restauración.
- La versión instalada de una extensión es la más nueva del mismo fabricante en el almacén, no
  necesariamente la que está aplicada.
