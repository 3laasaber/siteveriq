@echo off
title IronEye - Share demo online
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" share
pause
