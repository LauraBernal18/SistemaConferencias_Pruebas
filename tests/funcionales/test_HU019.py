"""HU-019 - Dar aval para presentación. Ejecutar sobre datos QA preparados."""
import os
from urllib.parse import urlsplit

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException

from sgc_helpers import body
from sgc_articulos import cambiar_usuario, ir_a_ruta

COMITE = os.getenv('SGC_COMITE', 'comite@pruebas.co')
COMITE2 = os.getenv('SGC_COMITE2', 'comite2@pruebas.co')
COMITE3 = os.getenv('SGC_COMITE3', 'comite3@pruebas.co')
COMITE4 = os.getenv('SGC_COMITE4', 'comite4@pruebas.co')
ART1, ART2, ART3, ART5 = 1, 2, 3, 5
ESPERA = 75


def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException
    )).until(condicion, mensaje)


def entrar(driver, usuario):
    cambiar_usuario(driver, usuario)
    esperar(driver, lambda d: 'Cerrar sesión' in body(d))


def navegar(driver, ruta):
    ir_a_ruta(driver, ruta)
    esperar(driver, lambda d: urlsplit(d.current_url).path == ruta)


def seccion(driver, titulo):
    return driver.find_element(By.XPATH,
        f"//h2[normalize-space(.)='{titulo}']/ancestor::section[1]")


def boton(contenedor, texto):
    return contenedor.find_element(By.XPATH,
        f".//button[normalize-space(.)='{texto}']")


def abrir_detalle(driver, articulo):
    navegar(driver, '/comite/evaluaciones')
    navegar(driver, f'/comite/evaluaciones/{articulo}')


def abrir_resumen(driver, articulo):
    navegar(driver, f'/comite/articulos/{articulo}/avales')
    esperar(driver, lambda d: d.find_element(By.CSS_SELECTOR, 'main h1').text == 'Consulta de avales')
    esperar(driver, lambda d: seccion(d, 'Resumen de avales').is_displayed())
    esperar(driver, lambda d: d.find_element(By.CSS_SELECTOR, 'main').text.splitlines().count(f'art{articulo}') > 0)


def contador(driver, etiqueta):
    return int(seccion(driver, 'Resumen de avales').find_element(By.XPATH,
        f".//p[normalize-space(.)='{etiqueta}']/following-sibling::p[1]").text)


def resumen(driver):
    general = seccion(driver, 'Resultado general')
    return (contador(driver, 'Favorables'), contador(driver, 'No favorables'),
            contador(driver, 'Pendientes'), contador(driver, 'Mínimo requerido'),
            general.find_element(By.TAG_NAME, 'span').text.strip(),
            general.find_element(By.TAG_NAME, 'p').text.strip())


def afirmar_resumen(driver, favorables, no_favorables, pendientes, resultado, estado):
    esperado = (favorables, no_favorables, pendientes, 2, resultado,
                f'Estado actual del artículo: {estado}')
    esperar(driver, lambda d: resumen(d) == esperado,
            f'No se obtuvo el resumen esperado: {esperado}')
    assert 'Total de evaluadores originales: 3' in seccion(driver, 'Resumen de avales').text


def filas(driver):
    tabla = seccion(driver, 'Avales de los evaluadores originales')
    return [[c.text.strip() for c in f.find_elements(By.TAG_NAME, 'td')]
            for f in tabla.find_elements(By.CSS_SELECTOR, 'tbody tr')]


def afirmar_evaluadores(driver):
    datos = filas(driver)
    assert len(datos) == 3, datos
    assert {f[1].lower() for f in datos} == {COMITE.lower(), COMITE2.lower(), COMITE3.lower()}


def afirmar_fila(driver, correo, estado, decision, comentario=None):
    coincidencias = [f for f in filas(driver) if f[1].lower() == correo.lower()]
    assert len(coincidencias) == 1, coincidencias
    f = coincidencias[0]
    assert f[2] == estado, f
    assert f[3] == decision, f
    if estado == 'AVALÓ':
        assert f[4] not in ('', '—', '-'), f
    if comentario is not None:
        assert f[5] == comentario, f


def formulario(driver, articulo):
    abrir_detalle(driver, articulo)
    esperar(driver, lambda d: d.find_element(By.CSS_SELECTOR, 'main h1').text == f'art{articulo}')
    esperar(driver, lambda d: 'v2 · corregida' in seccion(d, 'Versión corregida').text)
    esperar(driver, lambda d: d.find_element(By.ID, 'decision-aval').is_displayed())
    return seccion(driver, 'Aval para presentación')


def registrar(driver, evidencia, comentario):
    Select(driver.find_element(By.ID, 'decision-aval')).select_by_value('FAVORABLE')
    campo = driver.find_element(By.ID, 'comentarios-aval')
    campo.clear()
    campo.send_keys(comentario)
    esperar(driver, lambda d: boton(seccion(d, 'Aval para presentación'), 'Registrar aval').is_enabled())
    evidencia('ANTES_REGISTRO')
    boton(seccion(driver, 'Aval para presentación'), 'Registrar aval').click()
    # Esperar un cambio observable del formulario antes de abandonar la vista.
    # Si la interfaz no cambia, detenerse para revisar el registro manualmente.
    esperar(driver, lambda d: not d.find_elements(By.ID, 'decision-aval') or
            not d.find_element(By.ID, 'decision-aval').is_enabled() or
            not any(b.is_enabled() for b in d.find_elements(By.XPATH,
                "//button[normalize-space(.)='Registrar aval']")),
            'No se observó cambio del formulario tras registrar el aval; revisar antes de repetir.')
    evidencia('DESPUES_REGISTRO')


def test_HU019_CP01_consultar_version_corregida(navegador, evidencia):
    d = navegador
    entrar(d, COMITE)
    formulario(d, ART1)
    corregida = seccion(d, 'Versión corregida')
    assert 'Articulo de prueba cor.pdf' in corregida.text
    evidencia('VERSION_CORREGIDA')
    inicial = set(d.window_handles)
    original = d.current_window_handle
    boton(corregida, 'Consultar versión corregida').click()
    # Supuesto pendiente de confirmar: la consulta abre una pestaña nueva.
    esperar(d, lambda x: len(set(x.window_handles) - inicial) > 0,
            'La consulta no abrió otra pestaña; comprobar si usa visor o descarga.')
    nueva = next(iter(set(d.window_handles) - inicial))
    try:
        d.switch_to.window(nueva)
        esperar(d, lambda x: x.current_url not in ('', 'about:blank'))
        evidencia('CONSULTA_PDF')
    finally:
        d.close()
        d.switch_to.window(original)


def test_HU019_CP02_primer_aval_favorable(navegador, evidencia):
    d = navegador
    entrar(d, COMITE)
    abrir_resumen(d, ART1)
    afirmar_resumen(d, 0, 0, 3, 'EN_PROCESO', 'ACEPTADO')
    afirmar_evaluadores(d)
    afirmar_fila(d, COMITE, 'PENDIENTE', '—')
    evidencia('ESTADO_INICIAL')
    formulario(d, ART1)
    comentario = 'HU019 CP02 - Primer aval favorable'
    registrar(d, evidencia, comentario)
    abrir_resumen(d, ART1)
    afirmar_resumen(d, 1, 0, 2, 'EN_PROCESO', 'ACEPTADO')
    afirmar_fila(d, COMITE, 'AVALÓ', 'FAVORABLE', comentario)
    evidencia('EXITO')


def test_HU019_CP03_segundo_aval_favorable(navegador, evidencia):
    d = navegador
    entrar(d, COMITE2)
    abrir_resumen(d, ART1)
    afirmar_resumen(d, 1, 0, 2, 'EN_PROCESO', 'ACEPTADO')
    afirmar_fila(d, COMITE2, 'PENDIENTE', '—')
    evidencia('ESTADO_INICIAL')
    formulario(d, ART1)
    comentario = 'HU019 CP03 - Segundo aval favorable'
    registrar(d, evidencia, comentario)
    abrir_resumen(d, ART1)
    afirmar_resumen(d, 2, 0, 1, 'CON_AVAL_PARA_PRESENTACION', 'CON AVAL PARA PRESENTACIÓN')
    afirmar_evaluadores(d)
    afirmar_fila(d, COMITE, 'AVALÓ', 'FAVORABLE')
    afirmar_fila(d, COMITE2, 'AVALÓ', 'FAVORABLE', comentario)
    afirmar_fila(d, COMITE3, 'PENDIENTE', '—')
    evidencia('EXITO')


def test_HU019_CP04_avales_insuficientes(navegador, evidencia):
    d = navegador
    entrar(d, COMITE)
    abrir_resumen(d, ART2)
    afirmar_resumen(d, 1, 2, 0, 'SIN_AVALES_SUFICIENTES', 'ACEPTADO')
    afirmar_evaluadores(d)
    afirmar_fila(d, COMITE, 'AVALÓ', 'FAVORABLE')
    afirmar_fila(d, COMITE2, 'AVALÓ', 'NO_FAVORABLE')
    afirmar_fila(d, COMITE3, 'AVALÓ', 'NO_FAVORABLE')
    evidencia('EXITO_ESTADO_SIN_AVAL')
    # CA-136A parcial: no se verifica aquí la ausencia de una nueva corrección.


def test_HU019_CP05_evaluador_no_asignado(navegador, evidencia):
    d = navegador
    entrar(d, COMITE4)
    abrir_detalle(d, ART1)
    esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, 'main h1').text == 'No tienes este artículo asignado')
    assert 'Solo puedes consultar los artículos que te asignaron.' in body(d)
    assert not d.find_elements(By.ID, 'decision-aval')
    assert not d.find_elements(By.XPATH, "//button[normalize-space(.)='Registrar aval']")
    evidencia('EXITO')


def test_HU019_CP06_plazo_cerrado(navegador, evidencia):
    d = navegador
    entrar(d, COMITE)
    abrir_detalle(d, ART5)
    esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, 'main h1').text == 'art5')
    assert 'Conferencia de Pruebas QA - 2027' in body(d)
    esperar(d, lambda x: 'El plazo para registrar avales está cerrado.' in seccion(x, 'Aval para presentación').text)
    assert not d.find_elements(By.ID, 'decision-aval')
    assert not d.find_elements(By.XPATH, "//button[normalize-space(.)='Registrar aval']")
    evidencia('EXITO')


def test_HU019_CP07_consulta_resultado_comite(navegador, evidencia):
    d = navegador
    entrar(d, COMITE)
    abrir_resumen(d, ART3)
    afirmar_resumen(d, 2, 0, 1, 'CON_AVAL_PARA_PRESENTACION', 'CON AVAL PARA PRESENTACIÓN')
    afirmar_evaluadores(d)
    afirmar_fila(d, COMITE, 'PENDIENTE', '—')
    afirmar_fila(d, COMITE2, 'AVALÓ', 'FAVORABLE')
    afirmar_fila(d, COMITE3, 'AVALÓ', 'FAVORABLE')
    evidencia('EXITO')
