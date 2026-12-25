@echo off
python "%~dp0mino.py" %*
if errorlevel 1 pause
