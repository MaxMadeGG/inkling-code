@echo off
python "%~dp0inkling_chat.py" %*
if errorlevel 1 pause
