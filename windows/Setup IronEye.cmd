@echo off
title IronEye - Setup IronEye
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" setup
pause
