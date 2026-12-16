@echo off
setlocal
chcp 65001 >nul
set ZDIR=F:\Zalo\Zalo\Zalo-26.12.10\resources
set PY=python
%PY% --version >nul 2>&1
if errorlevel 1 set PY=py -3

tasklist /fi "imagename eq Zalo.exe" 2>nul | find /i "Zalo.exe" >nul
if not errorlevel 1 (
  echo Zalo dang chay. Tat han Zalo truoc ^(khay he thong -^> Quit^) roi chay lai file nay.
  echo.
  pause
  exit /b 1
)

echo === FLIP FUSE (integrity=off, node-cli-inspect=on) ===
%PY% "%~dp0ZaloFuse.py" apply -Dir "%ZDIR%"
echo.
pause
