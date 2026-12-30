@echo off
REM Gera Instalar_Flora.exe (um unico arquivo, sem console, com o icone da Flora). Precisa de: pip install pyinstaller
cd /d "%~dp0\.."
pyinstaller --noconfirm --onefile --windowed --name Instalar_Flora --icon installer\icon.ico --paths installer --hidden-import core ^
  --add-data "flora;flora" --add-data "requirements;requirements" --add-data "docs;docs" --add-data "scripts;scripts" ^
  --add-data "desktop;desktop" --add-data "installer\icon.ico;installer" --add-data "installer\icon.png;installer" ^
  --add-data "README.md;." --add-data ".env.example;." --add-data "CHANGELOG.md;." installer\installer_gui.py
echo.
echo Pronto: dist\Instalar_Flora.exe
pause
