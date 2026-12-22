"""HU-024 - Consultar agenda general (tarea SDGC-423).

Como usuario del sistema, quiero consultar la agenda general publicada de la conferencia (días,
horarios, salas, líneas temáticas y artículos) para conocer la programación del evento.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos líneas temáticas, cuatro
artículos con aval para presentación y uno solo registrado (sin aval). Se genera la agenda
(2 días, 08:00 a 12:00, presentaciones de 45 minutos, Sala A y Sala B, descanso «Café» de 10:00
a 10:30) y se publica. Otra conferencia nueva no tiene agenda publicada.

La pantalla es /agenda: se elige la conferencia en #selector-conferencia-agenda-general. Cada caso
compara lo que muestra la pantalla con GET /api/conferencias/<id>/agenda-publicada/.
Matriz: HU-024 - DISEÑO DE PRUEBA (MT - HU024).
"""
import pytest
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait

from sgc_articulos import cambiar_usuario, ir_a_ruta
from sgc_flujo import (
    AUTOR2, articulos_con_aval, configurar_agenda, crear_conferencia, datos, id_corto, pedir,
)
from sgc_helpers import BASE, body

RUTA = '/agenda'
COMITE = 'comite@pruebas.co'
AUTOR = 'autor@pruebas.co'
ESPERA = 90
IA = 'Inteligencia artificial'
IS = 'Ingeniería de software'
SIN_PUBLICAR = 'Aún no hay una agenda publicada para esta conferencia'


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def agenda():
    clave = id_corto()
    conf = crear_conferencia('Agenda general QA HU024', [IA, IS])
    lineas = conf['lineas']
    titulos = {
        'ia1': f'HU024 {clave} Redes neuronales para cultivos',
        'ia2': f'HU024 {clave} Asistentes virtuales universitarios',
        'ia3': f'HU024 {clave} Deteccion de fraude con IA',
        'is1': f'HU024 {clave} Integracion continua academica',
        'sin_aval': f'HU024 {clave} Articulo sin aval',
    }
    ids = articulos_con_aval(conf['id_conferencia'], [
        (titulos['ia1'], lineas[IA], 'autor'),
        (titulos['ia2'], lineas[IA], 'autor'),
        (titulos['ia3'], lineas[IA], AUTOR2),
        (titulos['is1'], lineas[IS], AUTOR2),
    ], sin_aval=[(titulos['sin_aval'], lineas[IS], 'autor')])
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

    sin_agenda = crear_conferencia('Agenda sin publicar QA HU024', [IA])
    return {'id': conf['id_conferencia'], 'titulos': titulos, 'ids': ids,
            'sin_publicar': sin_agenda['id_conferencia']}


def publicada(id_conf, quien='autor', rol='AUTOR'):
    return datos('GET', f'/conferencias/{id_conf}/agenda-publicada/', quien, rol)


def presentaciones(respuesta):
    """[(numero de día, sesión, presentación)] de la agenda publicada."""
    filas = []
    for numero, dia in enumerate(respuesta['dias'], start=1):
        for sesion in dia['sesiones']:
            for presentacion in sesion['presentaciones']:
                filas.append((numero, sesion, presentacion))
    return filas


# ─────────────── utilidades de pantalla ───────────────

def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def abrir_agenda(driver, id_conf, usuario=AUTOR, publicada_esperada=True):
    cambiar_usuario(driver, usuario)
    ir_a_ruta(driver, RUTA)
    esperar(driver, lambda d: d.find_element(
        By.CSS_SELECTOR, f'#selector-conferencia-agenda-general option[value="{id_conf}"]'),
        f'La conferencia {id_conf} no aparece en el selector de la agenda')
    # El selector queda deshabilitado mientras la página carga (en Render puede tardar): se espera a que se habilite.
    esperar(driver, lambda d: d.find_element(By.ID, 'selector-conferencia-agenda-general').is_enabled(),
            'El selector de conferencias de la agenda no se habilitó')
    Select(driver.find_element(By.ID, 'selector-conferencia-agenda-general')).select_by_value(str(id_conf))
    if publicada_esperada:
        esperar(driver, lambda d: d.find_element(
            By.CSS_SELECTOR, 'section[aria-label="Contenido de la agenda publicada"]').text.strip(),
            'No se mostró la agenda publicada')
    else:
        esperar(driver, lambda d: SIN_PUBLICAR in body(d), 'No se informó que la agenda no está publicada')


def botones_dias(driver):
    return driver.find_elements(By.CSS_SELECTOR, '[aria-label="Seleccionar día"] button')


def ver_dia(driver, numero):
    boton = botones_dias(driver)[numero - 1]
    boton.click()
    esperar(driver, lambda d: botones_dias(d)[numero - 1].get_attribute('aria-pressed') == 'true')


def contenido(driver):
    return driver.find_element(By.CSS_SELECTOR, 'section[aria-label="Contenido de la agenda publicada"]').text


def presentacion_en_pantalla(driver, titulo):
    """Texto del elemento de la lista que tiene la presentación de ese artículo."""
    return driver.find_element(By.XPATH, f'//li[.//h3[normalize-space()="{titulo}"]]').text


def hora(valor):
    return (valor or '')[:5]


# ─────────────── casos ───────────────

def test_hu024_cp01_acceso_a_la_agenda_general(navegador, agenda):
    """CA-174, CA-179: un usuario con sesión consulta la agenda publicada de la conferencia."""
    respuesta = publicada(agenda['id'])
    assert respuesta['agenda_publicada'] is True, respuesta

    abrir_agenda(navegador, agenda['id'], AUTOR)
    assert 'AGENDA PUBLICADA VIGENTE' in body(navegador).upper()
    assert len(presentaciones(respuesta)) == 4


def test_hu024_cp02_dias_en_orden(navegador, agenda):
    """CA-175: se muestran los días de la conferencia en orden."""
    respuesta = publicada(agenda['id'])
    fechas = [dia['fecha'] for dia in respuesta['dias']]
    assert fechas == sorted(fechas) and len(fechas) == 2, fechas

    abrir_agenda(navegador, agenda['id'], COMITE)
    textos = [b.text for b in botones_dias(navegador)]
    assert len(textos) == 2 and textos[0].startswith('Día 1') and textos[1].startswith('Día 2'), textos


def test_hu024_cp03_horarios_y_salas(navegador, agenda):
    """CA-176, CA-180: cada presentación muestra su horario y su sala."""
    respuesta = publicada(agenda['id'])
    abrir_agenda(navegador, agenda['id'], AUTOR)
    for numero, sesion, presentacion in presentaciones(respuesta):
        ver_dia(navegador, numero)
        texto = presentacion_en_pantalla(navegador, presentacion['articulo']['titulo'])
        horario = f'{hora(presentacion["hora_inicio"])} – {hora(presentacion["hora_fin"])}'
        assert horario in texto, f'Falta el horario {horario} en: {texto}'
        assert sesion['sala']['nombre'] in texto, f'Falta la sala en: {texto}'


def test_hu024_cp04_linea_tematica_de_cada_sesion(navegador, agenda):
    """CA-177: cada sesión muestra su línea temática."""
    respuesta = publicada(agenda['id'])
    abrir_agenda(navegador, agenda['id'], COMITE)
    for numero, dia in enumerate(respuesta['dias'], start=1):
        ver_dia(navegador, numero)
        texto = contenido(navegador)
        for sesion in dia['sesiones']:
            assert f'Línea temática: {sesion["linea_tematica"]["nombre"]}' in texto, texto
    assert 'Café' in body(navegador), 'No se muestra el descanso del día'


def test_hu024_cp05_articulos_y_autores_sin_datos_privados(navegador, agenda):
    """CA-178, CA-181A: se muestran los títulos y autores, sin estados ni datos de evaluación."""
    respuesta = publicada(agenda['id'])
    texto_api = str(respuesta)
    assert 'decision' not in texto_api and 'calificacion' not in texto_api and 'correo' not in texto_api

    abrir_agenda(navegador, agenda['id'], AUTOR)
    vistos = []
    for numero, _, presentacion in presentaciones(respuesta):
        ver_dia(navegador, numero)
        texto = presentacion_en_pantalla(navegador, presentacion['articulo']['titulo'])
        for autor in presentacion['articulo']['autores']:
            assert autor['nombre'] in texto, f'Falta el autor {autor["nombre"]} en: {texto}'
        assert 'AVAL' not in texto.upper() and '@' not in texto, texto
        vistos.append(presentacion['articulo']['titulo'])
    titulos = agenda['titulos']
    assert sorted(vistos) == sorted([titulos['ia1'], titulos['ia2'], titulos['ia3'], titulos['is1']])


def test_hu024_cp06_conferencia_sin_agenda_publicada(navegador, agenda):
    """CA-181: si la agenda no está publicada se informa y no se muestra programación."""
    respuesta = pedir('GET', f'/conferencias/{agenda["sin_publicar"]}/agenda-publicada/', 'autor', 'AUTOR')
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()['agenda_publicada'] is False, respuesta.json()

    abrir_agenda(navegador, agenda['sin_publicar'], AUTOR, publicada_esperada=False)
    assert not navegador.find_elements(By.CSS_SELECTOR, '[aria-label="Seleccionar día"]')


def test_hu024_cp07_excluye_articulos_sin_aval_y_deshabilitados(navegador, agenda):
    """Restricción: no aparecen artículos sin aval ni deshabilitados (aunque se deshabiliten después de publicar)."""
    titulos = agenda['titulos']
    retirado = titulos['ia2']
    datos('POST', f'/articulos/{agenda["ids"][retirado]}/deshabilitar/', 'comite', 'COMITE', json={'confirmar': True})

    vistos = [p['articulo']['titulo'] for _, _, p in presentaciones(publicada(agenda['id']))]
    assert titulos['sin_aval'] not in vistos and retirado not in vistos, vistos
    assert len(vistos) == 3, vistos

    abrir_agenda(navegador, agenda['id'], COMITE)
    for numero in (1, 2):
        ver_dia(navegador, numero)
        texto = contenido(navegador)
        assert retirado not in texto and titulos['sin_aval'] not in texto


def test_hu024_cp08_sin_sesion_no_se_consulta(navegador, agenda):
    """Restricción: solo los usuarios con sesión consultan la agenda."""
    assert pedir('GET', f'/conferencias/{agenda["id"]}/agenda-publicada/').status_code == 401
    navegador.get(BASE)
    navegador.execute_script('window.sessionStorage.clear(); window.localStorage.clear();')
    navegador.get(BASE + RUTA)
    esperar(navegador, lambda d: '/login' in d.current_url, 'Sin sesión no lleva al inicio de sesión')
