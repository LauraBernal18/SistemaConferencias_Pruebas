import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from sgc_articulos import ir_a_ruta
from sgc_helpers import login

AUTOR = os.getenv('SGC_AUTOR_HU020', 'autor@pruebas.co')
COAUTOR = os.getenv('SGC_COAUTOR_HU020', 'autor1@pruebas.co')
FINAL = 'version-final'
CESION = 'cesion-firmada'
SECCION = 'section[aria-labelledby="titulo-entrega-final"]'
HISTORIAL = 'section[aria-labelledby="titulo-historial"]'
SIN_ENTREGA = 'Aún no hay entregas finales registradas.'


def esperar(d, condicion):
    return WebDriverWait(d, 75, ignored_exceptions=(NoSuchElementException, StaleElementReferenceException)).until(condicion)


def entrar(d, cuenta=AUTOR):
    login(d, cuenta)
    esperar(d, lambda x: "Cerrar sesión" in x.find_element(By.TAG_NAME, "body").text)


def abrir(d, articulo):
    if urlsplit(d.current_url).path != '/autor/articulos':
        ir_a_ruta(d, '/autor/articulos')
    esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, f'a[aria-label="Gestionar versiones de prueba{articulo}"]')).click()
    esperar(d, lambda x: urlsplit(x.current_url).path == f'/autor/articulos/{articulo}/versiones')
    esperar(d, lambda x: x.find_element(By.XPATH, f'//h2[normalize-space(.)="prueba{articulo}"]'))
    if articulo in (1, 3):
        esperar(d, lambda x: x.find_element(By.ID, FINAL))
        esperar(d, lambda x: x.find_element(By.ID, CESION))


def seccion(d):
    return esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, SECCION))


def campo(d, nombre):
    return esperar(d, lambda x: x.find_element(By.ID, nombre))


def enviar(d):
    return esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, SECCION + ' button[type="submit"]'))


def historial(d):
    return [e.text for e in esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, HISTORIAL)).find_elements(By.CSS_SELECTOR, 'ol > li')]


def sin_entrega(d):
    assert SIN_ENTREGA in seccion(d).text


def habilitado(d):
    assert campo(d, FINAL).is_enabled() and campo(d, CESION).is_enabled()
    assert enviar(d).is_enabled()
    sin_entrega(d)


def cargar(d, nombre, archivo):
    campo(d, nombre).send_keys(str(archivo.resolve()))
    assert d.execute_script('return arguments[0].files[0]?.name', campo(d, nombre)) == archivo.name


def error(d, nombre):
    return esperar(d, lambda x: x.find_element(By.ID, nombre + '-error').text.strip())


def pdf_prueba(path, texto):
    # Minimal valid PDF, with no external dependency.
    stream = f'BT /F1 12 Tf 50 750 Td ({texto}) Tj ET'.encode('ascii')
    objetos = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
    data = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for i, obj in enumerate(objetos, 1):
        offsets.append(len(data))
        data.extend(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
    xref = len(data)
    data.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets[1:]:
        data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    path.write_bytes(data)
    return path


@pytest.fixture
def archivos(tmp_path):
    final = pdf_prueba(tmp_path / 'HU020_version_final.pdf', 'Documento final de prueba QA')
    derechos = pdf_prueba(tmp_path / 'HU020_derechos_prueba.pdf', 'Simulacion QA - no es una cesion firmada real')
    invalido = tmp_path / 'HU020_archivo_invalido.txt'
    invalido.write_text('Archivo de prueba no PDF', encoding='utf-8')
    return final, derechos, invalido


def test_HU020_CP01_acceso_y_formato(navegador, evidencia):
    d = navegador
    entrar(d)
    abrir(d, 1)
    habilitado(d)
    assert 'CON AVAL PARA PRESENTACIÓN' in d.find_element(By.TAG_NAME, 'main').text
    evidencia('FORMULARIO')
    original = d.current_window_handle
    antes = set(d.window_handles)
    seccion(d).find_element(By.XPATH, './/button[normalize-space(.)="Descargar formato"]').click()
    try:
        nueva = esperar(d, lambda x: next(iter(set(x.window_handles) - antes), None))
        d.switch_to.window(nueva)
        esperar(d, lambda x: x.current_url not in ('', 'about:blank'))
        evidencia('FORMATO_PDF')
    finally:
        for handle in set(d.window_handles) - antes:
            d.switch_to.window(handle)
            d.close()
        d.switch_to.window(original)


def test_HU020_CP03_documentos_obligatorios(navegador, evidencia, archivos):
    d = navegador
    final, derechos, _ = archivos
    entrar(d)
    abrir(d, 1)
    habilitado(d)
    enviar(d).click()
    assert error(d, FINAL) == 'Adjunta el PDF de la versión final del artículo.'
    assert error(d, CESION) == 'Adjunta el formato de derechos firmado.'
    sin_entrega(d)
    evidencia('AMBOS_FALTANTES')
    for presente, archivo, faltante, mensaje in [(FINAL, final, CESION, 'Adjunta el formato de derechos firmado.'), (CESION, derechos, FINAL, 'Adjunta el PDF de la versión final del artículo.')]:
        abrir(d, 1)
        cargar(d, presente, archivo)
        enviar(d).click()
        assert error(d, faltante) == mensaje
        assert campo(d, faltante).get_attribute('aria-invalid') == 'true'
        sin_entrega(d)
        evidencia('FALTA_' + faltante)


def test_HU020_CP04_formatos_invalidos(navegador, evidencia, archivos):
    d = navegador
    final, derechos, invalido = archivos
    entrar(d)
    for incorrecto, correcto, valido in [(FINAL, CESION, derechos), (CESION, FINAL, final)]:
        abrir(d, 1)
        habilitado(d)
        cargar(d, correcto, valido)
        # send_keys bypasses the native file chooser filter, not app validation.
        campo(d, incorrecto).send_keys(str(invalido))
        if enviar(d).is_enabled() and campo(d, incorrecto).get_attribute('aria-invalid') != 'true':
            enviar(d).click()
        mensaje = error(d, incorrecto)
        assert 'pdf' in mensaje.lower() or 'formato' in mensaje.lower(), mensaje
        assert campo(d, incorrecto).get_attribute('aria-invalid') == 'true'
        sin_entrega(d)
        evidencia('FORMATO_INVALIDO_' + incorrecto)


def test_HU020_CP05_estado_no_habilitado(navegador, evidencia):
    d = navegador
    entrar(d)
    abrir(d, 2)
    esperar(d, lambda x: x.find_element(By.ID, 'titulo-carga-version'))
    assert d.find_element(By.ID, 'titulo-carga-version').text == 'Entregar versión corregida'
    assert 'ACEPTADO' in d.find_element(By.TAG_NAME, 'main').text.upper().splitlines()
    assert not d.find_elements(By.CSS_SELECTOR, SECCION)
    assert not d.find_elements(By.ID, FINAL)
    assert not d.find_elements(By.ID, CESION)
    evidencia('EXITO')


def test_HU020_CP06_plazo_cerrado(navegador, evidencia):
    d = navegador
    entrar(d)
    abrir(d, 3)
    aviso = esperar(d, lambda x: seccion(x).find_element(By.CSS_SELECTOR, 'p[role="status"]')).text
    assert 'El plazo de entrega final ya finalizó' in aviso
    assert 'CON AVAL PARA PRESENTACIÓN' in d.find_element(By.TAG_NAME, 'main').text
    assert not campo(d, FINAL).is_enabled()
    assert not campo(d, CESION).is_enabled()
    assert not enviar(d).is_enabled()
    sin_entrega(d)
    evidencia('EXITO')


def test_HU020_CP07_coautor_sin_permiso(navegador, evidencia):
    d = navegador
    entrar(d, COAUTOR)
    ir_a_ruta(d, '/autor/articulos/1/versiones')
    alerta = esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, 'section[role="alert"]'))
    assert 'Este artículo no está asociado a tu cuenta.' in alerta.text
    assert not d.find_elements(By.ID, FINAL)
    assert not d.find_elements(By.ID, CESION)
    assert not d.find_elements(By.CSS_SELECTOR, SECCION)
    evidencia('EXITO')


def test_HU020_CP02_entrega_exitosa(navegador, evidencia, archivos):
    d = navegador
    final, derechos, _ = archivos
    entrar(d)
    abrir(d, 1)
    habilitado(d)
    anteriores = historial(d)
    assert len(anteriores) == 2
    assert any('versión 1' in v.casefold() and 'original' in v.casefold() for v in anteriores)
    assert any('versión 2' in v.casefold() and 'corregida' in v.casefold() for v in anteriores)
    cargar(d, FINAL, final)
    cargar(d, CESION, derechos)
    evidencia('ANTES_ENTREGA')
    enviar(d).click()
    # Post-submit HTML was not supplied: require positive evidence, not just a click.
    esperar(d, lambda x: SIN_ENTREGA not in seccion(x).text and final.name in x.find_element(By.TAG_NAME, 'main').text and derechos.name in seccion(x).text)
    evidencia('DESPUES_ENTREGA')
    abrir(d, 1)
    esperar(d, lambda x: final.name in x.find_element(By.TAG_NAME, 'main').text and derechos.name in seccion(x).text)
    sin = seccion(d).text
    assert SIN_ENTREGA not in sin
    posteriores = historial(d)
    for version in anteriores:
        # The previous current version can lose its current badge.
        lineas = [line.strip() for line in version.casefold().replace('versión actual', '').splitlines() if line.strip()]
        assert any(all(line in nueva.casefold() for line in lineas) for nueva in posteriores), f'Version anterior no conservada: {version}'
    evidencia('EXITO_PERSISTENCIA')
