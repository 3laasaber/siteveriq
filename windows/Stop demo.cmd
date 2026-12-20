@echo off
title IronEye - Stop demo
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" demo-stop
pause
