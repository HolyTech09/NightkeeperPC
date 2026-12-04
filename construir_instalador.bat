@echo off
rem Genera «Instalar NightkeeperPC <version>.exe» en esta carpeta.
rem Necesita una vez: python -m pip install pyinstaller   y   Inno Setup 6 (winget install JRSoftware.InnoSetup)
cd /d "%~dp0"
for /f %%v in ('python -c "import nightkeeper; print(nightkeeper.__version__)"') do set VER=%%v

rem Primero las pruebas: si alguna falla, no se genera el instalador
python -m pytest tests -q
if errorlevel 1 (
  echo Fallaron las pruebas.
  goto fallo
)

rem Version «carpeta» (onedir): abre mucho mas rapido que el .exe de un solo archivo en PCs viejas
python -m PyInstaller --noconfirm --clean --onedir --windowed --uac-admin ^
  --name NightkeeperPC --icon "%~dp0recursos\nightkeeper.ico" --add-data "%~dp0recursos;recursos" ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf ^
  --exclude-module tkinter --exclude-module pytest ^
  --distpath "%~dp0dist" --workpath "%~dp0build" --specpath "%~dp0build" "%~dp0app.py"
if errorlevel 1 goto fallo

set ISCC=
for %%p in ("%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe") do if exist %%p set ISCC=%%p
if not defined ISCC (
  echo Falta Inno Setup 6: winget install JRSoftware.InnoSetup
  goto fallo
)
%ISCC% /Q /DVersion=%VER% "%~dp0instalador\NightkeeperPC.iss"
if errorlevel 1 goto fallo
rmdir /s /q "%~dp0build" 2>nul
rmdir /s /q "%~dp0dist" 2>nul
echo Listo: Instalar NightkeeperPC %VER%.exe
exit /b 0

:fallo
echo No se pudo generar el instalador.
pause
exit /b 1
