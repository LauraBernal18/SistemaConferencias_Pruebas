"""HU-022 - Generar agenda del evento.

Como miembro del comité científico, quiero generar la agenda de la conferencia organizando las
presentaciones en sesiones y salas, según los horarios y las duraciones configurados para el evento.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos líneas temáticas, cuatro
artículos con aval para presentación y uno sin aval, y la configuración de la agenda
(2 días, 08:00 a 12:00, presentaciones de 45 minutos, 2 salas y un descanso de 10:00 a 10:30).

Las pruebas se ejecutan en orden: CP02 genera la propuesta desde la interfaz y CP09 la publica.
Matriz: HU-022 - DISEÑO DE PRUEBA (MT - HU022).
"""
from datetime import datetime
from urllib.parse import urlsplit

import pytest
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from sgc_articulos import cambiar_usuario, ir_a_ruta
from sgc_flujo import (
    AUTOR2, articulos_con_aval, configurar_agenda, consultar_agenda, crear_conferencia, id_corto,
    pedir,
)
from sgc_helpers import body

RUTA = '/gestion/agenda'
COMITE = 'comite@pruebas.co'
ESPERA = 90

IA = 'Inteligencia artificial'
IS = 'Ingeniería de software'
INICIO_JORNADA, FIN_JORNADA = '08:00', '12:00'
DESCANSO = ('10:00', '10:30')
DURACION = 45
SALAS = ['Sala A', 'Sala B']


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def agenda():
    """Conferencia nueva con artículos listos para programar y la agenda configurada."""
    clave = id_corto()
    conf = crear_conferencia('Agenda QA HU022', [IA, IS])
    lineas = conf['lineas']
    titulos = {
        'ia1': f'HU022 {clave} Redes neuronales para clasificar textos',
        'ia2': f'HU022 {clave} Aprendizaje por refuerzo en robots',
        'is1': f'HU022 {clave} Pruebas automatizadas con Selenium',
        'is2': f'HU022 {clave} Arquitectura de microservicios',
        'sin_aval': f'HU022 {clave} Articulo sin aval para presentacion',
    }
    ids = articulos_con_aval(
        conf['id_conferencia'],
        [(titulos['ia1'], lineas[IA], 'autor'),
         (titulos['ia2'], lineas[IA], 'autor'),
         (titulos['is1'], lineas[IS], AUTOR2),
         (titulos['is2'], lineas[IS], 'autor')],
        sin_aval=[(titulos['sin_aval'], lineas[IA], 'autor')],
    )
    configurar_agenda(conf['id_conferencia'], {
        'dias': [conf['fecha_inicio'], conf['fecha_fin']],
        'hora_inicio_jornada': INICIO_JORNADA, 'hora_fin_jornada': FIN_JORNADA,
        'duracion_presentacion_minutos': DURACION,
        'salas': [{'nombre': SALAS[0], 'capacidad': 40}, {'nombre': SALAS[1], 'capacidad': 30}],
        'descansos': [{'nombre': 'Café', 'hora_inicio': DESCANSO[0], 'duracion_minutos': 30}],
    })
    return {
        'id': conf['id_conferencia'], 'nombre': conf['nombre'], 'dias': [conf['fecha_inicio'], conf['fecha_fin']],
        'titulos': titulos, 'ids': ids,
        'linea_de': {titulos['ia1']: IA, titulos['ia2']: IA, titulos['is1']: IS, titulos['is2']: IS},
        'con_aval': [titulos[k] for k in ('ia1', 'ia2', 'is1', 'is2')],
    }


# ─────────────── utilidades ───────────────

def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def abrir_generacion(driver, agenda, usuario=COMITE):
    """Inicia sesión, abre «Generar agenda» y elige la conferencia de la prueba."""
    cambiar_usuario(driver, usuario)
    esperar(driver, lambda d: 'Cerrar sesión' in body(d))
    ir_a_ruta(driver, RUTA)
    selector = esperar(driver, EC.element_to_be_clickable((By.ID, 'conferencia-agenda')))
    esperar(driver, lambda d: d.find_elements(
        By.CSS_SELECTOR, f'#conferencia-agenda option[value="{agenda["id"]}"]'),
        'La conferencia de la prueba no aparece en el selector')
    Select(selector).select_by_value(str(agenda['id']))
    esperar(driver, lambda d: 'Estado de la agenda' in body(d) and 'Cargando' not in body(d))
    # El botón de generar sigue deshabilitado mientras la página carga la configuración guardada
    # (en Render puede tardar varios segundos): se espera a que se habilite o a que la agenda ya esté publicada.
    esperar(driver, lambda d: 'Agenda ya publicada' in body(d) or any(
        b.is_enabled() for b in d.find_elements(By.XPATH, '//button[normalize-space(.)="Generar propuesta de agenda"]')),
        'El botón «Generar propuesta de agenda» no se habilitó')


def boton(driver, texto):
    return esperar(driver, EC.presence_of_element_located(
        (By.XPATH, f'//button[normalize-space(.)="{texto}"]')))


def lista_de(driver, id_titulo):
    seccion = driver.find_element(By.XPATH, f'//section[@aria-labelledby="{id_titulo}"]')
    return [li.text.strip() for li in seccion.find_elements(By.TAG_NAME, 'li')], seccion.text


def mostrar(driver, xpath):
    """Desplaza la página hasta el elemento para que quede en la captura de evidencia."""
    elementos = driver.find_elements(By.XPATH, xpath)
    if elementos:
        driver.execute_script('arguments[0].scrollIntoView({block: "start"});', elementos[0])


DIA_1 = '//section[@aria-label="Día 1"]'
RESULTADO = '//section[@aria-labelledby="titulo-propuesta"]'


def generar_si_falta(driver, agenda):
    """Las pruebas después de CP02 necesitan la propuesta; si no existe, se genera desde la interfaz."""
    if consultar_agenda(agenda['id']).get('total_presentaciones', 0) == 0:
        boton(driver, 'Generar propuesta de agenda').click()
        esperar(driver, lambda d: 'Propuesta de agenda generada correctamente.' in body(d))
    esperar(driver, lambda d: d.find_elements(By.CSS_SELECTOR, 'section[aria-label^="Día"] article li'))


def hora(texto):
    return datetime.strptime(texto.strip(), '%H:%M').time()


def rango(texto):
    inicio, fin = [parte.strip() for parte in texto.replace('–', '-').split('-')]
    return hora(inicio), hora(fin)


def minutos(valor):
    return valor.hour * 60 + valor.minute


def se_cruzan(a, b):
    return minutos(a[0]) < minutos(b[1]) and minutos(b[0]) < minutos(a[1])


def agenda_en_pantalla(driver):
    """Lee la propuesta tal como la muestra la interfaz:
    [{'dia', 'sala', 'linea', 'sesion': (ini, fin), 'duracion', 'presentaciones': [(ini, fin, titulo)]}]"""
    sesiones = []
    for dia in driver.find_elements(By.CSS_SELECTOR, 'section[aria-label^="Día"]'):
        etiqueta = dia.get_attribute('aria-label')
        for articulo in dia.find_elements(By.TAG_NAME, 'article'):
            lineas = [l.strip() for l in articulo.text.splitlines() if l.strip()]
            sala = articulo.find_element(By.TAG_NAME, 'h4').text.strip()
            linea = next(l for l in lineas if l.startswith('Línea temática:')).split(':', 1)[1].strip()
            sesion = next(rango(l) for l in lineas if '–' in l and len(l) <= 13)
            duracion = next(l for l in lineas if l.endswith(' min'))
            presentaciones = []
            for li in articulo.find_elements(By.TAG_NAME, 'li'):
                partes = [p.strip() for p in li.text.splitlines() if p.strip()]
                horario = next(p for p in partes if '–' in p)
                titulo = next(p for p in partes if p.startswith('HU022'))
                presentaciones.append((*rango(horario), titulo))
            sesiones.append({'dia': etiqueta, 'sala': sala, 'linea': linea, 'sesion': sesion,
                             'duracion': duracion, 'presentaciones': presentaciones})
    return sesiones


def todas_las_presentaciones(sesiones):
    return [(s['dia'], s['sala'], ini, fin, titulo)
            for s in sesiones for ini, fin, titulo in s['presentaciones']]


# ─────────────── casos de prueba ───────────────

def test_HU022_CP01_comite_inicia_la_generacion(navegador, evidencia, agenda):
    """CA-155, CA-163: el comité accede a la generación de la agenda de la conferencia."""
    d = navegador
    abrir_generacion(d, agenda)

    assert urlsplit(d.current_url).path == RUTA
    generar = boton(d, 'Generar propuesta de agenda')
    assert generar.is_enabled()
    texto = body(d)
    assert 'Generar agenda' in texto or 'Iniciar propuesta' in texto
    assert 'Sin propuesta generada' in texto
    assert not d.find_elements(By.CSS_SELECTOR, 'section[aria-label^="Día"] article li')
    evidencia()


def test_HU022_CP02_genera_propuesta_solo_con_articulos_con_aval(navegador, evidencia, agenda):
    """CA-156, CA-162, CA-164D: se genera la propuesta con los artículos con aval para presentación,
    sin usar el apoyo inteligente."""
    d = navegador
    abrir_generacion(d, agenda)

    apoyo = d.find_elements(By.XPATH, '//section[.//h3[@id="titulo-apoyo"]]//input[@type="checkbox"]')
    assert not apoyo or not apoyo[0].is_selected(), 'El apoyo inteligente debe estar desactivado'

    boton(d, 'Generar propuesta de agenda').click()
    esperar(d, lambda x: 'Propuesta de agenda generada correctamente.' in body(x),
            'No apareció el mensaje de propuesta generada')

    # Los cuatro artículos con aval se consideran: quedan asignados o en la lista de pendientes.
    asignados, _ = lista_de(d, 'titulo-asignados')
    pendientes, _ = lista_de(d, 'titulo-pendientes')
    considerados = asignados + [p.splitlines()[0] for p in pendientes]
    assert sorted(considerados) == sorted(agenda['con_aval'])
    assert asignados, 'La propuesta no asignó ningún artículo'
    assert agenda['titulos']['sin_aval'] not in body(d), 'Un artículo sin aval quedó en la propuesta'
    mostrar(d, RESULTADO)
    evidencia()


def test_HU022_CP03_cada_sesion_agrupa_una_sola_linea(navegador, evidencia, agenda):
    """CA-157, CA-161: la agenda muestra los artículos organizados por línea temática."""
    d = navegador
    abrir_generacion(d, agenda)
    generar_si_falta(d, agenda)
    mostrar(d, DIA_1)

    sesiones = agenda_en_pantalla(d)
    assert sesiones, 'La propuesta no muestra sesiones'
    for sesion in sesiones:
        for _, _, titulo in sesion['presentaciones']:
            assert agenda['linea_de'][titulo] == sesion['linea'], (
                f'«{titulo}» está en una sesión de «{sesion["linea"]}»')
    lineas_programadas = {s['linea'] for s in sesiones if s['presentaciones']}
    assert lineas_programadas == {IA, IS}
    evidencia()


def test_HU022_CP04_dias_de_la_conferencia_y_salas_simultaneas(navegador, evidencia, agenda):
    """CA-158, CA-164A: la agenda usa los días de la conferencia y programa salas a la vez."""
    d = navegador
    abrir_generacion(d, agenda)
    generar_si_falta(d, agenda)
    mostrar(d, DIA_1)

    dias = [s.get_attribute('aria-label') for s in d.find_elements(By.CSS_SELECTOR, 'section[aria-label^="Día"]')]
    assert dias == ['Día 1', 'Día 2']
    datos = consultar_agenda(agenda['id'])
    assert [dia['fecha'] for dia in datos['dias']] == agenda['dias']

    sesiones = [s for s in agenda_en_pantalla(d) if s['presentaciones']]
    assert {s['sala'] for s in sesiones} == set(SALAS), 'La propuesta no usa las dos salas'
    simultaneas = [
        (a, b) for i, a in enumerate(sesiones) for b in sesiones[i + 1:]
        if a['dia'] == b['dia'] and a['sala'] != b['sala'] and se_cruzan(a['sesion'], b['sesion'])
    ]
    assert simultaneas, 'No hay sesiones simultáneas en salas diferentes'
    evidencia()


def test_HU022_CP05_sin_conflictos_de_horario(navegador, evidencia, agenda):
    """CA-159, CA-160: los artículos quedan en horarios disponibles, sin cruces de sala,
    sin presentaciones repetidas y sin un autor en dos presentaciones al mismo tiempo."""
    d = navegador
    abrir_generacion(d, agenda)
    generar_si_falta(d, agenda)
    mostrar(d, DIA_1)

    presentaciones = todas_las_presentaciones(agenda_en_pantalla(d))
    titulos = [p[4] for p in presentaciones]
    assert len(titulos) == len(set(titulos)), 'Hay una presentación repetida'

    for i, a in enumerate(presentaciones):
        for b in presentaciones[i + 1:]:
            if a[0] == b[0] and a[1] == b[1]:
                assert not se_cruzan(a[2:4], b[2:4]), f'Cruce en {a[1]}: «{a[4]}» y «{b[4]}»'

    # Autor de cada artículo según la agenda guardada (el autor de prueba tiene tres artículos)
    autores = {}
    for dia in consultar_agenda(agenda['id'])['dias']:
        for sesion in dia['sesiones']:
            for p in sesion['presentaciones']:
                autores[p['articulo']['titulo']] = {a['email'] for a in p['articulo']['autores']}
    for i, a in enumerate(presentaciones):
        for b in presentaciones[i + 1:]:
            comparten = autores[a[4]] & autores[b[4]]
            if a[0] == b[0] and comparten:
                assert not se_cruzan(a[2:4], b[2:4]), (
                    f'{comparten} presenta al mismo tiempo «{a[4]}» y «{b[4]}»')

    # CA-159: hay horario libre de sobra (2 días, 2 salas), así que ningún artículo debe quedar sin ubicar.
    sin_ubicar = consultar_agenda(agenda['id'])['articulos_pendientes']
    assert sorted(titulos) == sorted(agenda['con_aval']), (
        'Quedaron artículos sin ubicar aunque hay horario disponible: '
        + '; '.join(f"«{a['titulo']}» ({a['motivo']})" for a in sin_ubicar))
    evidencia()


def test_HU022_CP06_presentaciones_de_45_minutos(navegador, evidencia, agenda):
    """CA-164B: las presentaciones duran los 45 minutos configurados."""
    d = navegador
    abrir_generacion(d, agenda)
    generar_si_falta(d, agenda)
    mostrar(d, DIA_1)

    sesiones = [s for s in agenda_en_pantalla(d) if s['presentaciones']]
    for sesion in sesiones:
        assert sesion['duracion'].endswith(f'{DURACION} min'), sesion['duracion']
        for inicio, fin, titulo in sesion['presentaciones']:
            assert minutos(fin) - minutos(inicio) == DURACION, f'«{titulo}» no dura {DURACION} minutos'
    evidencia()


def test_HU022_CP07_respeta_horario_y_descansos(navegador, evidencia, agenda):
    """CA-164C: ninguna presentación queda fuera de la jornada ni dentro del descanso."""
    d = navegador
    abrir_generacion(d, agenda)
    generar_si_falta(d, agenda)
    mostrar(d, DIA_1)

    # Cada día muestra el bloque de descanso configurado. El formulario de la página no tiene campo
    # de nombre para los descansos, así que al guardar desde la interfaz el bloque queda como «Descanso».
    for dia in d.find_elements(By.CSS_SELECTOR, 'section[aria-label^="Día"]'):
        assert f'{DESCANSO[0]} – {DESCANSO[1]}' in dia.text, 'No se muestra el descanso de 10:00 a 10:30'
        assert 'Café' in dia.text or 'Descanso' in dia.text

    jornada = (hora(INICIO_JORNADA), hora(FIN_JORNADA))
    descanso = (hora(DESCANSO[0]), hora(DESCANSO[1]))
    for _, sala, inicio, fin, titulo in todas_las_presentaciones(agenda_en_pantalla(d)):
        assert minutos(jornada[0]) <= minutos(inicio) and minutos(fin) <= minutos(jornada[1]), (
            f'«{titulo}» queda fuera de la jornada')
        assert not se_cruzan((inicio, fin), descanso), f'«{titulo}» se cruza con el descanso'
    evidencia()


def test_HU022_CP08_un_autor_no_puede_generar_la_agenda(navegador, evidencia, agenda):
    """Restricción: solo el comité (o el administrador) genera la agenda."""
    d = navegador
    cambiar_usuario(d, 'autor')
    esperar(d, lambda x: 'Cerrar sesión' in body(x))
    ir_a_ruta(d, RUTA)
    esperar(d, lambda x: urlsplit(x.current_url).path != RUTA or 'Generar propuesta' not in body(x))
    assert not d.find_elements(By.XPATH, '//button[normalize-space(.)="Generar propuesta de agenda"]')

    respuesta = pedir('POST', f'/conferencias/{agenda["id"]}/generar-agenda/', 'autor', 'AUTOR', json={})
    assert respuesta.status_code == 403
    evidencia()


def test_HU022_CP09_publica_la_agenda_y_queda_editable(navegador, evidencia, agenda):
    """CA-163, CA-164: el comité revisa, aprueba y publica la propuesta; después puede editarla.
    Se ejecuta de último porque la publicación no se puede deshacer."""
    d = navegador
    abrir_generacion(d, agenda)
    generar_si_falta(d, agenda)

    publicar = boton(d, 'Aprobar y publicar agenda')
    esperar(d, lambda x: publicar.is_enabled(), 'El botón de publicar no se habilitó')
    publicar.click()
    alerta = esperar(d, EC.alert_is_present())
    assert 'publicar' in alerta.text.lower()
    alerta.accept()
    esperar(d, lambda x: 'Agenda publicada' in body(x), 'La agenda no quedó publicada')
    assert consultar_agenda(agenda['id'])['agenda_publicada'] is True

    editar = esperar(d, EC.element_to_be_clickable((By.XPATH, '//a[normalize-space(.)="Editar agenda"]')))
    editar.click()
    esperar(d, lambda x: urlsplit(x.current_url).path == '/gestion/agenda/editar')
    evidencia()
