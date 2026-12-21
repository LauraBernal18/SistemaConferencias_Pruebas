@echo off
REM Pruebas funcionales de Samuel: HU-024 (Consultar agenda general) y HU-025 (Agenda desde el detalle del articulo),
REM HU-028 (Indicadores de articulos, SDGC-368) y HU-029 (Indicadores del proceso de revision, SDGC-373).
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PY=venv\Scripts\python.exe"
) else (
    set "PY=python"
)
if not exist reportes mkdir reportes
%PY% -m pytest tests/funcionales/test_HU024.py tests/funcionales/test_HU025.py tests/funcionales/test_HU028.py tests/funcionales/test_HU029.py -v --html=reportes\pruebas_hu024_hu025_hu028_hu029.html --self-contained-html
pause
