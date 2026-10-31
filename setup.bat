@echo off
cd /d "%~dp0"

where ollama >nul 2>nul || (
    echo Ollama is missing. Install it from https://ollama.com and run this again.
    pause
    exit /b 1
)
where python >nul 2>nul || (
    echo Python is missing. Install it from https://python.org and run this again.
    pause
    exit /b 1
)

echo Downloading Llama 3.1 (about 5 GB)...
ollama pull llama3.1:latest || goto failed

echo Installing the PDF reader...
python -m pip install --quiet "pypdf[crypto]" || goto failed

echo Creating Moose...
ollama create moose -f Modelfile || goto failed

echo.
echo Done. Double-click moose.bat to start.
pause
exit /b 0

:failed
echo Setup failed. Check the message above.
pause
exit /b 1
