@echo off
setlocal
title IronEye
chcp 65001 >nul
if /i "%~1"=="/remove" goto remove
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONSAFEPATH=1"
set "DATA=keep"
if /i "%~1"=="/keep" goto go
if /i "%~1"=="/delete" set "DATA=delete"
if /i "%~1"=="/delete" goto go
echo This removes IronEye from this computer.
echo سيُزال IronEye من هذا الكمبيوتر.
echo.
echo Your scans, pictures and reports are kept, unless you type DELETE now. Enter keeps them. Close this window to change nothing.
echo تبقى فحوصاتك وصورك وتقاريرك، إلا إذا كتبت DELETE الآن. مفتاح Enter يبقيها. أغلق هذه النافذة حتى لا يتغير شيء.
set "ANSWER="
set /p "ANSWER=> "
if "%ANSWER%"=="DELETE" set "DATA=delete"

:go
"%~dp0app\python\python.exe" -m siteveriq.local stop
if "%DATA%"=="delete" "%~dp0app\python\python.exe" -m siteveriq.local forget --yes
rem A program cannot delete itself, so a copy of this file does the rest.
set "COPY=%TEMP%\ironeye-uninstall-%RANDOM%%RANDOM%.cmd"
copy /y "%~f0" "%COPY%" >nul
cd /d "%TEMP%"
start "IronEye" /min cmd /c ""%COPY%" /remove "%~dp0.""
exit /b 0

:remove
set "PLACE=%~f2"
if not exist "%PLACE%\app\manifest.json" exit /b 1
ping -n 3 127.0.0.1 >nul
rmdir /s /q "%PLACE%\app"
rem Only the files of IronEye, in case something else was put into this folder. The folder goes when it is empty.
del /q "%PLACE%\Start IronEye.cmd" "%PLACE%\Stop IronEye.cmd" "%PLACE%\Uninstall IronEye.cmd" "%PLACE%\START HERE.txt" "%PLACE%\ابدأ من هنا.txt"
rmdir "%PLACE%"
(goto) 2>nul & del /q "%~f0"
