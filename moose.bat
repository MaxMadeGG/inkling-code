@echo off
python "%~dp0moose.py" %*
if errorlevel 1 pause
