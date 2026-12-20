@echo off
title IronEye - Export to new computer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" export
pause
