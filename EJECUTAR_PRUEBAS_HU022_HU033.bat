@echo off
REM HU-022 (Generar agenda) y HU-033 (Recordatorios a evaluadores) - Sprint 4 y 3.
REM HU-033 necesita la clave del backend de pruebas: set SGC_RECORDATORIOS_TOKEN=la_clave
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PY=venv\Scripts\python.exe"
) else (
    set "PY=python"
)
if not exist reportes mkdir reportes
%PY% -m pytest tests/funcionales/test_HU022.py tests/funcionales/test_HU033.py -v --html=reportes\sprint4_hu022_hu033.html --self-contained-html
pause
