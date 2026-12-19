@echo off
REM Pruebas funcionales de Samuel - Sprint 4: HU-023 (Editar agenda) y HU-013 (Deshabilitar articulo).
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PY=venv\Scripts\python.exe"
) else (
    set "PY=python"
)
if not exist reportes mkdir reportes
%PY% -m pytest tests/funcionales/test_HU023.py tests/funcionales/test_HU013.py -v --html=reportes\sprint4_hu023_hu013.html --self-contained-html
pause
