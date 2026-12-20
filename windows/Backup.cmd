@echo off
title IronEye - Backup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" backup
pause
