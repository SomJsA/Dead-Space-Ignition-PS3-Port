@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch-optimized.ps1" -ReleaseName optimized-play-release-video-preview-20261102
if errorlevel 1 pause
