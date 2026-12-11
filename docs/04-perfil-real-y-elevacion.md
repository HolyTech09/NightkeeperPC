# 4. Cuando el administrador es otra cuenta: trabajar sobre tu usuario

**El problema en corto.** En equipos administrados, el usuario de la sesión no es administrador y
la UAC pide la contraseña de *otra* cuenta (lo que se suele llamar «elevación por encima del
hombro»). El proceso elevado ve entonces el `HKCU`, `%APPDATA%`, `%TEMP%` y las carpetas conocidas
**del administrador**, no las del usuario: un limpiador limpia el perfil equivocado y un
desinstalador busca restos donde no están. Y nadie se entera: todo «funciona» y no hace nada útil.
La app lo corrige dentro del mismo proceso, antes de importar cualquier otro módulo y sin servicios
auxiliares.

## 4.1 Cómo se da cuenta la app

1. Usuario de la sesión interactiva: `WTSQuerySessionInformationW(WTS_CURRENT_SERVER, WTSGetActiveConsoleSessionId(), WTSUserName/WTSDomainName)`.
2. Usuario del proceso: `GetUserNameW`.
3. Si no coinciden: saca el SID del usuario de la sesión con `LookupAccountNameW` +
   `ConvertSidToStringSidW`, y la ruta de su perfil de
   `HKLM\…\ProfileList\<SID>\ProfileImagePath`.

## 4.2 Qué cambia para apuntar al usuario real

- `winreg.HKEY_CURRENT_USER` (una constante del módulo) se **reemplaza por un manejador abierto a
  `HKU\<SID>`**. Funciona porque todos los módulos leen `winreg.HKEY_CURRENT_USER` en el momento
  de llamar, no al importar; por eso `perfil.ajustar()` corre antes de importar el resto.
- Variables de entorno: `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP`, `TMP`, `HOMEDRIVE/PATH`.
- A los programas externos (`reg.exe export/delete`) se les pasan las rutas ya traducidas
  `HKCU\…` → `HKU\<SID>\…` (`perfil.ruta_reg`, prueba `test_ruta_reg_sin_cambio_de_perfil`).
- Las carpetas conocidas (Escritorio, Documentos, Descargas) se leen de `User Shell Folders` del
  usuario real, porque pueden estar en otro lado (OneDrive o, como en el equipo de desarrollo, otra
  unidad: `Z:\…\Desktop`). Usar `%USERPROFILE%\Desktop` fue un error real de la primera versión
  (§8).
- Las tareas programadas se crean con `/RU <usuario real> /IT`, así corren en la sesión de ese
  usuario.

## 4.3 Por qué no lo resolvimos de otra forma

| Alternativa | Problema |
|---|---|
| `CreateProcessAsUser` con el token de la sesión para la parte «de usuario» | dos procesos que tienen que hablarse entre sí, y el token sin elevar no puede limpiar lo de sistema |
| Pedir al usuario que corra sin elevar | la mitad de las funciones necesitan admin |
| Servicio que se hace pasar por el usuario | rompe R3 (nada residente) |

## 4.4 Lo que esto no cubre

Si la colmena del registro del usuario no está cargada (sesión cerrada), no se hace el cambio.
Las llamadas nativas de terceros a `SHGetKnownFolderPath` dentro del proceso siguen viendo al
administrador: solo cubrimos nuestro propio código. No pudimos probar el cambio completo en el
equipo de desarrollo (tiene una sola cuenta); lo que sí está cubierto son pruebas unitarias de la
traducción de rutas.
