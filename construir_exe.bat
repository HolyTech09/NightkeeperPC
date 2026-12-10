@echo off
setlocal
rem Genera NightkeeperPC.exe (un solo archivo) en esta carpeta.
rem Necesita una vez: python -m pip install pyinstaller
cd /d "%~dp0"
rem Lo que entra y lo que se deja fuera (plugins y DLLs de Qt sin usar) esta en NightkeeperPC.spec
set NK_UN_ARCHIVO=1
python -m PyInstaller --noconfirm --clean ^
  --distpath "%~dp0." --workpath "%~dp0build" "%~dp0NightkeeperPC.spec"
if errorlevel 1 (
  echo No se pudo generar el ejecutable.
  pause
  exit /b 1
)
rmdir /s /q "%~dp0build" 2>nul
echo Listo: NightkeeperPC.exe
