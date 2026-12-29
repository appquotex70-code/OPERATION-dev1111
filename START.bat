@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo ============================================
echo       OPERATION - চালু করার প্রস্তুতি
echo ============================================
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-operation.ps1"
if errorlevel 1 (
    echo.
    echo ❌ OPERATION চালু করা যায়নি। উপরের সমস্যা দেখে সমাধান করুন।
    pause
    exit /b 1
)

echo.
echo ✅ OPERATION-এর setup শেষ। Bot ও WhatsApp bridge আলাদা window-তে চলছে।
pause
endlocal
