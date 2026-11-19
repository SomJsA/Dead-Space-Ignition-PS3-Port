@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch-optimized.ps1" -ReleaseName optimized-play-release-shader-preview-v5-20261103
if errorlevel 1 pause
