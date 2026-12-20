@echo off
title IronEye - Reset demo
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" demo-reset
pause
