"""HU-013 - Deshabilitar artículo (SDGC-425 y SDGC-172).

Como miembro del comité científico, quiero deshabilitar un artículo después de confirmar una
advertencia de que la acción no se puede deshacer, para retirarlo de las consultas operativas y de
la agenda de la conferencia.

SDGC-172 pide probar: confirmación, cancelación, permisos, historial, exclusiones y no reactivación.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos artículos registrados y dos
artículos con aval para presentación que quedan programados en la agenda generada.
Todos los artículos son del autor de prueba (autor@pruebas.co).
Matriz: HU-013 - DISEÑO DE PRUEBA (MT - HU013).
"""
from urllib.parse import urlsplit

import pytest
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from sgc_articulos import cambiar_usuario, ir_a_ruta
from sgc_flujo import (
    articulos_con_aval, configurar_agenda, consultar_agenda, crear_conferencia, datos, id_corto,
    pedir,
)
from sgc_helpers import body

LISTADO = '/gestion/articulos'
COMITE = 'comite@pruebas.co'
ESPERA = 90
LINEA = 'Seguridad informática'
ADVERTENCIA = 'La deshabilitación no se puede revertir.'
EXITO = 'Artículo deshabilitado correctamente.'
YA_DESHABILITADO = 'El artículo ya está deshabilitado y no se puede reactivar.'


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def articulos():
    clave = id_corto()
    conf = crear_conferencia('Deshabilitar QA HU013', [LINEA])
    linea = conf['lineas'][LINEA]
    titulos = {
        'cancelar': f'HU013 {clave} Cifrado de datos en dispositivos moviles',
        'listado': f'HU013 {clave} Auditoria de contrasenas en universidades',
        'agenda': f'HU013 {clave} Deteccion de intrusos con aprendizaje automatico',
        'agenda2': f'HU013 {clave} Seguridad en redes de sensores',
    }
    ids = articulos_con_aval(
        conf['id_conferencia'],
        [(titulos['agenda'], linea, 'autor'), (titulos['agenda2'], linea, 'autor')],
        sin_aval=[(titulos['cancelar'], linea, 'autor'), (titulos['listado'], linea, 'autor')],
    )
    configurar_agenda(conf['id_conferencia'], {
        'dias': [conf['fecha_inicio']], 'hora_inicio_jornada': '08:00', 'hora_fin_jornada': '12:00',
        'duracion_presentacion_minutos': 45, 'salas': [{'nombre': 'Sala A', 'capacidad': 40}],
        'descansos': [],
    })
    datos('POST', f'/conferencias/{conf["id_conferencia"]}/generar-agenda/', 'comite', 'COMITE', json={})
    return {'conf': conf['id_conferencia'], 'titulos': titulos,
            'ids': {clave_: ids[titulo] for clave_, titulo in titulos.items()}}


# ─────────────── utilidades ───────────────

def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def abrir_listado(driver, usuario=COMITE):
    cambiar_usuario(driver, usuario)
    esperar(driver, lambda d: 'Cerrar sesión' in body(d))
    ir_a_ruta(driver, LISTADO)


def fila(driver, titulo):
    return esperar(driver, lambda d: d.find_element(
        By.XPATH, f'//a[contains(normalize-space(.), "{titulo}")]/ancestor::div[.//button][1]'),
        f'«{titulo}» no aparece en el listado de artículos')


def abrir_dialogo(driver, titulo):
    fila(driver, titulo).find_element(By.XPATH, './/button[normalize-space(.)="Deshabilitar artículo"]').click()
    dialogo = esperar(driver, EC.visibility_of_element_located((By.CSS_SELECTOR, '[role="dialog"]')))
    esperar(driver, lambda d: 'Consultando' not in dialogo.text)
    return dialogo


def consulta(id_articulo):
    """Lo que el comité puede consultar del artículo para deshabilitarlo (existe aunque esté deshabilitado)."""
    return datos('GET', f'/articulos/{id_articulo}/deshabilitar/', 'comite', 'COMITE')


def asegurar_deshabilitado(id_articulo):
    if consulta(id_articulo)['habilitado']:
        datos('POST', f'/articulos/{id_articulo}/deshabilitar/', 'comite', 'COMITE', json={'confirmar': True})


def titulos_en_agenda(id_conf):
    return [p['articulo']['titulo'] for dia in consultar_agenda(id_conf)['dias']
            for s in dia['sesiones'] for p in s['presentaciones']]


# ─────────────── casos de prueba ───────────────

def test_HU013_CP01_comite_puede_seleccionar_un_articulo_habilitado(navegador, evidencia, articulos):
    """CA-085: el comité ve la opción «Deshabilitar artículo» en un artículo habilitado."""
    d = navegador
    abrir_listado(d)
    boton = fila(d, articulos['titulos']['cancelar']).find_element(
        By.XPATH, './/button[normalize-space(.)="Deshabilitar artículo"]')
    assert boton.is_displayed() and boton.is_enabled()
    evidencia()


def test_HU013_CP02_advertencia_confirmacion_y_cancelar(navegador, evidencia, articulos):
    """CA-086, CA-087: antes de deshabilitar aparece la advertencia de irreversibilidad y se pide
    confirmación; si se cancela, el artículo sigue habilitado."""
    d = navegador
    titulo = articulos['titulos']['cancelar']
    abrir_listado(d)
    dialogo = abrir_dialogo(d, titulo)

    assert titulo in dialogo.text
    assert 'Acción irreversible' in dialogo.text
    assert ADVERTENCIA in dialogo.text
    assert dialogo.find_element(By.XPATH, './/button[normalize-space(.)="Sí, deshabilitar artículo"]').is_enabled()
    evidencia()

    dialogo.find_element(By.XPATH, './/button[normalize-space(.)="Cancelar"]').click()
    esperar(d, lambda x: not x.find_elements(By.CSS_SELECTOR, '[role="dialog"]'))
    assert fila(d, titulo)
    assert consulta(articulos['ids']['cancelar'])['habilitado'] is True


def test_HU013_CP03_confirma_y_queda_deshabilitado(navegador, evidencia, articulos):
    """CA-088, CA-090: al confirmar, el artículo pasa a DESHABILITADO y sale del listado operativo."""
    d = navegador
    titulo = articulos['titulos']['listado']
    id_articulo = articulos['ids']['listado']
    abrir_listado(d)
    dialogo = abrir_dialogo(d, titulo)
    dialogo.find_element(By.XPATH, './/button[normalize-space(.)="Sí, deshabilitar artículo"]').click()
    esperar(d, lambda x: EXITO in body(x), 'No apareció la confirmación de deshabilitación')
    evidencia()

    estado = consulta(id_articulo)
    assert estado['habilitado'] is False and estado['estado_articulo'] == 'DESHABILITADO'
    d.refresh()
    esperar(d, lambda x: articulos['titulos']['cancelar'] in body(x))
    assert titulo not in body(d), 'El artículo deshabilitado sigue en el listado'
    assert pedir('GET', f'/articulos/{id_articulo}/', 'comite', 'COMITE').status_code == 404


def test_HU013_CP04_conserva_la_informacion_del_articulo(articulos):
    """CA-089: la información del artículo sigue almacenada después de deshabilitarlo."""
    id_articulo = articulos['ids']['listado']
    asegurar_deshabilitado(id_articulo)
    estado = consulta(id_articulo)
    assert estado['id_articulo'] == id_articulo
    assert estado['titulo'] == articulos['titulos']['listado']
    assert estado['fecha_deshabilitacion'], 'No quedó registrada la fecha de deshabilitación'


def test_HU013_CP05_sale_de_la_agenda(navegador, evidencia, articulos):
    """CA-090: un artículo programado en la agenda deja de aparecer en ella al deshabilitarlo."""
    d = navegador
    titulo = articulos['titulos']['agenda']
    assert titulo in titulos_en_agenda(articulos['conf']), 'El artículo no estaba en la agenda'

    abrir_listado(d)
    dialogo = abrir_dialogo(d, titulo)
    dialogo.find_element(By.XPATH, './/button[normalize-space(.)="Sí, deshabilitar artículo"]').click()
    esperar(d, lambda x: EXITO in body(x))

    assert titulo not in titulos_en_agenda(articulos['conf'])
    assert articulos['titulos']['agenda2'] in titulos_en_agenda(articulos['conf'])
    ir_a_ruta(d, '/gestion/agenda/editar')
    selector = esperar(d, EC.element_to_be_clickable((By.ID, 'conferencia-edicion')))
    esperar(d, lambda x: x.find_elements(By.CSS_SELECTOR, f'#conferencia-edicion option[value="{articulos["conf"]}"]'))
    Select(selector).select_by_value(str(articulos['conf']))
    esperar(d, lambda x: articulos['titulos']['agenda2'] in body(x))
    assert titulo not in body(d), 'El artículo deshabilitado sigue en la agenda'
    evidencia()


def test_HU013_CP06_no_se_puede_reactivar(navegador, evidencia, articulos):
    """CA-090A: no existe opción para reactivar y el sistema rechaza volver a operar sobre él."""
    d = navegador
    id_articulo = articulos['ids']['listado']
    asegurar_deshabilitado(id_articulo)

    respuesta = pedir('POST', f'/articulos/{id_articulo}/deshabilitar/', 'comite', 'COMITE', json={'confirmar': True})
    assert respuesta.status_code == 409
    assert YA_DESHABILITADO in respuesta.text
    estado = consulta(id_articulo)
    assert estado['puede_deshabilitar'] is False and estado['habilitado'] is False

    abrir_listado(d)
    esperar(d, lambda x: articulos['titulos']['cancelar'] in body(x))
    assert articulos['titulos']['listado'] not in body(d)
    assert not d.find_elements(By.XPATH, '//button[contains(translate(normalize-space(.), "R", "r"), "reactivar") '
                                         'or contains(normalize-space(.), "Habilitar artículo")]')
    evidencia()


def test_HU013_CP07_un_autor_no_puede_deshabilitar(navegador, evidencia, articulos):
    """CA-090B: un usuario sin permisos no puede deshabilitar artículos."""
    d = navegador
    cambiar_usuario(d, 'autor')
    esperar(d, lambda x: 'Cerrar sesión' in body(x))
    ir_a_ruta(d, '/autor/articulos')
    esperar(d, lambda x: articulos['titulos']['cancelar'] in body(x) or urlsplit(x.current_url).path != '/autor/articulos')
    assert not d.find_elements(By.XPATH, '//button[normalize-space(.)="Deshabilitar artículo"]')

    respuesta = pedir('POST', f'/articulos/{articulos["ids"]["cancelar"]}/deshabilitar/', 'autor', 'AUTOR',
                      json={'confirmar': True})
    assert respuesta.status_code == 403
    assert consulta(articulos['ids']['cancelar'])['habilitado'] is True
    evidencia()
