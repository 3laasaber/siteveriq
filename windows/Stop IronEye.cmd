@echo off
title IronEye - Stop IronEye
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" stop
pause
