@echo off
python "%~dp0inkling_code.py" %*
if errorlevel 1 pause
