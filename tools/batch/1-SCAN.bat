@echo off
setlocal
chcp 65001 >nul
set ZDIR=F:\Zalo\Zalo\Zalo-26.12.10\resources
set PY=python
%PY% --version >nul 2>&1
if errorlevel 1 set PY=py -3
echo === SCAN (chi doc, khong ghi gi) ===
%PY% "%~dp0ZaloFuse.py" scan -Dir "%ZDIR%"
echo.
pause
