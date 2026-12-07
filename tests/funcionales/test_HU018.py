"""HU-018: Entregar versión corregida (9 casos de aceptación).

Instalar en: tests/funcionales/test_HU018.py
Reutiliza las fixtures `navegador`, `evidencia` y los helpers existentes:
`sgc_helpers.py` y `sgc_articulos.py`.

DATOS PREPARADOS MANUALMENTE EN LA APLICACIÓN:
- prueba1, ID 2: ACEPTADO, versión 1 y versión 2 CORREGIDA existentes.
- prueba3, ID 4: ACEPTADO, SOLO versión 1; plazo de correcciones vigente
  cuando se ejecuten CP03 y CP02.
- prueba rechazo, ID 1: RECHAZADO, solo versión 1.
- prueba fuera plazo, ID 5: ACEPTADO, plazo de correcciones vencido.
- cuenta ajena: laurabernal1912@gmail.com; ruta prohibida: artículo 3.

IMPORTANTE: CP02 realiza una entrega REAL y no es repetible sin reponer los datos.
CP02 está al FINAL del archivo. No crea artículos ni evaluaciones ni avales.
CP09 solo prueba acceso al PDF corregido; nunca registra un nuevo aval.
"""

import base64
import os
import re
import time
import zlib
from datetime import datetime
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from selenium.common.exceptions import (
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from sgc_helpers import body
from sgc_articulos import cambiar_usuario, ir_a_ruta

AUTOR = os.getenv('SGC_HU018_AUTOR', 'autor@pruebas.co')
COMITE = os.getenv('SGC_HU018_COMITE', 'comite@pruebas.co')
OTRO_AUTOR = os.getenv('SGC_HU018_OTRO_AUTOR', 'laurabernal1912@gmail.com')
ID_PRUEBA1 = int(os.getenv('SGC_HU018_ID_PRUEBA1', '2'))
ID_PRUEBA3 = int(os.getenv('SGC_HU018_ID_PRUEBA3', '4'))
ID_RECHAZO = int(os.getenv('SGC_HU018_ID_RECHAZO', '1'))
ID_FUERA_PLAZO = int(os.getenv('SGC_HU018_ID_FUERA_PLAZO', '5'))
ID_AJENO = int(os.getenv('SGC_HU018_ID_AJENO', '3'))
ESPERA = 75
ROOT = Path(__file__).resolve().parents[2]
EVIDENCIAS = ROOT / 'evidencias' / 'Sprint_3' / 'HU018'
ARCHIVOS = ROOT / 'datos_prueba' / 'HU018'
FORM_CORREGIDA = 'section[aria-labelledby="titulo-carga-version"]'
HISTORIAL = 'section[aria-labelledby="titulo-historial"]'


def captura(driver, etiqueta='EXITO'):
    EVIDENCIAS.mkdir(parents=True, exist_ok=True)
    nombre = os.getenv('PYTEST_CURRENT_TEST', 'HU018').split(' ')[0].split('::')[-1]
    fecha = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    destino = EVIDENCIAS / f'{nombre}_{etiqueta}_{fecha}.png'
    driver.save_screenshot(str(destino))
    print('Evidencia:', destino.relative_to(ROOT))
    return destino


def con_evidencia(func):
    @wraps(func)
    def ejecutar(navegador, evidencia):
        try:
            return func(navegador, evidencia)
        except Exception:
            print('Falló:', func.__name__)
            try:
                print('URL:', navegador.current_url)
                print('Texto visible:', body(navegador)[:3200])
                captura(navegador, 'FALLO')
            except Exception as exc:
                print('No se pudo capturar el fallo:', exc)
            raise
    return ejecutar


def entrar(driver, correo):
    # Reutiliza exactamente el mecanismo de inicio/cambio de usuario de HU016/HU017.
    cambiar_usuario(driver, correo)
    WebDriverWait(driver, ESPERA, poll_frequency=.4).until(
        lambda d: 'Cerrar sesión' in body(d),
        'No se confirmó el inicio de sesión.'
    )
    print('Sesión iniciada:', correo)


def navegar(driver, ruta):
    # El proyecto utiliza navegación SPA; evita get() en rutas internas de Vercel.
    ir_a_ruta(driver, ruta)


def esperar(driver, condicion, mensaje, segundos=ESPERA):
    return WebDriverWait(driver, segundos, poll_frequency=.4, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException
    )).until(condicion, mensaje)


def main(driver):
    return driver.find_element(By.TAG_NAME, 'main')


def ruta(driver):
    return urlsplit(driver.current_url).path.rstrip('/')


def abrir_versiones(driver, id_articulo, titulo=None, correo=AUTOR):
    entrar(driver, correo)
    navegar(driver, '/autor/articulos')
    esperar(driver, lambda d: ruta(d) == '/autor/articulos' and bool(d.find_elements(By.TAG_NAME, 'main')),
           'No abrió Mis artículos.')
    # Ruta del botón Gestionar versiones confirmada en los HTML del autor.
    navegar(driver, f'/autor/articulos/{id_articulo}/versiones')
    esperar(driver, lambda d: ruta(d) == f'/autor/articulos/{id_articulo}/versiones'
           and ('Versiones del artículo' in main(d).text), 'No abrió Gestionar versiones.')
    if titulo:
        esperar(driver, lambda d: titulo.lower() in main(d).text.lower(),
               f'El artículo mostrado no es {titulo!r}.')
    return main(driver)


def sec_historial(driver):
    return driver.find_element(By.CSS_SELECTOR, HISTORIAL)


def filas_versiones(driver):
    return sec_historial(driver).find_elements(By.CSS_SELECTOR, 'ol > li')


def contar_versiones(driver):
    return len(filas_versiones(driver))


def afirmar_historial_unico(driver):
    seccion = sec_historial(driver)
    assert contar_versiones(driver) == 1, (
        'El artículo debía tener SOLO la versión 1 para esta prueba. '
        f'Historial actual: {seccion.text}. Reponer datos antes de repetir.'
    )
    assert 'VERSIÓN 1' in seccion.text.upper() and 'ORIGINAL' in seccion.text.upper()


def crear_pdf_minimo(destino):
    """PDF real y pequeño, sin documentos personales ni dependencias adicionales."""
    contenido = b'BT /F1 16 Tf 60 730 Td (SGC - HU018 - Version corregida de prueba) Tj ET\n'
    objetos = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Length ' + str(len(contenido)).encode() + b' >>\nstream\n' + contenido + b'endstream',
    ]
    salida = bytearray(b'%PDF-1.4\n')
    posiciones = [0]
    for i, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += f'{i} 0 obj\n'.encode() + objeto + b'\nendobj\n'
    inicio = len(salida)
    salida += f'xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n'.encode()
    for posicion in posiciones[1:]:
        salida += f'{posicion:010d} 00000 n \n'.encode()
    salida += (f'trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\n'
               f'startxref\n{inicio}\n%%EOF\n').encode()
    destino.write_bytes(salida)


def archivos_prueba():
    ARCHIVOS.mkdir(parents=True, exist_ok=True)
    pdf = ARCHIVOS / 'HU018_version_corregida_QA.pdf'
    png = ARCHIVOS / 'HU018_archivo_no_permitido.png'
    if not pdf.exists():
        crear_pdf_minimo(pdf)
    if not png.exists():
        # PNG auténtico de 1x1 píxel para comprobar rechazo por extensión/MIME.
        png.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZvpMAAAAASUVORK5CYII='
        ))
    return pdf, png


def campo_archivo(driver, viejo=False):
    identificador = 'archivo-version' if viejo else 'archivo-version-corregida'
    return driver.find_element(By.ID, identificador)


def enviar_archivo(driver, archivo, viejo=False):
    campo_archivo(driver, viejo).send_keys(str(archivo.resolve()))


def boton_envio(driver, viejo=False):
    selector = f'{FORM_CORREGIDA} button[type="submit"]'
    return driver.find_element(By.CSS_SELECTOR, selector)


def retroalimentacion(driver, id_articulo, titulo):
    entrar(driver, AUTOR)
    navegar(driver, f'/autor/articulos/{id_articulo}/retroalimentacion')
    esperar(driver, lambda d: ruta(d) == f'/autor/articulos/{id_articulo}/retroalimentacion'
           and 'Historial de versiones y comentarios' in main(d).text
           and titulo.lower() in main(d).text.lower(), 'No cargó retroalimentación.')


@con_evidencia
def test_hu018_cp01_autor_accede_carga(navegador, evidencia):
    abrir_versiones(navegador, ID_PRUEBA1, 'prueba1')
    assert 'ACEPTADO' in main(navegador).text.upper()
    seccion = navegador.find_element(By.CSS_SELECTOR, FORM_CORREGIDA)
    assert 'Entregar versión corregida' in seccion.text
    assert len(seccion.find_elements(By.ID, 'archivo-version-corregida')) == 1
    assert 'Formato PDF' in seccion.text
    captura(navegador)


@con_evidencia
def test_hu018_cp03_rechazar_formato_no_pdf(navegador, evidencia):
    abrir_versiones(navegador, ID_PRUEBA3, 'prueba3')
    afirmar_historial_unico(navegador)
    _, png = archivos_prueba()
    enviar_archivo(navegador, png)
    captura(navegador, 'ARCHIVO_INVALIDO_SELECCIONADO')
    # Algunas implementaciones rechazan al seleccionar y otras al enviar.
    # Solo se pulsa Enviar si el frontend ha permitido habilitar el botón.
    campo = campo_archivo(navegador)
    boton = boton_envio(navegador)
    if boton.is_enabled():
        boton.click()
    def rechazado(d):
        texto = main(d).text.lower()
        alertas = [a.text.lower() for a in d.find_elements(By.CSS_SELECTOR, '[role="alert"]')]
        mensaje_error = any(any(p in a for p in ('pdf', 'formato', 'archivo', 'no se pudo', 'inválid')) for a in alertas)
        if contar_versiones(d) != 1:
            return False
        if mensaje_error:
            return True
        # Archivo no admitido: input vacío y submit deshabilitado, sin versión nueva.
        input_vacio = not campo_archivo(d).get_attribute('value')
        boton_inhabilitado = not boton_envio(d).is_enabled()
        return input_vacio and boton_inhabilitado
    esperar(navegador, rechazado, 'El archivo PNG no fue rechazado o se registró una nueva versión.', 20)
    afirmar_historial_unico(navegador)
    captura(navegador, 'RECHAZADO')


@con_evidencia
def test_hu018_cp04_fuera_de_plazo(navegador, evidencia):
    abrir_versiones(navegador, ID_FUERA_PLAZO, 'prueba fuera plazo')
    afirmar_historial_unico(navegador)
    pdf, _ = archivos_prueba()
    enviar_archivo(navegador, pdf)
    assert boton_envio(navegador).is_enabled(), 'No se habilitó el botón para intentar la entrega.'
    boton_envio(navegador).click()
    esperar(navegador, lambda d: 'El plazo para entregar la versión corregida ya venció.' in main(d).text,
           'No apareció el mensaje de plazo vencido.')
    assert 'No se pudo entregar la versión corregida' in main(navegador).text
    afirmar_historial_unico(navegador)
    captura(navegador, 'PLAZO_VENCIDO')


@con_evidencia
def test_hu018_cp05_rechazado_no_entrega(navegador, evidencia):
    abrir_versiones(navegador, ID_RECHAZO, 'prueba rechazo')
    assert 'RECHAZADO' in main(navegador).text.upper()
    afirmar_historial_unico(navegador)
    pdf, _ = archivos_prueba()
    enviar_archivo(navegador, pdf, viejo=True)
    boton = boton_envio(navegador, viejo=True)
    assert boton.is_enabled(), 'No se habilitó la acción de carga del artículo rechazado.'
    boton.click()
    esperar(navegador, lambda d:
           'Solo un artículo aceptado por el comité puede entregar una versión corregida.' in main(d).text,
           'No apareció el bloqueo por artículo RECHAZADO.')
    afirmar_historial_unico(navegador)
    captura(navegador, 'ESTADO_RECHAZADO')


@con_evidencia
def test_hu018_cp06_autor_ajeno_sin_permisos(navegador, evidencia):
    entrar(navegador, OTRO_AUTOR)
    navegar(navegador, f'/autor/articulos/{ID_AJENO}/versiones')
    esperar(navegador, lambda d:
           'Este artículo no está asociado a tu cuenta.' in main(d).text,
           'No apareció la denegación de acceso para el artículo ajeno.')
    assert not navegador.find_elements(By.CSS_SELECTOR, f'{FORM_CORREGIDA} form'), (
        'La cuenta no autorizada obtuvo el formulario para entregar versiones.'
    )
    assert not navegador.find_elements(By.CSS_SELECTOR, '#archivo-version-corregida, #archivo-version'), (
        'La cuenta ajena puede ver un selector de archivos protegido.'
    )
    captura(navegador, 'ACCESO_DENEGADO')


@con_evidencia
def test_hu018_cp07_conservar_historial_versiones(navegador, evidencia):
    abrir_versiones(navegador, ID_PRUEBA1, 'prueba1')
    seccion = sec_historial(navegador)
    assert contar_versiones(navegador) == 2, f'Se esperaban dos versiones: {seccion.text}'
    textos = [li.text for li in filas_versiones(navegador)]
    assert 'VERSIÓN 2' in textos[0].upper() and 'CORREGIDA' in textos[0].upper()
    assert 'VERSIÓN ACTUAL' in textos[0].upper()
    assert 'VERSIÓN 1' in textos[1].upper() and 'ORIGINAL' in textos[1].upper()
    # Los archivos originales y corregidos deben estar identificados de forma independiente.
    for item in filas_versiones(navegador):
        assert '.pdf' in item.text.lower(), 'Falta nombre de PDF en una versión.'
    captura(navegador, 'DOS_VERSIONES')


@con_evidencia
def test_hu018_cp08_comentarios_asociados_a_original(navegador, evidencia):
    retroalimentacion(navegador, ID_PRUEBA1, 'prueba1')
    seccion = next((s for s in navegador.find_elements(By.CSS_SELECTOR, 'main section')
                    if s.find_elements(By.XPATH, './/h2[normalize-space()="Historial de versiones y comentarios"]')),
                   None)
    assert seccion is not None, 'No existe la sección de historial de comentarios.'
    items = seccion.find_elements(By.CSS_SELECTOR, 'ol > li')
    assert len(items) == 2, 'No se muestran ambas versiones en la retroalimentación.'
    v1, v2 = items
    assert 'Versión 1 · ORIGINAL' in v1.text
    assert 'Versión 2 · CORREGIDA' in v2.text
    evaluaciones = v1.find_elements(By.TAG_NAME, 'article')
    assert len(evaluaciones) == 3, 'La versión original debe conservar sus tres evaluaciones.'
    for numero, ev in enumerate(evaluaciones, 1):
        for dato in (f'Evaluación {numero}', 'ACEPTAR', 'Comentarios', 'Calificaciones',
                     'Originalidad', 'Rigor metodológico', 'Claridad y organización', 'Relevancia'):
            assert dato in ev.text, f'Falta {dato!r} en la evaluación {numero} de v1.'
    assert len(v2.find_elements(By.TAG_NAME, 'article')) == 0, (
        'Las evaluaciones originales se atribuyeron erróneamente a la versión corregida.'
    )
    assert 'Esta versión todavía no tiene evaluaciones registradas.' in v2.text
    captura(navegador, 'EVALUACIONES_ASOCIADAS_V1')


@con_evidencia
def test_hu018_cp09_evaluador_abre_pdf_corregido(navegador, evidencia):
    entrar(navegador, COMITE)
    navegar(navegador, '/comite/evaluaciones')
    esperar(navegador, lambda d: 'prueba1' in main(d).text.lower(),
           'No se encontró prueba1 en Mis evaluaciones.')
    # Preferir la fila de prueba1, sin depender del orden de las asignaciones.
    fila = next((f for f in navegador.find_elements(By.CSS_SELECTOR, 'table tbody tr')
                 if 'prueba1' in f.text.lower()), None)
    assert fila is not None, 'No se encontró la fila de prueba1 en la tabla.'
    enlace = next((x for x in fila.find_elements(By.CSS_SELECTOR, 'a,button')
                   if 'ver artículo' in x.text.lower()), None)
    assert enlace is not None, f'No apareció Ver artículo en prueba1: {fila.text}'
    enlace.click()
    esperar(navegador, lambda d: 'Versión a evaluar' in main(d).text
           and 'v2 · corregida' in main(d).text.lower(),
           'La ficha del evaluador no presenta la versión corregida.')
    texto = main(navegador).text
    assert 'Abrir PDF en otra pestaña' in texto
    assert '.pdf' in texto.lower()
    captura(navegador, 'VERSION_2_VISIBLE')
    boton = WebDriverWait(navegador, ESPERA).until(EC.element_to_be_clickable((
        By.XPATH, '//button[normalize-space()="Abrir PDF en otra pestaña"]'
    )))
    handles_antes = set(navegador.window_handles)
    url_antes = navegador.current_url
    boton.click()

    def pdf_abierto(d):
        nuevas = set(d.window_handles) - handles_antes
        if nuevas:
            d.switch_to.window(next(iter(nuevas)))
            url = d.current_url
            # PDF de Chrome puede mostrar URL HTTP(S), blob o visor chrome-extension.
            if url != 'about:blank' and url != url_antes and (
                url.startswith(('http://', 'https://', 'blob:', 'chrome-extension:'))
            ):
                return url
        return False

    try:
        url_pdf = esperar(navegador, pdf_abierto,
                         'No se abrió la pestaña del PDF de la versión 2.', 35)
        print('CP09: PDF corregido abierto en:', url_pdf)
        captura(navegador, 'PDF_CORREGIDO_ABIERTO')
    finally:
        nuevas = set(navegador.window_handles) - handles_antes
        if nuevas:
            navegador.switch_to.window(next(iter(nuevas)))
            navegador.close()
            navegador.switch_to.window(next(iter(handles_antes)))


@con_evidencia
def test_hu018_cp02_entregar_pdf_valido(navegador, evidencia):
    """ÚLTIMA prueba: modifica el backend. Repetir solo con datos restaurados."""
    abrir_versiones(navegador, ID_PRUEBA3, 'prueba3')
    afirmar_historial_unico(navegador)
    pdf, _ = archivos_prueba()
    assert pdf.stat().st_size < 10 * 1024 * 1024 and pdf.read_bytes().startswith(b'%PDF-')
    enviar_archivo(navegador, pdf)
    esperar(navegador, lambda d: pdf.name in main(d).text and boton_envio(d).is_enabled(),
           'El PDF no quedó seleccionado o el botón de entrega no se habilitó.')
    captura(navegador, 'ANTES_ENTREGA_REAL')
    print('CP02: ENTREGANDO nueva versión al artículo prueba3 (ID 4).')
    boton_envio(navegador).click()

    def exito(d):
        texto = main(d).text.lower()
        correcto = 'versión corregida' in texto and (
            'entregada' in texto or 'entregado' in texto or 'éxito' in texto or 'exitosa' in texto
        )
        return correcto and contar_versiones(d) == 2

    esperar(navegador, exito,
           'No se confirmó la entrega exitosa y la aparición de la versión 2.', 60)
    historial = sec_historial(navegador).text
    assert 'VERSIÓN 2' in historial.upper() and 'CORREGIDA' in historial.upper()
    assert 'VERSIÓN 1' in historial.upper() and 'ORIGINAL' in historial.upper()
    captura(navegador, 'VERSION_CORREGIDA_ENTREGADA')
    print('CP02: entrega realizada correctamente; NO repetir sin restablecer los datos.')
