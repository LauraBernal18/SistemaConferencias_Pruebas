"""HU-033 - Recordar a los evaluadores la fecha límite.

Como evaluador asignado a un artículo, quiero recibir un recordatorio antes de la fecha límite de
evaluación cuando aún tenga una evaluación pendiente, para entregarla dentro del plazo.

HU-033 no tiene pantalla propia: los recordatorios los envía un proceso programado (cron) que llama
a POST /api/recordatorios/ejecutar/ con la clave RECORDATORIOS_TOKEN. Por eso:
- CP01 se verifica con Selenium en la pantalla del evaluador («Artículos por evaluar»).
- CP02 a CP06 ejecutan el proceso igual que el cron y revisan su resumen
  {revisadas, enviados, fallidos, lejanos, repetidos}.
- CP03 revisa el contenido de los correos: automático en local (SGC_CORREOS_DIR) y en el entorno
  de pruebas se revisa en el buzón de los evaluadores.

El resumen cuenta todas las conferencias del entorno, así que cada caso compara dos ejecuciones
seguidas (segundos de diferencia): lo único que cambia entre ellas es lo que hace la prueba.

Variables de entorno:
  SGC_RECORDATORIOS_TOKEN  la clave RECORDATORIOS_TOKEN del backend (obligatoria; sin ella se omite)
  SGC_CORREOS_DIR          carpeta de correos del backend local (EMAIL_BACKEND filebased), opcional

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos artículos, cada uno
asignado a los tres evaluadores, que aceptan la asignación. Política del backend (SDGC-383):
se recuerda cuando faltan 2 días o menos, sin repetir antes de 24 horas.
Matriz: HU-033 - DISEÑO DE PRUEBA (MT - HU033).
"""
import os
from datetime import timedelta, timezone
from email import message_from_string
from email.header import decode_header, make_header
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from sgc_articulos import cambiar_usuario, ir_a_ruta
from sgc_flujo import (
    EVALUADORES, abrir_etapa, ahora, asegurar_evaluadores, asignar_y_aceptar,
    cambiar_fin_evaluacion, crear_articulo, crear_conferencia, ejecutar_recordatorios, id_corto,
    registrar_evaluacion,
)
from sgc_helpers import body

CLAVE = os.getenv('SGC_RECORDATORIOS_TOKEN', '')
CORREOS_DIR = os.getenv('SGC_CORREOS_DIR', '')
ESPERA = 90
LINEA = 'Ciencia de datos'
TOTAL = 6  # 2 artículos x 3 evaluadores

pytestmark = pytest.mark.skipif(
    not CLAVE, reason='Falta SGC_RECORDATORIOS_TOKEN (la clave RECORDATORIOS_TOKEN del backend).')


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def escenario():
    clave = id_corto()
    conf = crear_conferencia('Recordatorios QA HU033', [LINEA])
    id_conf = conf['id_conferencia']
    titulos = [f'HU033 {clave} Mineria de datos educativos', f'HU033 {clave} Visualizacion de redes']
    ids_evaluadores = asegurar_evaluadores()
    abrir_etapa(id_conf, 'POSTULACION')
    ids = [crear_articulo(id_conf, conf['lineas'][LINEA], titulo) for titulo in titulos]
    # Plazo de evaluación abierto y con cierre lejano (10 días): todavía no toca recordar.
    abrir_etapa(id_conf, 'EVALUACION', ahora() + timedelta(days=10))
    for id_articulo in ids:
        asignar_y_aceptar(id_articulo, ids_evaluadores)

    primera = ejecutar_recordatorios(CLAVE)
    if primera.status_code == 404:
        pytest.skip('El endpoint de recordatorios no está habilitado en este backend '
                    '(RECORDATORIOS_TOKEN vacío).')
    assert primera.status_code == 200, f'{primera.status_code} {primera.text[:200]}'
    return {'id': id_conf, 'titulos': titulos, 'ids': ids, 'inicio': ahora(), 'resumenes': {}}


def ejecutar():
    respuesta = ejecutar_recordatorios(CLAVE)
    assert respuesta.status_code == 200, f'{respuesta.status_code} {respuesta.text[:200]}'
    return respuesta.json()


def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def correos_de_la_prueba(escenario):
    """Correos de recordatorio guardados por el backend local que mencionan los artículos.
    Devuelve [(destinatario, asunto, cuerpo)] ya decodificados."""
    correos = []
    for archivo in Path(CORREOS_DIR).glob('*.log'):
        for crudo in archivo.read_text(encoding='utf-8', errors='replace').split('-' * 79):
            if not crudo.strip():
                continue
            mensaje = message_from_string(crudo.strip())
            asunto = str(make_header(decode_header(mensaje.get('Subject', ''))))
            cuerpo = mensaje.get_payload(decode=True).decode('utf-8', 'replace')
            if any(t in asunto for t in escenario['titulos']):
                correos.append((mensaje.get('To', ''), asunto, cuerpo))
    return correos


# ─────────────── casos de prueba ───────────────

def test_HU033_CP01_evaluador_ve_sus_evaluaciones_pendientes(navegador, evidencia, escenario):
    """CA-253, CA-254: el sistema identifica los artículos asignados al evaluador y sus
    evaluaciones pendientes, con el plazo de evaluación."""
    d = navegador
    cambiar_usuario(d, EVALUADORES[0])
    esperar(d, lambda x: 'Cerrar sesión' in body(x))
    ir_a_ruta(d, '/comite/evaluaciones')
    esperar(d, lambda x: urlsplit(x.current_url).path == '/comite/evaluaciones')
    for titulo in escenario['titulos']:
        fila = esperar(d, lambda x: x.find_element(By.XPATH, f'//tr[.//*[contains(normalize-space(.), "{titulo}")]]'),
                       f'«{titulo}» no aparece en Artículos por evaluar')
        assert 'Aceptada' in fila.text and 'Pendiente' in fila.text, fila.text
        assert 'Abierto' in fila.text or 'Cerrado' not in fila.text, fila.text
    evidencia()


def test_HU033_CP02_recuerda_cuando_se_acerca_la_fecha_limite(escenario):
    """CA-255, CA-256, CA-258: con el cierre a 10 días no se recuerda; al quedar a 30 horas se envía
    un recordatorio por cada evaluación pendiente."""
    antes = ejecutar()
    escenario['fecha_limite'] = ahora() + timedelta(hours=30)
    cambiar_fin_evaluacion(escenario['id'], escenario['fecha_limite'])
    despues = ejecutar()
    escenario['resumenes']['enviado'] = despues

    assert antes['lejanos'] - despues['lejanos'] == TOTAL, (antes, despues)
    assert despues['fallidos'] == 0, f'Fallaron envíos: {despues}'
    assert despues['enviados'] == TOTAL, (antes, despues)


def test_HU033_CP03_contenido_y_destinatarios_del_correo(escenario):
    """CA-257, CA-258, CA-261: cada evaluador recibe solo los recordatorios de sus artículos, en su
    correo registrado, con el título del artículo y la fecha límite."""
    if not CORREOS_DIR:
        pytest.skip('Sin SGC_CORREOS_DIR: revisar en el buzón de los evaluadores el asunto, el '
                    'título del artículo y la fecha límite (evidencia manual).')
    correos = correos_de_la_prueba(escenario)
    assert len(correos) == TOTAL, f'Se esperaban {TOTAL} correos y hay {len(correos)}'
    limite = escenario['fecha_limite'].astimezone(timezone(timedelta(hours=-5))).strftime('%d/%m/%Y %H:%M')
    for evaluador in EVALUADORES:
        propios = [c for c in correos if c[0] == evaluador]
        assert len(propios) == 2, f'{evaluador} recibió {len(propios)} recordatorios'
        for titulo in escenario['titulos']:
            assert sum(titulo in asunto and titulo in cuerpo for _, asunto, cuerpo in propios) == 1
    for destinatario, asunto, cuerpo in correos:
        assert asunto.startswith('Recordatorio: evaluación pendiente'), asunto
        assert limite in cuerpo, f'El correo a {destinatario} no trae la fecha límite {limite}'
        otro = [t for t in escenario['titulos'] if t not in asunto]
        assert all(t not in cuerpo for t in otro), 'El correo menciona un artículo que no es suyo'
    assert all(c[0] in EVALUADORES for c in correos), 'Un miembro no asignado recibió correo'


def test_HU033_CP04_no_repite_el_recordatorio(escenario):
    """Política SDGC-383 (CA-261A): una nueva ejecución inmediata no vuelve a enviar."""
    resumen = ejecutar()
    escenario['resumenes']['repetido'] = resumen
    assert resumen['enviados'] == 0, resumen
    assert resumen['repetidos'] >= TOTAL, resumen


def test_HU033_CP05_no_recuerda_evaluaciones_registradas(escenario):
    """CA-259: cuando el evaluador registra su evaluación, esa asignación deja de recordarse."""
    antes = ejecutar()
    registrar_evaluacion(escenario['ids'][0], EVALUADORES[0])
    despues = ejecutar()
    assert antes['revisadas'] - despues['revisadas'] == 1, (antes, despues)
    assert despues['enviados'] == 0, despues


def test_HU033_CP06_no_recuerda_despues_del_plazo(escenario):
    """CA-260: cuando el plazo de evaluación ya terminó no se envían recordatorios."""
    antes = ejecutar()
    cambiar_fin_evaluacion(escenario['id'], ahora() - timedelta(hours=1))
    despues = ejecutar()
    assert antes['revisadas'] - despues['revisadas'] == TOTAL - 1, (antes, despues)
    assert despues['enviados'] == 0, despues
