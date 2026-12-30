@echo off
cd /d "%~dp0"
if exist venv\Scripts\pythonw.exe (start "" venv\Scripts\pythonw.exe -m flora) else (start "" pythonw -m flora)
