@echo off
rem Genera NightkeeperPC.exe (un solo archivo) en esta carpeta.
rem Necesita una vez: python -m pip install pyinstaller
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --uac-admin --name NightkeeperPC --icon "%~dp0recursos\nightkeeper.ico" --add-data "%~dp0recursos;recursos" ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf ^
  --exclude-module tkinter --exclude-module pytest ^
  --distpath "%~dp0." --workpath "%~dp0build" --specpath "%~dp0build" "%~dp0app.py"
if errorlevel 1 (
  echo No se pudo generar el ejecutable.
  pause
  exit /b 1
)
rmdir /s /q "%~dp0build" 2>nul
echo Listo: NightkeeperPC.exe
