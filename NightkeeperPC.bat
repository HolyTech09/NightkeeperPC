@echo off
rem Abre NightkeeperPC. Usa NightkeeperPC.exe si existe; si no, el codigo en Python.
rem Windows pedira permiso de administrador (hace falta para limpiar, drivers y perfiles).
cd /d "%~dp0"
if exist "%~dp0NightkeeperPC.exe" (
  start "" "%~dp0NightkeeperPC.exe"
) else (
  start "" pythonw "%~dp0app.py"
)
