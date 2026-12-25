@echo off
cd /d "%~dp0"

where python >nul 2>nul || (
    echo Python is missing. Install it from https://python.org and run this again.
    pause
    exit /b 1
)

echo Installing the PDF reader...
python -m pip install --quiet "pypdf[crypto]" || goto failed

echo.
echo Done. Inkling itself goes in %USERPROFILE%\inkling-test, see README. Type inkling-code in a terminal to start.
pause
exit /b 0

:failed
echo Setup failed. Check the message above.
pause
exit /b 1
