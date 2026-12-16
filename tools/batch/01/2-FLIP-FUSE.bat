@echo off
setlocal
chcp 65001 >nul
set ZDIR=F:\Zalo\Zalo\Zalo-26.12.10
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
if errorlevel 1 (
  echo Flip fuse that bai. Dung lai.
  pause
  exit /b 1
)
echo === PATCH ASAR DE MO DEVTOOLS ===
%PY% "%~dp0ZaloFuse.py" patch-devtools -Dir "%ZDIR%"
if errorlevel 1 (
  echo Patch DevTools that bai.
  pause
  exit /b 1
)
echo.
pause
