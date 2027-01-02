@echo off
setlocal
title IronEye
chcp 65001 >nul
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONSAFEPATH=1"
"%~dp0app\python\python.exe" -m siteveriq.local stop
if not defined IRONEYE_QUIET pause
