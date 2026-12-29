@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo ============================================
echo        OPERATION - বন্ধ করা হচ্ছে
echo ============================================
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop-operation.ps1"
if errorlevel 1 (
    echo.
    echo ❌ সব process বন্ধ করা যায়নি। STOP window-এর log দেখুন।
    pause
    exit /b 1
)

echo.
echo ✅ OPERATION Bot ও WhatsApp bridge বন্ধ হয়েছে।
pause
endlocal
