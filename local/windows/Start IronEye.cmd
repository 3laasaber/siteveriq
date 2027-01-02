@echo off
setlocal
title IronEye
chcp 65001 >nul
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONSAFEPATH=1"
if not exist "%~dp0app\python\python.exe" goto missing
"%~dp0app\python\python.exe" -m siteveriq.local open
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" if not defined IRONEYE_QUIET pause
exit /b %RESULT%

:missing
echo Right-click the downloaded zip file, choose "Extract All", then start IronEye from the extracted folder.
echo اضغط كليك يمين على الملف المضغوط واختر "استخراج الكل"، ثم شغّل IronEye من المجلد الجديد.
if not defined IRONEYE_QUIET pause
exit /b 1
