@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-launcher.ps1" -Ensure
if errorlevel 1 exit /b 1
start "" "%~dp0artifacts\launcher\IgnitionLauncher.exe" --root "%~dp0."
