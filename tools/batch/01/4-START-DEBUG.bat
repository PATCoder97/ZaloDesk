@echo off
setlocal
chcp 65001 >nul
set ZEXE=F:\Zalo\Zalo\Zalo-26.12.10\Zalo.exe
echo === Mo Zalo kem cong debug 8315 ===
start "" "%ZEXE%" --remote-debugging-port=8315 --remote-allow-origins=http://127.0.0.1:8315
echo Doi 8 giay cho app khoi dong...
timeout /t 8 /nobreak >nul
echo.
echo === Kiem tra CDP ===
curl.exe -s http://127.0.0.1:8315/json/version
echo.
echo Ra JSON co "Browser": "Chrome/..." la thang.
echo Sau do: Chrome -^> chrome://inspect -^> Configure -^> them 127.0.0.1:8315
echo.
pause
