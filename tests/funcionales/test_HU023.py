"""HU-023 - Editar agenda del evento.

Como miembro del comité científico, quiero modificar la agenda de la conferencia (día, sala u
horario de una presentación) sin generar conflictos, para ajustar la programación del evento.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos líneas temáticas, cuatro
artículos con aval para presentación y la agenda generada: 2 días, 08:00 a 12:00, presentaciones de
45 minutos, Sala A y Sala B, y un descanso de 10:00 a 10:30. Quedan dos sesiones de
«Inteligencia artificial» a las 08:00 (Sala A y Sala B) y una de «Ingeniería de software»
de 10:30 a 12:00. El autor de prueba tiene dos artículos de la misma línea.

Cada caso averigua por la API dónde está cada presentación antes de mover, así los casos no
dependen del orden en que se ejecuten.
Matriz: HU-023 - DISEÑO DE PRUEBA (MT - HU023).
"""
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import pytest
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from sgc_articulos import cambiar_usuario, ir_a_ruta
from sgc_flujo import (
    AUTOR2, articulos_con_aval, configurar_agenda, consultar_agenda, crear_conferencia, datos,
    id_corto, pedir,
)
from sgc_helpers import body, react_value

RUTA = '/gestion/agenda/editar'
COMITE = 'comite@pruebas.co'
ESPERA = 90
IA = 'Inteligencia artificial'
IS = 'Ingeniería de software'
DURACION = 45
GUARDADO = 'Los cambios se guardaron correctamente.'


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def agenda():
    clave = id_corto()
    conf = crear_conferencia('Agenda QA HU023', [IA, IS])
    lineas = conf['lineas']
    titulos = {
        'ia1': f'HU023 {clave} Vision por computador en cultivos',
        'ia2': f'HU023 {clave} Chatbots para atencion universitaria',
        'ia3': f'HU023 {clave} Deteccion de fraude con redes neuronales',
        'is1': f'HU023 {clave} Integracion continua en proyectos academicos',
    }
    articulos_con_aval(conf['id_conferencia'], [
        (titulos['ia1'], lineas[IA], 'autor'),
        (titulos['ia2'], lineas[IA], 'autor'),
        (titulos['ia3'], lineas[IA], AUTOR2),
        (titulos['is1'], lineas[IS], AUTOR2),
    ])
    configurar_agenda(conf['id_conferencia'], {
        'dias': [conf['fecha_inicio'], conf['fecha_fin']],
        'hora_inicio_jornada': '08:00', 'hora_fin_jornada': '12:00',
        'duracion_presentacion_minutos': DURACION,
        'salas': [{'nombre': 'Sala A', 'capacidad': 40}, {'nombre': 'Sala B', 'capacidad': 30}],
        'descansos': [{'nombre': 'Café', 'hora_inicio': '10:00', 'duracion_minutos': 30}],
    })
    generada = datos('POST', f'/conferencias/{conf["id_conferencia"]}/generar-agenda/', 'comite', 'COMITE', json={})
    assert generada['total_pendientes'] == 0, generada
    return {'id': conf['id_conferencia'], 'titulos': titulos}


# ─────────────── utilidades ───────────────

def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def abrir_edicion(driver, agenda, usuario=COMITE):
    cambiar_usuario(driver, usuario)
    esperar(driver, lambda d: 'Cerrar sesión' in body(d))
    ir_a_ruta(driver, RUTA)
    cargar_conferencia(driver, agenda)


def cargar_conferencia(driver, agenda):
    selector = esperar(driver, EC.element_to_be_clickable((By.ID, 'conferencia-edicion')))
    esperar(driver, lambda d: d.find_elements(
        By.CSS_SELECTOR, f'#conferencia-edicion option[value="{agenda["id"]}"]'))
    Select(selector).select_by_value(str(agenda['id']))
    esperar(driver, lambda d: 'presentaciones programadas' in body(d))


def sesiones_api(agenda):
    """Sesiones de la agenda guardada, con sus presentaciones."""
    resultado = []
    for dia in consultar_agenda(agenda['id'])['dias']:
        for sesion in dia['sesiones']:
            resultado.append({**sesion, 'fecha': dia['fecha']})
    return resultado


def ubicacion(agenda, titulo):
    """(sesión, presentación) donde está el artículo según la agenda guardada."""
    for sesion in sesiones_api(agenda):
        for presentacion in sesion['presentaciones']:
            if presentacion['articulo']['titulo'] == titulo:
                return sesion, presentacion
    raise AssertionError(f'«{titulo}» no está en la agenda')


def etiqueta_sesion(sesion):
    return f'{sesion["sala"]["nombre"]} · {sesion["linea_tematica"]["nombre"]} · {sesion["hora_inicio"]}–{sesion["hora_fin"]}'


def sumar(hora, minutos):
    return (datetime.strptime(hora, '%H:%M') + timedelta(minutes=minutos)).strftime('%H:%M')


def ocupado(sesion, hora, excluir=None):
    fin = sumar(hora, DURACION)
    return any(p['articulo']['titulo'] != excluir and p['hora_inicio'] < fin and hora < p['hora_fin']
               for p in sesion['presentaciones'])


def seleccionar(driver, titulo):
    boton = esperar(driver, EC.element_to_be_clickable(
        (By.XPATH, f'//button[@aria-pressed][.//*[contains(normalize-space(.), "{titulo}")] or contains(normalize-space(.), "{titulo}")]')))
    boton.click()
    esperar(driver, lambda d: boton.get_attribute('aria-pressed') == 'true')
    return esperar(driver, lambda d: d.find_element(By.XPATH, '//section[@aria-labelledby="titulo-cambiar-ubicacion"]'))


def intentar_mover(driver, sesion, hora):
    """Elige la sesión y la hora y pulsa «Guardar programación».
    Devuelve ('guardado' | 'rechazado', texto mostrado)."""
    dia = Select(driver.find_element(By.ID, 'ubicacion-dia'))
    numero = f' {int(sesion["fecha"][-2:])} de '
    opcion = next(o for o in dia.options if numero in o.text)
    if not opcion.is_selected():
        dia.select_by_visible_text(opcion.text)
    Select(driver.find_element(By.ID, 'ubicacion-sesion')).select_by_visible_text(etiqueta_sesion(sesion))
    react_value(driver, driver.find_element(By.ID, 'ubicacion-hora'), hora)
    guardar = driver.find_element(By.XPATH, '//button[contains(normalize-space(.), "Guardar programación")]')
    if not guardar.is_enabled():
        panel = driver.find_element(By.XPATH, '//section[@aria-labelledby="titulo-cambiar-ubicacion"]')
        return 'rechazado', panel.text
    guardar.click()
    esperar(driver, lambda d: GUARDADO in body(d) or 'No se guardó' in body(d) or 'no se pudo' in body(d).lower(),
            'No apareció ningún mensaje después de guardar')
    texto = body(driver)
    return ('guardado' if GUARDADO in texto else 'rechazado'), texto


def rechazo_del_servidor(agenda, titulo, sesion, hora):
    """El backend también debe rechazar el cambio si alguien se salta la pantalla (400)."""
    _, presentacion = ubicacion(agenda, titulo)
    respuesta = pedir('PATCH', f'/conferencias/{agenda["id"]}/agenda/presentaciones/{presentacion["id_presentacion"]}/',
                      'comite', 'COMITE', json={'id_sesion': sesion['id_sesion'], 'hora_inicio': hora,
                                                'hora_fin': sumar(hora, DURACION)})
    assert respuesta.status_code == 400, f'El servidor aceptó el cambio: {respuesta.status_code} {respuesta.text[:200]}'
    return respuesta.text


def sigue_igual(agenda, titulo, antes):
    sesion, presentacion = ubicacion(agenda, titulo)
    return sesion['id_sesion'] == antes[0]['id_sesion'] and presentacion['hora_inicio'] == antes[1]['hora_inicio']


# ─────────────── casos de prueba ───────────────

def test_HU023_CP01_comite_ve_la_agenda_actual(navegador, evidencia, agenda):
    """CA-165, CA-166: el comité accede a la edición y ve la agenda vigente."""
    d = navegador
    abrir_edicion(d, agenda)
    assert urlsplit(d.current_url).path == RUTA
    texto = body(d)
    assert 'Editar agenda del evento' in texto
    assert '4 presentaciones programadas' in texto
    for titulo in agenda['titulos'].values():
        assert titulo in texto, f'«{titulo}» no aparece en la agenda'
    evidencia()


def test_HU023_CP02_selecciona_una_presentacion(navegador, evidencia, agenda):
    """CA-167: el comité selecciona un artículo de la agenda y ve su programación actual."""
    d = navegador
    abrir_edicion(d, agenda)
    titulo = agenda['titulos']['ia3']
    sesion, presentacion = ubicacion(agenda, titulo)
    seleccionar(d, titulo)

    elegida = Select(d.find_element(By.ID, 'ubicacion-sesion')).first_selected_option.text
    assert elegida == etiqueta_sesion(sesion)
    assert d.find_element(By.ID, 'ubicacion-hora').get_attribute('value') == presentacion['hora_inicio']
    assert d.find_element(By.XPATH, '//section[@aria-labelledby="titulo-cambiar-articulo"]')
    evidencia()


def test_HU023_CP03_mueve_a_un_horario_disponible(navegador, evidencia, agenda):
    """CA-168, CA-169, CA-171, CA-173: el comité cambia el horario a uno libre, el sistema confirma
    el guardado y el cambio se conserva."""
    d = navegador
    titulo = agenda['titulos']['ia3']
    sesion, presentacion = ubicacion(agenda, titulo)
    # Primer horario libre de su misma sesión, distinto al actual
    hora = sesion['hora_inicio']
    while sumar(hora, DURACION) <= sesion['hora_fin'] and (
            hora == presentacion['hora_inicio'] or ocupado(sesion, hora, excluir=titulo)):
        hora = sumar(hora, DURACION)
    assert sumar(hora, DURACION) <= sesion['hora_fin'], 'No hay horario libre en la sesión'

    abrir_edicion(d, agenda)
    seleccionar(d, titulo)
    resultado, texto = intentar_mover(d, sesion, hora)
    assert resultado == 'guardado', texto

    # Se conserva: en la base de datos y al volver a cargar la página
    nueva_sesion, nueva = ubicacion(agenda, titulo)
    assert (nueva_sesion['id_sesion'], nueva['hora_inicio']) == (sesion['id_sesion'], hora)
    d.refresh()
    cargar_conferencia(d, agenda)
    tarjeta = d.find_element(By.XPATH, f'//button[@aria-pressed][contains(normalize-space(.), "{titulo}")]')
    assert f'{hora} – {sumar(hora, DURACION)}' in tarjeta.text
    evidencia()


def test_HU023_CP04_no_guarda_un_horario_ocupado(navegador, evidencia, agenda):
    """CA-169, CA-170: mover una presentación al horario de otra en la misma sala no se guarda."""
    d = navegador
    titulo = agenda['titulos']['ia3']
    antes = ubicacion(agenda, titulo)
    destino, ocupante = ubicacion(agenda, agenda['titulos']['ia1'])

    abrir_edicion(d, agenda)
    seleccionar(d, titulo)
    resultado, texto = intentar_mover(d, destino, ocupante['hora_inicio'])
    assert resultado == 'rechazado', 'Se guardó un cruce de sala'
    assert 'ocupada' in texto or 'conflicto' in texto.lower()
    assert 'ocupada' in rechazo_del_servidor(agenda, titulo, destino, ocupante['hora_inicio'])
    assert sigue_igual(agenda, titulo, antes)
    evidencia()


def test_HU023_CP05_no_guarda_un_autor_en_dos_salas_a_la_vez(navegador, evidencia, agenda):
    """CA-170: no se puede dejar a un autor en dos presentaciones simultáneas de salas distintas."""
    d = navegador
    titulo = agenda['titulos']['ia2']             # del autor de prueba
    antes = ubicacion(agenda, titulo)
    _, del_mismo_autor = ubicacion(agenda, agenda['titulos']['ia1'])
    hora = del_mismo_autor['hora_inicio']
    # Sesión de la otra sala con ese horario libre
    sala_ia1 = ubicacion(agenda, agenda['titulos']['ia1'])[0]['sala']['nombre']
    destino = next(s for s in sesiones_api(agenda)
                   if s['linea_tematica']['nombre'] == IA and s['sala']['nombre'] != sala_ia1)
    if ocupado(destino, hora):
        pytest.skip('El horario de la otra sala está ocupado; no se puede aislar el cruce de autor')

    abrir_edicion(d, agenda)
    seleccionar(d, titulo)
    resultado, texto = intentar_mover(d, destino, hora)
    assert resultado == 'rechazado', 'Se guardó un autor en dos salas al mismo tiempo'
    assert 'autor' in texto.lower()
    assert 'comparte autor' in rechazo_del_servidor(agenda, titulo, destino, hora)
    assert sigue_igual(agenda, titulo, antes)
    evidencia()


def test_HU023_CP06_no_cambia_la_linea_tematica_del_articulo(navegador, evidencia, agenda):
    """Restricción: el artículo conserva su línea temática; no se puede mover a una sesión de otra línea."""
    d = navegador
    titulo = agenda['titulos']['ia1']
    antes = ubicacion(agenda, titulo)
    destino = next(s for s in sesiones_api(agenda) if s['linea_tematica']['nombre'] == IS)
    hora = destino['hora_inicio']
    while ocupado(destino, hora):
        hora = sumar(hora, DURACION)

    abrir_edicion(d, agenda)
    seleccionar(d, titulo)
    resultado, texto = intentar_mover(d, destino, hora)
    assert resultado == 'rechazado', 'Se movió un artículo a una sesión de otra línea temática'
    assert 'línea' in texto.lower()
    assert 'línea temática' in rechazo_del_servidor(agenda, titulo, destino, hora)
    assert sigue_igual(agenda, titulo, antes)
    evidencia()


def test_HU023_CP07_respeta_el_horario_de_la_sesion_y_el_descanso(navegador, evidencia, agenda):
    """Restricción: la presentación no puede quedar fuera de su sesión ni cruzarse con el descanso."""
    d = navegador
    titulo = agenda['titulos']['ia3']
    antes = ubicacion(agenda, titulo)
    sesion = antes[0]
    hora = sumar(sesion['hora_fin'], -30)         # 09:30: terminaría 10:15, dentro del descanso

    abrir_edicion(d, agenda)
    seleccionar(d, titulo)
    resultado, texto = intentar_mover(d, sesion, hora)
    assert resultado == 'rechazado', 'Se guardó una presentación que invade el descanso'
    assert 'dentro de la sesión' in texto or 'descanso' in texto.lower()
    rechazo_del_servidor(agenda, titulo, sesion, hora)
    assert sigue_igual(agenda, titulo, antes)
    evidencia()


def test_HU023_CP08_un_autor_no_puede_editar_la_agenda(navegador, evidencia, agenda):
    """CA-172: un usuario que no pertenece al comité científico no puede editar la agenda."""
    d = navegador
    cambiar_usuario(d, 'autor')
    esperar(d, lambda x: 'Cerrar sesión' in body(x))
    ir_a_ruta(d, RUTA)
    esperar(d, lambda x: urlsplit(x.current_url).path != RUTA or 'presentaciones programadas' not in body(x))
    assert not d.find_elements(By.XPATH, '//button[contains(normalize-space(.), "Guardar programación")]')

    _, presentacion = ubicacion(agenda, agenda['titulos']['ia1'])
    respuesta = pedir('PATCH', f'/conferencias/{agenda["id"]}/agenda/presentaciones/{presentacion["id_presentacion"]}/',
                      'autor', 'AUTOR', json={'hora_inicio': presentacion['hora_inicio']})
    assert respuesta.status_code == 403
    evidencia()
