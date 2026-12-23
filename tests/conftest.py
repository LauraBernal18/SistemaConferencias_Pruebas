
import os
import re
from datetime import datetime
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.service import Service

ROOT = Path(__file__).resolve().parents[1]

# ChromeDriver descargado manualmente
RUTA_DRIVER = ROOT / "drivers" / "chromedriver.exe"


@pytest.fixture
def navegador():
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    # SGC_HEADLESS=1 ejecuta Chrome sin ventana (útil en servidores sin pantalla).
    if os.getenv("SGC_HEADLESS"):
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1400,2000")
        options.add_argument("--no-sandbox")

    # Selenium Manager selecciona un ChromeDriver compatible.
    driver = webdriver.Chrome(options=options)

    try:
        yield driver
    finally:
        driver.quit()

def _save_image(driver, item_name, suffix):
    match = re.search(r'hu(\d{3})', item_name, re.I)
    hu = 'HU' + match.group(1) if match else 'GENERAL'

    sprint_2 = {
        'HU002', 'HU003', 'HU004', 'HU007',
        'HU011', 'HU012', 'HU014', 'HU015'
    }

    sprint_3 = {
        'HU016', 'HU017', 'HU018', 'HU019', 'HU033'
    }

    sprint_4 = {
        'HU020', 'HU021', 'HU022', 'HU023', 'HU024', 'HU025', 'HU013'
    }

    sprint_5 = {
        'HU026', 'HU027', 'HU028', 'HU029', 'HU005'
    }

    if hu in sprint_5:
        sprint = 'Sprint_5'
    elif hu in sprint_4:
        sprint = 'Sprint_4'
    elif hu in sprint_3:
        sprint = 'Sprint_3'
    elif hu in sprint_2:
        sprint = 'Sprint_2'
    else:
        sprint = 'Sprint_1'

    folder = ROOT / 'evidencias' / sprint / hu
    folder.mkdir(parents=True, exist_ok=True)

    safe = re.sub(r'[^\w.-]+', '_', item_name)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    path = folder / f'{safe}_{suffix}_{stamp}.png'

    try:
        driver.save_screenshot(str(path))
        return str(path.relative_to(ROOT))
    except Exception:
        return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()

    if report.when == 'call' and report.failed:
        driver = item.funcargs.get('navegador')

        if driver:
            path = _save_image(driver, item.name, 'FALLO')
            if path:
                report.sections.append(('Captura de fallo', path))

    # Si el caso pasó y no guardó su propia evidencia con el fixture `evidencia`,
    # se guarda una captura de cómo quedó la pantalla al final del caso.
    elif report.when == 'call' and report.passed and not getattr(item, '_evidencia_guardada', False):
        driver = item.funcargs.get('navegador')

        if driver:
            path = _save_image(driver, item.name, 'EXITO')
            if path:
                report.sections.append(('Captura de éxito', path))


@pytest.fixture
def evidencia(navegador, request):
    def guardar(etiqueta='EXITO'):
        request.node._evidencia_guardada = True
        return _save_image(navegador, request.node.name, etiqueta)

    return guardar
