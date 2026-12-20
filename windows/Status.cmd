@echo off
title IronEye - Status
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" status
pause
