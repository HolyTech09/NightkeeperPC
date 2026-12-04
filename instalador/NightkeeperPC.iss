; Instalador de NightkeeperPC (Inno Setup 6). Se genera con construir_instalador.bat.
; Para cambiar el nombre del programa basta con cambiar «Nombre» aqui (y el del .exe en el .bat).

#define Nombre "NightkeeperPC"
#define Exe "NightkeeperPC.exe"
#ifndef Version
  #define Version "1.0.0"
#endif

[Setup]
AppId={{6E2B7C1A-4F3D-4C8E-9A51-C1EA7C0F2D10}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
AppPublisher={#Nombre}
DefaultDirName={autopf}\{#Nombre}
DefaultGroupName={#Nombre}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Nombre}
SetupIconFile=..\recursos\nightkeeper.ico
; el buho del logo en el asistente (varios tamaños para pantallas con escala)
WizardImageFile=asistente_164.bmp,asistente_205.bmp,asistente_246.bmp,asistente_328.bmp
WizardSmallImageFile=asistente_chico_55.bmp,asistente_chico_69.bmp,asistente_chico_83.bmp,asistente_chico_110.bmp
OutputDir=..
OutputBaseFilename=Instalar {#Nombre} {#Version}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Python 3 y Qt 6 necesitan Windows 10 (1809) o mas nuevo
MinVersion=10.0.17763
CloseApplications=force
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"
Name: "automatica"; Description: "Mantenimiento automático: limpiar cada semana sin que nadie lo abra"
Name: "automatica\diaria"; Description: "Mejor cada día"; Flags: unchecked exclusive
Name: "automatica\semanal"; Description: "Cada semana (domingo)"; Flags: exclusive
Name: "automatica\mensual"; Description: "Cada mes (día 1)"; Flags: unchecked exclusive

[Files]
Source: "..\dist\{#Nombre}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; DestName: "Léeme.md"; Flags: ignoreversion

[InstallDelete]
; versiones anteriores dejaban archivos que ya no existen
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#Nombre}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\{#Exe}"; Tasks: escritorio

[Run]
Filename: "{app}\{#Exe}"; Parameters: "--programar diaria"; Flags: runhidden waituntilterminated; Tasks: automatica\diaria; StatusMsg: "Programando el mantenimiento automático…"
Filename: "{app}\{#Exe}"; Parameters: "--programar semanal"; Flags: runhidden waituntilterminated; Tasks: automatica\semanal; StatusMsg: "Programando el mantenimiento automático…"
Filename: "{app}\{#Exe}"; Parameters: "--programar mensual"; Flags: runhidden waituntilterminated; Tasks: automatica\mensual; StatusMsg: "Programando el mantenimiento automático…"
; si junto al instalador esta la carpeta «Drivers de red» (kit sin internet), primero la red
Filename: "{app}\{#Exe}"; Parameters: "--instalar-kit ""{src}\Drivers de red"""; Flags: runhidden waituntilterminated; Check: DirExists(ExpandConstant('{src}\Drivers de red')); StatusMsg: "Instalando drivers de red sin internet…"
; si junto al instalador hay un nightkeeper.json (exportado desde otra PC), se copia esa configuracion
Filename: "{app}\{#Exe}"; Parameters: "--importar ""{src}\nightkeeper.json"""; Flags: runhidden waituntilterminated; Check: FileExists(ExpandConstant('{src}\nightkeeper.json')); StatusMsg: "Copiando la configuración…"
; y, si el usuario lo deja marcado, reinstalar los programas que traiga ese archivo (abre la ventana)
Filename: "{app}\{#Exe}"; Parameters: "--reinstalar-programas ""{src}\nightkeeper.json"""; Description: "Abrir {#Nombre} y reinstalar los programas de nightkeeper.json"; Flags: nowait postinstall skipifsilent; Check: FileExists(ExpandConstant('{src}\nightkeeper.json'))
Filename: "{app}\{#Exe}"; Description: "Abrir {#Nombre}"; Flags: nowait postinstall skipifsilent; Check: not FileExists(ExpandConstant('{src}\nightkeeper.json'))

[UninstallRun]
; quita la limpieza automatica, devuelve al inicio normal los programas que NightkeeperPC retrasaba,
; deshace los ajustes de privacidad que puso y el perfil de rendimiento activo
Filename: "{app}\{#Exe}"; Parameters: "--al-desinstalar"; Flags: runhidden waituntilterminated; RunOnceId: "AlDesinstalar"

[Messages]
es.WelcomeLabel2=Se instalará [name/ver] en esta computadora.%n%nLimpia, desinstala sin dejar restos, actualiza programas y drivers y puede mantener la PC sola cada semana.
; al terminar de desinstalar: avisa que los respaldos se quedan
es.UninstalledAll=%1 se quitó de esta computadora.%n%nTus respaldos (archivos .reg y copias de drivers) se quedan en Documentos\NightkeeperPC y en AppData\Local\NightkeeperPC\respaldos por si los necesitas. Si ya no te sirven, puedes borrar esas carpetas.
