@echo off
title IronEye - Update IronEye
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" update
pause
