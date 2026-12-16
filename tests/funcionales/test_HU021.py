from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from sgc_helpers import login
from sgc_articulos import ir_a_ruta

COMITE = 'comite@pruebas.co'
COMITE3 = 'comite3@pruebas.co'
COMITE4 = 'comite4@pruebas.co'
LISTA = '/gestion/articulos'
CONFIG = '/configuracion-conferencia'
FIN = 'DOCUMENTOS_FINALES-fin'
INICIO = 'DOCUMENTOS_FINALES-inicio'
BLOQUEO = 'Este artículo no se encuentra habilitado para registrar una nueva revisión final.'
SIN_REVISION = 'Todavía no hay decisiones de revisión final registradas.'
COLOMBIA = timezone(timedelta(hours=-5))


def esperar(d, condicion, timeout=60):
    return WebDriverWait(d, timeout, ignored_exceptions=(NoSuchElementException, StaleElementReferenceException)).until(condicion)


def entrar(d, cuenta=COMITE):
    login(d, cuenta)
    esperar(d, lambda x: 'Cerrar sesión' in x.find_element(By.TAG_NAME, 'body').text)


def texto(d, valor):
    return esperar(d, lambda x: valor in x.find_element(By.TAG_NAME, 'main').text)


def seccion(d, titulo):
    return esperar(d, lambda x: x.find_element(By.XPATH, f'//section[h2[normalize-space(.)="{titulo}"]]'))


def boton(d, nombre):
    return esperar(d, EC.element_to_be_clickable((By.XPATH, f'//button[normalize-space(.)="{nombre}"]')))


def revision(d, numero, desde_lista=False):
    ruta = f'/comite/articulos/{numero}/revision-final'
    if desde_lista:
        ir_a_ruta(d, LISTA)
        esperar(d, EC.element_to_be_clickable((By.CSS_SELECTOR, f'a[href="{ruta}"]'))).click()
    else:
        ir_a_ruta(d, ruta)
    esperar(d, lambda x: urlsplit(x.current_url).path == ruta)
    esperar(d, lambda x: x.find_element(By.XPATH, f'//h1[normalize-space(.)="prueba{numero}"]'))
    seccion(d, 'Historial de revisiones finales')


def sin_revision(d):
    assert SIN_REVISION in seccion(d, 'Historial de revisiones finales').text


def pendiente(d):
    texto(d, 'Estado actual: CON AVAL PARA PRESENTACIÓN')
    sin_revision(d)


def sin_formulario(d):
    assert BLOQUEO in seccion(d, 'Registrar revisión final').text
    assert not d.find_elements(By.ID, 'decision-aval')
    assert not d.find_elements(By.XPATH, '//button[normalize-space(.)="Registrar revisión"]')


def configuracion(d):
    ir_a_ruta(d, CONFIG)
    def seleccionar_qa(x):
        selector = x.find_element(By.ID, 'conferencia-configuracion')
        if not selector.is_enabled():
            return False
        opciones = Select(selector)
        if selector.get_property('value') == '2':
            return True
        opcion = selector.find_element(By.CSS_SELECTOR, 'option[value="2"]')
        if not opcion.is_enabled():
            return False
        try:
            opciones.select_by_value('2')
        except NotImplementedError:
            return False
        return True

    esperar(d, seleccionar_qa, timeout=60)
    texto(d, 'La configuración se aplica únicamente a Conferencia de Pruebas QA')
    esperar(d, lambda x: x.find_element(By.ID, FIN).get_property('value'))
    assert Select(d.find_element(By.ID, 'conferencia-configuracion')).first_selected_option.get_attribute('value') == '2'


def guardar_fin(d, valor):
    campo = d.find_element(By.ID, FIN)
    assert campo.is_enabled()
    # Native setter plus bubbling events for React controlled datetime-local input.
    d.execute_script('''const e=arguments[0], v=arguments[1];
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,v);
        e.dispatchEvent(new Event('input',{bubbles:true}));
        e.dispatchEvent(new Event('change',{bubbles:true}));''', campo, valor)
    assert campo.get_property('value') == valor
    boton(d, 'Guardar fechas límite').click()
    # Verify persistence after navigating away and back; allow save to finish.
    esperar(d, lambda x: x.find_element(By.XPATH, '//button[normalize-space(.)="Guardar fechas límite"]').is_enabled())
    configuracion(d)
    esperar(d, lambda x: x.find_element(By.ID, FIN).get_property('value') == valor)


def fecha_local():
    return datetime.now(COLOMBIA).replace(tzinfo=None, second=0, microsecond=0)


def test_HU021_CP05_plazo_cerrado(navegador, evidencia):
    d = navegador
    entrar(d)
    configuracion(d)
    original = d.find_element(By.ID, FIN).get_property('value')
    inicio = datetime.fromisoformat(d.find_element(By.ID, INICIO).get_property('value'))
    ahora = fecha_local()
    cerrado = ahora - timedelta(minutes=2)
    assert cerrado > inicio, 'No hay intervalo cronológico válido para cerrar el plazo.'
    futuro = max(datetime.fromisoformat(original), ahora + timedelta(days=1))
    restaurar = futuro.isoformat(timespec='minutes')
    try:
        guardar_fin(d, cerrado.isoformat(timespec='minutes'))
        revision(d, 3)
        pendiente(d)
        texto(d, 'PLAZO CERRADO')
        sin_formulario(d)
        evidencia('PLAZO_CERRADO')
    finally:
        configuracion(d)
        guardar_fin(d, restaurar)
        revision(d, 3)
        texto(d, 'PLAZO ABIERTO')
        pendiente(d)
        esperar(d, lambda x: x.find_element(By.ID, 'decision-aval').is_enabled())
        evidencia('PLAZO_RESTABLECIDO')


def abrir_pdf(d, titulo, evidencia, etiqueta):
    bloque = esperar(d, lambda x: x.find_element(By.XPATH, f'//article[h3[normalize-space(.)="{titulo}"]]'))
    enlace = bloque.find_element(By.LINK_TEXT, 'Visualizar PDF')
    assert enlace.get_attribute('href').startswith('https://')
    original = d.current_window_handle
    previas = set(d.window_handles)
    try:
        enlace.click()
        esperar(d, lambda x: len(set(x.window_handles)-previas) == 1)
        d.switch_to.window(next(iter(set(d.window_handles)-previas)))
        esperar(d, lambda x: x.current_url not in ('about:blank', ''))
        assert not d.current_url.startswith('chrome-error:')
        evidencia(etiqueta)
    finally:
        for ventana in set(d.window_handles)-previas:
            d.switch_to.window(ventana)
            d.close()
        d.switch_to.window(original)


def test_HU021_CP01_consulta_documentos(navegador, evidencia):
    d = navegador
    entrar(d)
    revision(d, 3, True)
    pendiente(d)
    texto(d, 'PLAZO ABIERTO')
    evidencia('DOCUMENTOS')
    abrir_pdf(d, 'Versión final del artículo', evidencia, 'PDF_FINAL')
    abrir_pdf(d, 'Cesión de derechos firmada', evidencia, 'PDF_DERECHOS')


def test_HU021_CP02_consulta_aval_favorable_previo(navegador, evidencia):
    d = navegador
    entrar(d)
    ir_a_ruta(d, LISTA)
    enlace = esperar(d, EC.element_to_be_clickable((By.XPATH, '//a[@href="/gestion/articulos?detalle=1" and normalize-space(.)="Ver resultado de publicación"]')))
    enlace.click()
    modal = esperar(d, lambda x: x.find_element(By.CSS_SELECTOR, '[role="dialog"]'))
    esperar(d, lambda x: x.find_element(By.ID, 'titulo-detalle-articulo').text == 'prueba1')
    esperar(d, lambda x: 'Resultado de la revisión final' in x.find_element(By.CSS_SELECTOR, '[role="dialog"]').text)
    t = modal.text
    for esperado in ('CON AVAL PARA PUBLICACIÓN', 'Decisión: Favorable', 'Revisor: Comité Pruebas', 'Entrega 1', 'HU020_version_final.pdf', 'HU020_derechos_prueba.pdf', 'Comentarios: d'):
        assert esperado in t, esperado
    evidencia('RESULTADO_FAVORABLE_PREVIO')


def test_HU021_CP04_revisor_no_autorizado(navegador, evidencia):
    d = navegador
    entrar(d, COMITE4)
    ir_a_ruta(d, '/comite/articulos/3/revision-final')
    # A denied route may render an alert instead of the article page.
    esperar(d, lambda x: x.find_elements(By.ID, 'decision-aval') or x.find_elements(By.CSS_SELECTOR, '[role="alert"]') or BLOQUEO in x.find_element(By.TAG_NAME, 'body').text or 'no autorizado' in x.find_element(By.TAG_NAME, 'body').text.lower() or 'no tienes permiso' in x.find_element(By.TAG_NAME, 'body').text.lower())
    controles = d.find_elements(By.ID, 'decision-aval')
    if controles and controles[0].is_enabled():
        Select(controles[0]).select_by_value('FAVORABLE')
        evidencia('FORMULARIO_NO_AUTORIZADO')
        assert False, 'CA-149: comité 4 puede seleccionar un aval; no se envía para preservar prueba3. Validación del servidor no comprobada.'
    evidencia('ACCESO_RESTRINGIDO')


def test_HU021_CP06_sin_entrega_final(navegador, evidencia):
    d = navegador
    entrar(d)
    revision(d, 2)
    texto(d, 'Estado actual: ACEPTADO')
    texto(d, 'Todavía no existe una entrega final registrada para este artículo.')
    sin_formulario(d)
    sin_revision(d)
    evidencia('SIN_ENTREGA_FINAL')


def test_HU021_CP03_registro_no_favorable(navegador, evidencia):
    d = navegador
    entrar(d, COMITE3)
    revision(d, 3, True)
    pendiente(d)
    texto(d, 'PLAZO ABIERTO')
    comentario = 'HU021-CP03: revisión final no favorable de prueba.'
    Select(esperar(d, lambda x: x.find_element(By.ID, 'decision-aval'))).select_by_value('NO_FAVORABLE')
    d.find_element(By.ID, 'comentarios-revision').send_keys(comentario)
    evidencia('ANTES_REGISTRO')
    boton(d, 'Registrar revisión').click()
    texto(d, 'Revisión final registrada correctamente.')
    evidencia('REGISTRO_NO_FAVORABLE')
    revision(d, 3)
    historial = seccion(d, 'Historial de revisiones finales')
    esperar(d, lambda x: comentario in seccion(x, 'Historial de revisiones finales').text)
    historial = seccion(d, 'Historial de revisiones finales')
    filas = [a for a in historial.find_elements(By.TAG_NAME, 'article') if comentario in a.text]
    assert len(filas) == 1
    assert 'NO FAVORABLE' in filas[0].text.upper().replace('_', ' ')
    assert 'COMITE3 MIEMBRO' in filas[0].text.upper().replace('É', 'E')
    assert 'Estado actual: CON AVAL PARA PUBLICACIÓN' not in d.find_element(By.TAG_NAME, 'main').text
    evidencia('RESULTADO_PERSISTENTE')
