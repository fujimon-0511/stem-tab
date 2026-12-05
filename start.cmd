@echo off
rem Double-click to start stem-tab (runs start.ps1)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
