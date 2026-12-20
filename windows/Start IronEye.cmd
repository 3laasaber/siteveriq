@echo off
title IronEye - Start IronEye
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" start
pause
