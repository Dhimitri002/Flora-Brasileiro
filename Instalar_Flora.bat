@echo off
REM Duplo clique: abre o instalador grafico (sem terminal visivel).
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw installer\Instalar_Flora.pyw & exit /b)
where pythonw >nul 2>nul && (start "" pythonw installer\Instalar_Flora.pyw & exit /b)
echo Python nao encontrado. Instale em https://www.python.org/downloads/ (marque "Add to PATH") e rode de novo.
pause
