@echo off
cd /d "%~dp0"

where python >nul 2>nul || (
    echo Python is missing. Install it from https://python.org and run this again.
    pause
    exit /b 1
)

echo Installing the PDF reader and the app window...
python -m pip install --quiet "pypdf[crypto]" pywebview || goto failed

echo.
echo Done. Inkling itself goes in %USERPROFILE%\inkling-test, see README. Double-click mino.bat to start.
pause
exit /b 0

:failed
echo Setup failed. Check the message above.
pause
exit /b 1
