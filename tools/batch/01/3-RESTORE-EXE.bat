@echo off
setlocal
chcp 65001 >nul
set ZDIR=F:\Zalo\Zalo\Zalo-26.12.10
set PY=python
%PY% --version >nul 2>&1
if errorlevel 1 set PY=py -3
echo === RESTORE Zalo.exe tu Zalo.exe.orig ===
%PY% "%~dp0ZaloFuse.py" restore -Dir "%ZDIR%"
if errorlevel 1 %PY% "%~dp0ZaloFuse.py" restore -Dir "auto"
echo.
pause
