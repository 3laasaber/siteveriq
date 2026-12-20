@echo off
title IronEye - AI model
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" model
pause
