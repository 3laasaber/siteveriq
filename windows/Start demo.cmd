@echo off
title IronEye - Start demo
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" demo
pause
