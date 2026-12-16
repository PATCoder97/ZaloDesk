@echo off
setlocal
chcp 65001 >nul
rem ==== SUA DUONG DAN O DAY NEU ZALO CAI CHO KHAC ====
set ZDIR=F:\Zalo\Zalo\Zalo-26.12.10
rem ====================================================
set PY=python
%PY% --version >nul 2>&1
if errorlevel 1 set PY=py -3
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo Khong tim thay Python. Cai Python 3 tu python.org ^(nho tick "Add to PATH"^).
  echo.
  pause
  exit /b 1
)
echo === SCAN (chi doc, khong ghi gi) ===
%PY% "%~dp0ZaloFuse.py" scan -Dir "%ZDIR%"
if errorlevel 1 (
  echo.
  echo Thu tu dong do lai vi tri Zalo...
  %PY% "%~dp0ZaloFuse.py" scan -Dir "auto"
)
echo.
pause
