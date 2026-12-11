# 14. Reinstalar tus programas en otra PC y avisar de versiones nuevas

**En corto.** Con el kit de red (cap. 12) y la configuración clonada (§11.4), a una PC recién
formateada todavía le faltaban sus programas. Ahora `nightkeeper.json` puede llevar la lista de
programas (idea sacada de UniGetUI) y la otra PC instala con winget los que falten. Además,
NightkeeperPC avisa cuando hay una versión nueva en GitHub Releases y se actualiza con un clic. En la PC de desarrollo:
75 programas reinstalables, 46 marcados (las dependencias van desmarcadas); armar la lista tarda 3–4 s.

## 14.1 Llevarte la lista de tus programas

### Cómo se arma y cómo se reinstala

1. **Qué se puede reinstalar**: `winget export` (solo lo que winget sabe instalar desde un origen;
   en esta PC dejó fuera Notepad++, WinRAR, Zed, Spotify y Realtek Audio Control por no
   encontrarlos en ningún origen con esa versión instalada).
2. **Nombres**: `winget list`, porque el export solo trae ids.
3. **Dependencias desmarcadas**: Visual C++, VCLibs, UI.Xaml, Windows App Runtime, .NET Native,
   XNA, App Installer, Edge, WebView2, DirectX, PhysX, OpenAL, Apple Mobile Device Support, Python
   Launcher, Terminal, WSL. Cada programa vuelve a instalar las que necesita.
4. El usuario elige en una lista con casillas; se guarda `programas: [{id, nombre, fuente}]`.
5. **En la otra PC**: al importar (o al terminar el instalador, si el usuario deja marcada la
   casilla «Abrir NightkeeperPC y reinstalar los programas de nightkeeper.json»), se calcula qué
   falta (`winget list`), el usuario confirma y se corre `winget install --id … --exact
   --source … --silent` uno por uno, con el resultado de cada uno.

### Por qué un nightkeeper.json ajeno no puede colar comandos

`nightkeeper.json` puede venir de cualquier lado. Los ids se validan con `[\w.+-]+` antes de
llegar a la línea de comandos (un id `x & del *` se descarta) y la fuente solo puede ser
`winget` o `msstore`. Nada se instala sin que el usuario lo vea en la lista.

### Un error que apareció: la tabla de `winget list` se cortaba en la fila 5

El lector de tablas de winget (§ actualizador) terminaba la tabla en el primer renglón más corto
que la última columna, para no leer el pie «27 actualizaciones disponibles.». En `winget list`
los programas **sin origen** (MSIX, instalados a mano) no tienen esa columna: la lectura paraba
en el quinto programa y «faltaban» 43 de 46 programas que sí estaban. Corrección: una fila es
fila si tiene texto en la columna del id y un espacio justo antes; el pie es texto corrido que
cruza esa frontera. Con eso, `winget list` da 164 filas y `winget upgrade` sigue dando las mismas.

### Qué pasa si el programa «ya estaba instalado»

`winget install` de algo instalado devuelve `0x8A15002B` (no hay versión más nueva) o
`0x8A150061` (ya instalado). Los contamos como éxito. Nota: el código llega **sin signo**
(2316632107), así que comparamos `código & 0xFFFFFFFF`. En la primera prueba, `winget install
7zip.7zip` con 7-Zip ya instalado lo **actualizó** de 26.03 a 26.06 (había versión nueva): instalar
no es idempotente si hay actualización. Por eso solo se instala lo que falta.

## 14.2 Avisar cuando sale una versión nueva de NightkeeperPC

- Al abrir la ventana (a los 8 s, en segundo plano), como mucho **una vez al día**:
  `GET api.github.com/repos/HolyTech09/NightkeeperPC/releases/latest`. No se envía nada de la PC.
  Sin internet no pasa nada.
- Si `tag_name` es más nuevo (comparación numérica: 1.10 > 1.9), aparece un botón en la barra de
  título. Al pulsarlo muestra las notas del release, baja el instalador a la carpeta temporal
  (solo si el enlace es de `github.com/HolyTech09/NightkeeperPC/releases/download/`, y comprueba
  el tamaño), lo abre y cierra NightkeeperPC. El asistente de Inno Setup recuerda las opciones de
  la instalación anterior.
- **Sin firma digital** (decisión: no pagar un certificado): el instalador bajado así no lleva la
  marca «descargado de internet», por lo que SmartScreen no lo detiene; sí aparece la UAC.

**Cómo lo probamos.** Con la versión local simulada en 1.3.0: detecta 1.4.0, elige
`Instalar.NightkeeperPC.1.4.0.exe` (36 313 464 bytes) y lo baja completo en 31 s. Con 1.4.0 no
muestra nada.

## 14.3 Lo que no está probado y lo que puede fallar

- No probamos la reinstalación completa en una PC formateada (instalar 46 programas toma su rato y
  cambia la PC).
- Los paquetes de la Microsoft Store (`msstore`) pueden pedir iniciar sesión con una cuenta de
  Microsoft en la otra PC; si falla, queda en el informe.
- Si GitHub cambia el formato del API o el nombre del instalador deja de empezar por «Instalar»,
  el aviso simplemente no aparece.
