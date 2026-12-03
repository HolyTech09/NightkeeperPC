# 4. ¿De quién es `HKEY_CURRENT_USER`? Identidad efectiva bajo elevación con otra cuenta

**Resumen.** En equipos administrados, el usuario de la sesión no es administrador y la UAC pide
credenciales de *otra* cuenta («elevación por encima del hombro»). El proceso elevado ve entonces
el `HKCU`, `%APPDATA%`, `%TEMP%` y las carpetas conocidas **del administrador**, no las del usuario:
un limpiador limpia el perfil equivocado y un desinstalador busca restos donde no están. Este es un
error silencioso — todo «funciona» y no hace nada útil. Describimos una corrección en el proceso,
antes de importar cualquier otro módulo, sin servicios auxiliares.

## 4.1 Detección

1. Usuario de la sesión interactiva: `WTSQuerySessionInformationW(WTS_CURRENT_SERVER, WTSGetActiveConsoleSessionId(), WTSUserName/WTSDomainName)`.
2. Usuario del proceso: `GetUserNameW`.
3. Si difieren: SID de la sesión con `LookupAccountNameW` + `ConvertSidToStringSidW`; ruta del
   perfil desde `HKLM\…\ProfileList\<SID>\ProfileImagePath`.

## 4.2 Reasignación

- `winreg.HKEY_CURRENT_USER` (una constante del módulo) se **reemplaza por un manejador abierto a
  `HKU\<SID>`**. Funciona porque todos los módulos usan `winreg.HKEY_CURRENT_USER` en tiempo de
  llamada; por eso `perfil.ajustar()` corre antes de importar el resto.
- Variables de entorno: `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP`, `TMP`, `HOMEDRIVE/PATH`.
- Programas externos (`reg.exe export/delete`) reciben rutas traducidas `HKCU\…` → `HKU\<SID>\…`
  (`perfil.ruta_reg`, prueba `test_ruta_reg_sin_cambio_de_perfil`).
- Carpetas conocidas (Escritorio, Documentos, Descargas) se leen de
  `User Shell Folders` del usuario real, porque pueden estar redirigidas (OneDrive o, como en el
  equipo de desarrollo, otra unidad: `Z:\…\Desktop`). Usar `%USERPROFILE%\Desktop` fue un error
  real de la primera versión (§8).
- Las tareas programadas se crean con `/RU <usuario real> /IT` (corren en su sesión).

## 4.3 Por qué no otras soluciones

| Alternativa | Problema |
|---|---|
| `CreateProcessAsUser` con el token de la sesión para la parte «de usuario» | dos procesos, IPC, y el token sin elevar no puede limpiar lo de sistema |
| Pedir al usuario que corra sin elevar | la mitad de las funciones necesitan admin |
| Servicio que impersona | viola R3 (sin residentes) |

## 4.4 Limitaciones

Si la colmena del usuario no está cargada (sesión cerrada) no se reasigna. `SHGetKnownFolderPath`
de llamadas nativas de terceros dentro del proceso sigue viendo al administrador: solo cubrimos
nuestro propio código. La reasignación no se pudo probar extremo a extremo en el equipo de
desarrollo (una sola cuenta); está cubierta por pruebas unitarias de la traducción de rutas.
