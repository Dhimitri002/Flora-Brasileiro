@echo off
cd /d "%~dp0"
if exist venv\Scripts\python.exe (venv\Scripts\python.exe -m flora --reset-login) else (python -m flora --reset-login)
pause
