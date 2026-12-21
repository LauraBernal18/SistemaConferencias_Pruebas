"""HU-025 - Consultar agenda desde el detalle del artículo (tarea SDGC-424).

Como autor o miembro del comité científico, quiero ver en el detalle de un artículo cuándo y dónde
se presenta según la agenda publicada, para conocer su programación sin buscarla en toda la agenda.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos líneas temáticas, cuatro
artículos con aval para presentación (dos de autor@pruebas.co y dos de destino@pruebas.co) y uno
de autor@pruebas.co solo registrado (sin aval). Se genera la agenda (2 días, 08:00 a 12:00,
presentaciones de 45 minutos, Sala A y Sala B, descanso de 10:00 a 10:30) y se publica.
Otra conferencia tiene un artículo con aval pero su agenda no está publicada.

El detalle se abre en la ventana del listado: /autor/articulos?detalle=<id> para el autor y
/gestion/articulos?detalle=<id> para el comité. Cada caso compara la sección «Programación en la
agenda» con GET /api/articulos/<id>/programacion/ y con la agenda general publicada.
Matriz: HU-025 - DISEÑO DE PRUEBA (MT - HU025).
"""
import pytest
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from sgc_articulos import cambiar_usuario
from sgc_flujo import (
    AUTOR2, articulos_con_aval, configurar_agenda, crear_conferencia, datos, id_corto, pedir,
)
from sgc_sprint2 import abrir_detalle_por_url, texto_del_detalle

COMITE = 'comite@pruebas.co'
AUTOR = 'autor@pruebas.co'
ESPERA = 60
IA = 'Inteligencia artificial'
IS = 'Ingeniería de software'
RUTA_AUTOR = '/autor/articulos'
RUTA_COMITE = '/gestion/articulos'


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def agenda():
    clave = id_corto()
    conf = crear_conferencia('Programacion QA HU025', [IA, IS])
    lineas = conf['lineas']
    t = {
        'ia1': f'HU025 {clave} Aprendizaje automatico en salud',
        'ia2': f'HU025 {clave} Robots de servicio',
        'ia3': f'HU025 {clave} Lenguaje natural en tutorias',
        'is1': f'HU025 {clave} Arquitecturas de microservicios',
        'sin_aval': f'HU025 {clave} Articulo sin aval',
    }
    ids = articulos_con_aval(conf['id_conferencia'], [
        (t['ia1'], lineas[IA], 'autor'),
        (t['ia2'], lineas[IA], 'autor'),
        (t['ia3'], lineas[IA], AUTOR2),
        (t['is1'], lineas[IS], AUTOR2),
    ], sin_aval=[(t['sin_aval'], lineas[IS], 'autor')])
    configurar_agenda(conf['id_conferencia'], {
        'dias': [conf['fecha_inicio'], conf['fecha_fin']],
        'hora_inicio_jornada': '08:00', 'hora_fin_jornada': '12:00',
        'duracion_presentacion_minutos': 45,
        'salas': [{'nombre': 'Sala A', 'capacidad': 40}, {'nombre': 'Sala B', 'capacidad': 30}],
        'descansos': [{'nombre': 'Café', 'hora_inicio': '10:00', 'duracion_minutos': 30}],
    })
    generada = datos('POST', f'/conferencias/{conf["id_conferencia"]}/generar-agenda/', 'comite', 'COMITE', json={})
    assert generada['total_pendientes'] == 0, generada
    datos('POST', f'/conferencias/{conf["id_conferencia"]}/publicar-agenda/', 'comite', 'COMITE', json={})

    otra = crear_conferencia('Programacion sin publicar QA HU025', [IA])
    t['no_publicada'] = f'HU025 {clave} Articulo de agenda sin publicar'
    ids.update(articulos_con_aval(otra['id_conferencia'], [(t['no_publicada'], otra['lineas'][IA], 'autor')]))
    return {'id': conf['id_conferencia'], 'titulos': t, 'ids': ids}


def programacion(id_articulo, quien='autor', rol='AUTOR', esperado=200):
    return pedir('GET', f'/articulos/{id_articulo}/programacion/', quien, rol, esperado)


def en_agenda_general(id_conf, titulo):
    """(día, sesión, presentación) del artículo en la agenda general publicada."""
    agenda = datos('GET', f'/conferencias/{id_conf}/agenda-publicada/', 'autor', 'AUTOR')
    for numero, dia in enumerate(agenda['dias'], start=1):
        for sesion in dia['sesiones']:
            for presentacion in sesion['presentaciones']:
                if presentacion['articulo']['titulo'] == titulo:
                    return numero, dia, sesion, presentacion
    return None


def hora(valor):
    return (valor or '')[:5]


# ─────────────── utilidades de pantalla ───────────────

def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def abrir_detalle(driver, usuario, ruta, id_articulo):
    cambiar_usuario(driver, usuario)
    abrir_detalle_por_url(driver, ruta, id_articulo)


def seccion_programacion(driver):
    """Texto de la sección «Programación en la agenda» cuando terminó de cargar."""
    def lista(d):
        seccion = d.find_element(By.CSS_SELECTOR, 'section[aria-labelledby="titulo-programacion-articulo"]')
        if seccion.find_elements(By.CSS_SELECTOR, '[data-testid="programacion-articulo"], '
                                                  '[data-testid="programacion-articulo-mensaje"]'):
            return seccion
        return False
    return esperar(driver, lista, 'La sección de programación no terminó de cargar').text


def estado_mostrado(driver):
    mensajes = driver.find_elements(By.CSS_SELECTOR, '[data-testid="programacion-articulo-mensaje"]')
    return mensajes[0].get_attribute('data-estado') if mensajes else 'PROGRAMADA'


# ─────────────── casos ───────────────

def test_hu025_cp01_autor_ve_dia_horario_y_sala(navegador, agenda):
    """CA-183 a CA-186: el autor ve en el detalle el día, el horario y la sala de su presentación."""
    id_articulo = agenda['ids'][agenda['titulos']['ia1']]
    datos_api = programacion(id_articulo).json()
    assert datos_api['estado_programacion'] == 'PROGRAMADA', datos_api
    p = datos_api['programacion']

    abrir_detalle(navegador, AUTOR, RUTA_AUTOR, id_articulo)
    texto = seccion_programacion(navegador)
    assert f'Día {p["dia"]["orden"]}' in texto, texto
    assert f'{hora(p["hora_inicio"])} – {hora(p["hora_fin"])}' in texto, texto
    assert p['sala']['nombre'] in texto, texto


def test_hu025_cp02_coincide_con_la_agenda_general(navegador, agenda):
    """CA-187: la programación del detalle es la misma de la agenda general publicada."""
    titulo = agenda['titulos']['ia3']
    id_articulo = agenda['ids'][titulo]
    numero, dia, sesion, presentacion = en_agenda_general(agenda['id'], titulo)
    p = programacion(id_articulo, AUTOR2, 'AUTOR').json()['programacion']
    assert p['dia']['fecha'] == dia['fecha'], (p['dia'], dia['fecha'])
    assert (hora(p['hora_inicio']), hora(p['hora_fin'])) == (
        hora(presentacion['hora_inicio']), hora(presentacion['hora_fin']))
    assert p['sala']['nombre'] == sesion['sala']['nombre']

    abrir_detalle(navegador, AUTOR2, RUTA_AUTOR, id_articulo)
    texto = seccion_programacion(navegador)
    assert f'{hora(presentacion["hora_inicio"])} – {hora(presentacion["hora_fin"])}' in texto
    assert sesion['sala']['nombre'] in texto


def test_hu025_cp03_sesion_y_linea_tematica(navegador, agenda):
    """CA-188A: el detalle muestra la sesión y la línea temática de la presentación."""
    id_articulo = agenda['ids'][agenda['titulos']['is1']]
    p = programacion(id_articulo, 'comite', 'COMITE').json()['programacion']

    abrir_detalle(navegador, COMITE, RUTA_COMITE, id_articulo)
    texto = seccion_programacion(navegador)
    assert p['linea_tematica']['nombre'] == IS and IS in texto, texto
    assert f'{hora(p["sesion"]["hora_inicio"])} – {hora(p["sesion"]["hora_fin"])}' in texto, texto


def test_hu025_cp04_comite_consulta_cualquier_articulo(navegador, agenda):
    """Permisos: el comité ve la programación de cualquier artículo habilitado."""
    id_articulo = agenda['ids'][agenda['titulos']['ia2']]
    p = programacion(id_articulo, 'comite', 'COMITE').json()['programacion']

    abrir_detalle(navegador, COMITE, RUTA_COMITE, id_articulo)
    texto = seccion_programacion(navegador)
    assert estado_mostrado(navegador) == 'PROGRAMADA'
    assert p['sala']['nombre'] in texto and f'Día {p["dia"]["orden"]}' in texto, texto


def test_hu025_cp05_articulo_sin_presentacion(navegador, agenda):
    """CA-188: si el artículo no está en la agenda publicada se informa que no tiene programación."""
    id_articulo = agenda['ids'][agenda['titulos']['sin_aval']]
    datos_api = programacion(id_articulo).json()
    assert datos_api['estado_programacion'] == 'SIN_PROGRAMACION', datos_api

    abrir_detalle(navegador, AUTOR, RUTA_AUTOR, id_articulo)
    texto = seccion_programacion(navegador)
    assert estado_mostrado(navegador) == 'SIN_PROGRAMACION'
    assert 'Presentación aún no programada' in texto, texto


def test_hu025_cp06_agenda_no_publicada(navegador, agenda):
    """CA-188: con la agenda sin publicar no se muestra ninguna programación."""
    id_articulo = agenda['ids'][agenda['titulos']['no_publicada']]
    assert programacion(id_articulo).json()['estado_programacion'] == 'AGENDA_NO_PUBLICADA'
    assert programacion(id_articulo, 'comite', 'COMITE').json()['estado_programacion'] == 'AGENDA_NO_PUBLICADA'

    abrir_detalle(navegador, AUTOR, RUTA_AUTOR, id_articulo)
    texto = seccion_programacion(navegador)
    assert estado_mostrado(navegador) == 'AGENDA_NO_PUBLICADA'
    assert 'Agenda no publicada' in texto and 'Sala' not in texto, texto


def test_hu025_cp07_autor_no_ve_articulo_ajeno(navegador, agenda):
    """Permisos: un autor no consulta la programación de un artículo que no es suyo."""
    id_ajeno = agenda['ids'][agenda['titulos']['ia3']]
    assert programacion(id_ajeno, esperado=None).status_code == 403

    abrir_detalle(navegador, AUTOR, RUTA_AUTOR, id_ajeno)
    texto = texto_del_detalle(navegador)
    assert 'Este artículo no está asociado a tu cuenta.' in texto, texto
    assert not navegador.find_elements(By.ID, 'titulo-programacion-articulo')


def test_hu025_cp08_articulo_deshabilitado_no_tiene_programacion(navegador, agenda):
    """Restricción: un artículo deshabilitado no devuelve programación para nadie."""
    id_articulo = agenda['ids'][agenda['titulos']['is1']]
    datos('POST', f'/articulos/{id_articulo}/deshabilitar/', 'comite', 'COMITE', json={'confirmar': True})
    assert programacion(id_articulo, 'comite', 'COMITE', esperado=None).status_code == 404
    assert programacion(id_articulo, AUTOR2, 'AUTOR', esperado=None).status_code == 404
    assert en_agenda_general(agenda['id'], agenda['titulos']['is1']) is None

    abrir_detalle(navegador, COMITE, RUTA_COMITE, id_articulo)
    assert not navegador.find_elements(By.CSS_SELECTOR, '[data-testid="programacion-articulo"]')
