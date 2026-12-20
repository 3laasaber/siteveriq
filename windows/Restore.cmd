@echo off
title IronEye - Restore
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" restore
pause
