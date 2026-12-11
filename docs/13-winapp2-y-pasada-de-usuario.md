# 13. Limpiezas de la comunidad (winapp2.ini) y actualizar con tu usuario

**En corto.** Aquí van dos ideas que quedaron pendientes al revisar otros programas (cap. 9).
(1) Leer [winapp2.ini](https://github.com/MoscaDotTo/Winapp2), la lista que mantiene la comunidad
(CC BY-SA 4.0) y que usan CCleaner y BleachBit, para limpiar miles de programas sin escribirlos a
mano, más un `limpiadores.json` propio con el mismo formato. (2) Pasar winget una segunda vez con
la cuenta del usuario que tiene la sesión abierta, para cuando NightkeeperPC se abre con otra
cuenta de administrador (idea sacada de Winget-AutoUpdate). En la PC de desarrollo: de 4 068
entradas, 135 aplican; la pasada con la cuenta del usuario da la misma lista que la normal (es la
misma cuenta) en 9 s.

## 13.1 winapp2.ini: miles de limpiezas escritas por la comunidad

### Qué opciones había y por qué elegimos esta

| Alternativa | Por qué no |
|---|---|
| Incluir winapp2.ini en el instalador | CC BY-SA obliga a redistribuir bajo la misma licencia; el programa es MIT. Además cambia cada semana |
| Usar también `RegKey` | NightkeeperPC no limpia el registro (cap. 9.4: los limpiadores de registro rompen Windows y no liberan nada medible) |
| Marcar por defecto lo que winapp2 trae | son 4 000 entradas escritas por voluntarios; algunas borran datos (ver abajo) |
| **Bajarlo a pedido, solo archivos, todo desmarcado, con vetos propios** | el usuario decide, la licencia queda intacta (no lo redistribuimos) y lo peligroso no llega a la lista |

Usamos la variante `Non-CCleaner/Winapp2.ini` (la de BleachBit), que también trae lo que
CCleaner ya tiene integrado.

### Qué partes del formato entiende la app

- `Detect` (clave del registro, vista de 64 y 32 bits), `DetectFile` (ruta con comodines),
  `SpecialDetect` (`DET_CHROME`…), `DetectOS=min|max`. Sin ninguna: aplica siempre.
- `FileKeyN=ruta|patrón1;patrón2|modo`: sin modo, los archivos de esa carpeta; `RECURSE`, también
  los de subcarpetas; `REMOVESELF`, todo y la carpeta misma si queda vacía.
- `ExcludeKey` `FILE|` y `PATH|`. `REG|` se ignora.
- Variables de CCleaner: `%ProgramFiles%` vale por las dos carpetas de programas,
  `%CommonAppData%` = ProgramData, `%LocalLowAppData%`, `%Documents%`.
- `Warning=` → la fila lleva ⚠, el aviso en la descripción, y **nunca** entra en la limpieza
  automática aunque esté marcada.

### Reglas que nunca se rompen (winapp2 no las garantiza)

Al revisar qué borraría cada entrada en la PC de desarrollo encontramos, entre otras:

| Entrada | Lo que borra | Qué hicimos |
|---|---|---|
| *Zen Saved Usernames & Passwords* | `key4.db`, `logins.json` | **vetada** por nombre y por archivo |
| *Zen Caches* | incluye `cert9.db` (certificados del perfil) | se quita ese archivo del patrón |
| *Windows Recycle Bin* | `C:\$Recycle.Bin` directamente | vetada: la papelera ya tiene su categoría |
| *Python* | `%ProgramFiles%\Python*`, `%SystemDrive%\Python*` | esas dos rutas se descartan (base demasiado amplia); queda la caché de pip |
| *… Web Storage*, *… Cookies*, *… Session*, *… History* | datos de páginas, sesiones | se ofrecen con ⚠ y fuera de la automática |

Las reglas que la app aplica siempre:

1. **Nombres vetados**: contraseñas, usuarios, credenciales, logins, monederos, favoritos,
   sincronización, partidas guardadas, papelera, certificados.
2. **Archivos vetados** en cualquier patrón y al analizar (un `*` tampoco los arrastra):
   `key3/4.db`, `logins.json`, `Login Data`, `cert8/9.db`, `places.sqlite`, `favicons.sqlite`,
   `Web Data`, `Local State` (sin él Chromium no descifra las cookies), `*.kdbx`, `wallet.dat`,
   `*.pfx`, `*.p12`, `*.pem`, `*.key`.
3. **Rutas prohibidas** como base (exactas): raíz del disco, Windows, el perfil, AppData,
   LocalAppData, ProgramData, Program Files, Public, `C:\Users`. **Prefijos** bajo los que nada se
   borra: System32, SysWOW64, WinSxS, servicing, Boot, Fonts, INF, `$Recycle.Bin`, Documentos,
   Escritorio, Descargas, Imágenes, Música, Videos, OneDrive, Favoritos, Partidas guardadas. La
   parte fija de una ruta con comodines (lo anterior al primer `*`) también debe ser segura, y cada
   carpeta que el comodín encuentre se vuelve a comprobar al analizar.
4. **Sin doble conteo**: lo que ya vacía una categoría integrada (caché de Chrome, pip, Steam…) no
   se cuenta ni se borra otra vez desde winapp2.
5. Fuera del perfil (Program Files, ProgramData) la categoría pide administrador.

### Lo que encontró en la PC de desarrollo

| | |
|---|---|
| Entradas | 4 068 (versión 261121, 1.8 MB) |
| Aplican en la PC de desarrollo | 135 (23 con ⚠) |
| Entradas cuyas rutas se descartaron todas | 257 |
| Tiempo de lectura + detección | 0.5 s (se hace al abrir *Limpieza*) |
| Encontrado sin doble conteo | ≈ 22 GB, sobre todo actualizaciones viejas de NVIDIA (4.2 GB), caché de Spotify de la Tienda (2.1 GB), paquetes del instalador de Visual Studio (1.3 GB), registros de DaVinci Resolve (1.1 GB) |

### limpiadores.json: tus propias limpiezas

Mismo formato, para lo que winapp2 no tiene. En `Documentos\NightkeeperPC\limpiadores.json`:

```json
[{"nombre": "Mi programa", "descripcion": "Caché que se vuelve a crear",
  "detectar": ["%AppData%\\MiProg"], "registro": ["HKCU\\Software\\MiProg"],
  "archivos": ["%AppData%\\MiProg\\cache|*|RECURSE", "%AppData%\\MiProg|*.log"],
  "excluir": ["FILE|%AppData%\\MiProg\\cache|importante.bin"],
  "procesos": ["miprog"], "marcada": false}]
```

Le aplican los mismos vetos y las mismas rutas prohibidas.

## 13.2 Actualizar también lo que el usuario instaló «solo para mí»

**El problema.** En la PC de un usuario sin derechos, el técnico abre NightkeeperPC con *su* cuenta de
administrador. El capítulo 4 ya resolvió el perfil (HKCU, AppData) para limpieza y privacidad,
pero winget no lee variables de entorno para saber de quién es: corre con el token del proceso y
solo ve lo instalado para la máquina y para el técnico. Lo que el usuario instaló «solo para mí»
(Discord, VS Code de usuario, Spotify, Zoom…) no aparece.

**Cómo lo hace la app.** Si `perfil.USUARIO_REAL` está definido:

1. Escribe un `.cmd` en la carpeta temporal **del usuario** que corre
   `winget upgrade …` con la salida a un archivo y el código de salida a otro.
2. Registra una tarea de una sola vez con principal = la cuenta del usuario, `LogonType
   Interactive` (no hace falta su contraseña: corre en su sesión abierta), `RunLevel Limited` (sin
   elevar), acción `conhost.exe --headless cmd /c …` (sin ventana).
3. Corre `Start-ScheduledTask`, espera el archivo del código, lee la salida y **borra la tarea y
   la carpeta** pase lo que pase.
4. Los paquetes de esa lista que no estaban en la del proceso se agregan con «(de usuario)» y se
   actualizan por el mismo camino (`winget upgrade --id … --silent`, alcance del usuario).

El mantenimiento automático no lo necesita: su tarea ya corre con la cuenta de la sesión.

**Cómo lo probamos** (la PC de desarrollo tiene una sola cuenta, así que probamos el mecanismo con esa misma):
`winget --version` → código 0, `v1.29.380`, 5 s; `winget upgrade` → 27 paquetes, idéntica a la
pasada directa, 9 s; un comando inválido devuelve el código de error de winget; no queda ninguna
tarea en `\NightkeeperPC\`.

**Un error que apareció.** `echo %errorlevel%> archivo` con código 0 se convierte en `echo 0> archivo`,
que cmd interpreta como «redirigir el descriptor 0»: el archivo queda vacío. Lo escribimos al revés:
`>"archivo" echo %errorlevel%`.

## 13.3 Lo que no está probado y lo que puede fallar

- No probamos la pasada de usuario con **dos cuentas reales** (técnico + usuario sin derechos).
- `conhost --headless` existe desde Windows 10 1809, que es el mínimo del programa.
- winapp2 cambia: una entrada nueva puede traer un patrón peligroso que los vetos no cubran. Por
  eso todo viene desmarcado y la descripción lista las rutas que borraría.
- La detección por clave del registro (`Detect=`) mira HKCU del proceso; con otra cuenta de
  administrador se usa la colmena del usuario de la sesión (cap. 4), que es lo correcto.
