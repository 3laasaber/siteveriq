@echo off
title IronEye - Stop sharing
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ironeye.ps1" share-stop
pause
