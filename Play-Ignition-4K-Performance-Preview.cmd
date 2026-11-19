@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch-optimized.ps1" -ReleaseName optimized-play-release-perf4k-o3-geometry-v5-20261105 -RenderScale 3 -MaxFps 60 -WindowMode windowed -InputMode keyboard
if errorlevel 1 pause
