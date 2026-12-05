"""HU-017 · Revisar evaluaciones y registrar decisión del comité.

Requisitos: fixtures `navegador`, `evidencia` en tests/conftest.py y módulos
`sgc_helpers.py`, `sgc_articulos.py` del proyecto de pruebas de HU-016.

PREPARACIÓN MANUAL (no la realiza Selenium):
  prueba1: artículo 1, 2 aceptan / 1 rechaza, decisión ACEPTADO ya registrada, fundamentos 'fd'.
  prueba2: artículo 2, 3 aceptan / 0 rechazan, SIN decisión definitiva.
  prueba3: artículo 3, 1 acepta / 2 rechazan, SIN decisión definitiva.
  prueba4: artículo 4, 0 aceptan / 3 rechazan, decisión RECHAZADO ya registrada.
  prueba5: artículo 5, 1 acepta / 0 rechazan, SIN decisión definitiva.

ATENCIÓN: CP04 y CP05 REGISTRAN decisiones irreversibles. No repetir con
los mismos artículos después de la primera ejecución. CP09 está omitida
hasta confirmar el mecanismo de correos con desarrollo.
"""

import os
from datetime import datetime
from functools import wraps
from pathlib import Path

import pytest
from selenium.common.exceptions import (
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from sgc_helpers import body
from sgc_articulos import cambiar_usuario, ir_a_ruta


COMITE = os.getenv('SGC_HU017_COMITE', 'comite@pruebas.co')
AUTOR = os.getenv('SGC_HU017_AUTOR', 'autor@pruebas.co')
IDS = {i: int(os.getenv(f'SGC_HU017_ID_{i}', str(i))) for i in range(1, 6)}
TITULOS = {i: f'prueba{i}' for i in range(1, 6)}
FUNDAMENTO_ACEPTAR = (
    'El artículo cumple los criterios establecidos y cuenta con tres evaluaciones favorables'
)
FUNDAMENTO_RECHAZAR = (
    'El artículo no cumple los criterios establecidos y presenta dos evaluaciones desfavorables'
)
FUNDAMENTO_PREVIO = os.getenv('SGC_HU017_FUNDAMENTO_PREVIO', 'fd')

ESPERA = 75
ROOT = Path(__file__).resolve().parents[2]
CARPETA_EVIDENCIAS = ROOT / 'evidencias' / 'Sprint_3' / 'HU017'
RESUMEN = 'section[aria-labelledby="titulo-resumen"]'
EVALUACIONES = 'section[aria-labelledby="titulo-evaluaciones"]'
DECISION = 'section[aria-labelledby="titulo-decision"]'


def guardar_evidencia(navegador, etiqueta='EXITO'):
    """Capturas aisladas de HU017, sin cambiar el conftest de otras HU."""
    CARPETA_EVIDENCIAS.mkdir(parents=True, exist_ok=True)
    test = os.getenv('PYTEST_CURRENT_TEST', 'HU017').split(' ')[0].split('::')[-1]
    ahora = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    ruta = CARPETA_EVIDENCIAS / f'{test}_{etiqueta}_{ahora}.png'
    navegador.save_screenshot(str(ruta))
    return ruta


def capturar_fallos(funcion):
    """Captura FALLÓ incluso si el conftest no lo hace en Sprint_3."""
    @wraps(funcion)
    def ejecucion(navegador, evidencia):
        try:
            return funcion(navegador, evidencia)
        except Exception:
            try:
                print('Fallo en:', funcion.__name__)
                print('URL actual:', navegador.current_url)
                print('Texto visible:', body(navegador)[:2400])
                print('Captura:', guardar_evidencia(navegador, 'FALLO'))
            except Exception as error:
                print('No fue posible guardar captura de fallo:', error)
            raise
    return ejecucion


def entrar(navegador, usuario=COMITE):
    cambiar_usuario(navegador, usuario)
    WebDriverWait(navegador, ESPERA).until(lambda d: 'Cerrar sesión' in body(d))


def navegar(navegador, ruta):
    """Usa la navegación SPA que ya funciona en el proyecto de HU016."""
    ir_a_ruta(navegador, ruta)


def seccion(navegador, selector):
    return navegador.find_element(By.CSS_SELECTOR, selector)


def esperar_revisiones(navegador, numero, cantidad=3):
    """Espera datos de React/API, no solo el título de la pantalla."""
    titulo = TITULOS[numero]
    esperado = f'{cantidad} / 3'

    def disponible(d):
        try:
            r = seccion(d, RESUMEN).text
            e = seccion(d, EVALUACIONES)
            tarjetas = e.find_elements(By.CSS_SELECTOR, 'article')
            d_seccion = seccion(d, DECISION)
            return (
                titulo.lower() in body(d).lower()
                and esperado in r
                and len(tarjetas) == cantidad
                and d_seccion.is_displayed()
            )
        except (NoSuchElementException, StaleElementReferenceException):
            return False

    try:
        WebDriverWait(navegador, ESPERA, poll_frequency=0.4).until(disponible)
    except TimeoutException:
        print('No se cargaron las evaluaciones esperadas de', titulo)
        print(body(navegador)[:3000])
        raise


def abrir_revisiones(navegador, numero, usuario=COMITE, cantidad=3):
    entrar(navegador, usuario)
    navegar(navegador, f'/comite/articulos/{IDS[numero]}/evaluaciones')
    esperar_revisiones(navegador, numero, cantidad)


def verificar_resumen(navegador, cantidad, aceptan, rechazan, mayoria):
    r = seccion(navegador, RESUMEN)
    texto = r.text
    assert f'{cantidad} / 3' in texto, f'Recuento de evaluaciones incorrecto: {texto}'
    assert f'{aceptan} – {rechazan}' in texto, f'Recuento de votos incorrecto: {texto}'
    assert 'Aceptan – Rechazan' in texto, f'No se indica el sentido del conteo: {texto}'
    assert 'Resultado según mayoría' in texto, f'No se indica la mayoría: {texto}'
    assert mayoria in texto, f'Mayoría incorrecta: {texto}'


def verificar_tarjetas(navegador, decisiones):
    tarjetas = seccion(navegador, EVALUACIONES).find_elements(By.CSS_SELECTOR, 'article')
    assert len(tarjetas) == len(decisiones), f'Se esperaban {len(decisiones)} evaluaciones, hay {len(tarjetas)}'
    observadas = []
    for i, tarjeta in enumerate(tarjetas, 1):
        texto = tarjeta.text
        assert f'Evaluación {i}' in texto, f'Falta etiqueta de evaluación {i}: {texto}'
        for campo in ('Originalidad', 'Rigor metodológico', 'Claridad y organización', 'Relevancia'):
            assert campo in texto, f'Falta {campo} en evaluación {i}'
        assert texto.count('/5') == 4, f'Faltan las cuatro calificaciones en evaluación {i}'
        # Etiqueta de decisión, no buscar ACEPTAR dentro de los comentarios.
        etiqueta = tarjeta.find_element(By.CSS_SELECTOR, 'h3 + span').text.strip()
        observadas.append(etiqueta)
        assert tarjeta.find_elements(By.CSS_SELECTOR, 'p.whitespace-pre-wrap'), (
            f'No se encontró el elemento de comentarios en evaluación {i}'
        )
    assert sorted(observadas) == sorted(decisiones), (
        f'Decisiones inesperadas: {observadas}, esperadas {decisiones}'
    )
    return observadas


def verificar_decision_guardada(navegador, estado, fundamentos):
    def registrada(d):
        try:
            sector = seccion(d, DECISION)
            texto = sector.text
            return (
                estado in texto
                and 'Fundamentos' in texto
                and fundamentos in texto
                and 'Registrada el' in texto
                and not sector.find_elements(By.CSS_SELECTOR, 'form')
            )
        except (NoSuchElementException, StaleElementReferenceException):
            return False
    WebDriverWait(navegador, ESPERA, poll_frequency=0.4).until(registrada)
    return seccion(navegador, DECISION).text


def registrar_decision(navegador, numero, estado, fundamento):
    """Comprueba prerrequisitos antes de escribir: evita envíos duplicados."""
    abrir_revisiones(navegador, numero)
    verificar_resumen(navegador, 3, 3 if estado == 'ACEPTADO' else 1,
                      0 if estado == 'ACEPTADO' else 2, estado)
    sector = seccion(navegador, DECISION)
    if not sector.find_elements(By.CSS_SELECTOR, 'form'):
        pytest.fail(
            f'{TITULOS[numero]} ya tiene decisión registrada o no permite decidir. '
            'CP04/CP05 modifican datos reales; prepara un artículo nuevo sin decisión '
            'antes de repetir estas pruebas.'
        )
    caja = WebDriverWait(navegador, ESPERA).until(
        EC.visibility_of_element_located((By.ID, 'fundamentos'))
    )
    assert not caja.get_attribute('value'), 'El formulario contiene fundamentos anteriores inesperados'
    caja.send_keys(fundamento)
    assert caja.get_attribute('value') == fundamento
    guardar_evidencia(navegador, 'ANTES_DE_REGISTRAR')
    boton = WebDriverWait(navegador, ESPERA).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, f'{DECISION} button[type="submit"]'))
    )
    boton.click()
    # Se exige el estado PERSISTIDO en la sección final, no basta con el resumen,
    # que ya indicaba la mayoría antes de registrar la decisión.
    verificar_decision_guardada(navegador, estado, fundamento)
    guardar_evidencia(navegador, 'DECISION_REGISTRADA')
    # Salir y volver a consultar: comprueba persistencia tras otra lectura a la API.
    navegar(navegador, '/gestion/articulos')
    navegar(navegador, f'/comite/articulos/{IDS[numero]}/evaluaciones')
    esperar_revisiones(navegador, numero)
    verificar_decision_guardada(navegador, estado, fundamento)
    guardar_evidencia(navegador, 'PERSISTENCIA')


def esperar_autor(navegador, numero, estado):
    ruta = f'/autor/articulos/{IDS[numero]}/retroalimentacion'
    navegar(navegador, ruta)

    def lista(d):
        try:
            texto = body(d)
            return (TITULOS[numero] in texto.lower()
                    and 'Decisión final' in texto
                    and 'Historial de versiones y comentarios' in texto
                    and estado in seccion(d, 'main section').text)
        except (NoSuchElementException, StaleElementReferenceException):
            return False

    WebDriverWait(navegador, ESPERA, poll_frequency=0.4).until(lista)


def comprobar_anonimato(navegador):
    # Excluir header/nav; comprobar solo contenido de retroalimentación del autor.
    contenido = navegador.find_element(By.TAG_NAME, 'main').text.lower()
    prohibidos = (
        'comite@pruebas.co', 'comite2@pruebas.co', 'comite3@pruebas.co',
        'comité pruebas 1', 'comité pruebas 2', 'comité pruebas 3',
        'nombre del evaluador', 'correo del evaluador',
    )
    for dato in prohibidos:
        assert dato not in contenido, f'Se expuso un dato identificativo: {dato}'
    # Anonimato no implica ocultar las evaluaciones: deben permanecer visibles.
    assert all(f'evaluación {i}' in contenido for i in (1, 2, 3)), (
        'Falta alguna evaluación anónima en el historial'
    )


# ----- Consultas: no modifican el estado de los artículos -----

@capturar_fallos
def test_hu017_cp01_consultar_tres_evaluaciones(navegador, evidencia):
    abrir_revisiones(navegador, 2)
    verificar_tarjetas(navegador, ['ACEPTAR'] * 3)
    verificar_resumen(navegador, 3, 3, 0, 'ACEPTADO')
    guardar_evidencia(navegador)


@capturar_fallos
def test_hu017_cp02_mayoria_favorable(navegador, evidencia):
    for numero, votos in ((1, ['ACEPTAR', 'ACEPTAR', 'RECHAZAR']),
                          (2, ['ACEPTAR', 'ACEPTAR', 'ACEPTAR'])):
        abrir_revisiones(navegador, numero)
        verificar_resumen(navegador, 3, votos.count('ACEPTAR'), votos.count('RECHAZAR'), 'ACEPTADO')
        verificar_tarjetas(navegador, votos)
        guardar_evidencia(navegador, f'{TITULOS[numero]}_MAYORIA')


@capturar_fallos
def test_hu017_cp03_mayoria_desfavorable(navegador, evidencia):
    for numero, votos in ((3, ['ACEPTAR', 'RECHAZAR', 'RECHAZAR']),
                          (4, ['RECHAZAR', 'RECHAZAR', 'RECHAZAR'])):
        abrir_revisiones(navegador, numero)
        verificar_resumen(navegador, 3, votos.count('ACEPTAR'), votos.count('RECHAZAR'), 'RECHAZADO')
        verificar_tarjetas(navegador, votos)
        guardar_evidencia(navegador, f'{TITULOS[numero]}_MAYORIA')


@capturar_fallos
def test_hu017_cp07_evaluaciones_incompletas(navegador, evidencia):
    abrir_revisiones(navegador, 5, cantidad=1)
    verificar_resumen(navegador, 1, 1, 0, 'Sin mayoría')
    verificar_tarjetas(navegador, ['ACEPTAR'])
    decision = seccion(navegador, DECISION)
    assert 'Aún no se puede registrar la decisión' in decision.text
    assert 'se necesitan las 3 evaluaciones originales; hay 1.' in decision.text
    assert not decision.find_elements(By.CSS_SELECTOR, 'form'), 'Se mostró el formulario sin tres evaluaciones'
    assert not decision.find_elements(By.CSS_SELECTOR, 'button[type="submit"]'), 'Se permite registrar decisión incompleta'
    guardar_evidencia(navegador)


@capturar_fallos
def test_hu017_cp08_autor_sin_permisos(navegador, evidencia):
    """Verifica que el autor sea redirigido y no vea información del comité."""
    from urllib.parse import urlsplit

    entrar(navegador, AUTOR)

    def ruta_actual(d):
        return urlsplit(d.current_url).path.rstrip('/').lower()

    WebDriverWait(navegador, ESPERA, poll_frequency=0.4).until(
        lambda d: ruta_actual(d) == '/autor'
        and 'panel de autor' in d.find_element(By.TAG_NAME, 'main').text.lower(),
        'No se confirmó la sesión inicial del autor.',
    )
    print('CP08: sesión de autor confirmada.')

    ruta = f'/comite/articulos/{IDS[5]}/evaluaciones'
    print('CP08: intentando acceder a:', ruta)

    # Navegación SPA, sin recargar el documento ni cerrar Chrome.
    navegador.execute_script("""
        window.history.pushState({}, '', arguments[0]);
        window.dispatchEvent(new PopStateEvent('popstate'));
    """, ruta)

    # Comprobar exclusivamente URL y contenido VISIBLE del panel: los selectores
    # generales sobre el DOM pueden encontrar elementos ocultos de la SPA.
    WebDriverWait(navegador, 25, poll_frequency=0.4).until(
        lambda d: ruta_actual(d) == '/autor'
        and 'panel de autor' in d.find_element(By.TAG_NAME, 'main').text.lower(),
        'No se confirmó la redirección al panel del autor.',
    )

    texto_main = navegador.find_element(By.TAG_NAME, 'main').text.lower()
    prohibidos = (
        'resumen de evaluaciones originales',
        'evaluaciones de la versión original',
        'fundamentos de la decisión',
        'registrar decisión',
        'evaluaciones recibidas',
    )
    encontrados = [frase for frase in prohibidos if frase in texto_main]
    assert not encontrados, (
        f'El autor visualiza información protegida del comité: {encontrados}'
    )
    assert ruta_actual(navegador) == '/autor', (
        f'El autor no terminó en su panel: {navegador.current_url}'
    )

    print('CP08 PASSED: acceso restringido; URL final:', navegador.current_url)
    guardar_evidencia(navegador, 'ACCESO_RESTRINGIDO')


# ----- Decisiones definitivas: modifican datos persistentes -----

@capturar_fallos
def test_hu017_cp04_registrar_aceptacion(navegador, evidencia):
    registrar_decision(navegador, 2, 'ACEPTADO', FUNDAMENTO_ACEPTAR)


@capturar_fallos
def test_hu017_cp05_registrar_rechazo(navegador, evidencia):
    registrar_decision(navegador, 3, 'RECHAZADO', FUNDAMENTO_RECHAZAR)


# ----- Consultas posteriores -----

@capturar_fallos
def test_hu017_cp06_consultar_decision_guardada(navegador, evidencia):
    abrir_revisiones(navegador, 1)
    verificar_resumen(navegador, 3, 2, 1, 'ACEPTADO')
    verificar_decision_guardada(navegador, 'ACEPTADO', FUNDAMENTO_PREVIO)
    guardar_evidencia(navegador, 'PRIMERA_CONSULTA')
    navegar(navegador, '/gestion/articulos')
    navegar(navegador, f'/comite/articulos/{IDS[1]}/evaluaciones')
    esperar_revisiones(navegador, 1)
    verificar_decision_guardada(navegador, 'ACEPTADO', FUNDAMENTO_PREVIO)
    guardar_evidencia(navegador, 'SEGUNDA_CONSULTA')


@capturar_fallos
def test_hu017_cp10_autor_consulta_anonima(navegador, evidencia):
    entrar(navegador, AUTOR)
    esperar_autor(navegador, 1, 'ACEPTADO')
    contenido = navegador.find_element(By.TAG_NAME, 'main').text
    assert 'Decisión final' in contenido
    assert 'Fundamentos' in contenido and FUNDAMENTO_PREVIO in contenido
    assert '3 / 3' in contenido and '2 – 1' in contenido
    assert 'Historial de versiones y comentarios' in contenido
    comprobar_anonimato(navegador)
    guardar_evidencia(navegador)


# ----- Notificaciones: pendiente de confirmar la implementación -----

@pytest.mark.skip(reason=(
    'CP09 pendiente: desarrollo debe confirmar mecanismo de envío, '
    'destinatarios y consulta del registro de notificaciones.'
))
def test_hu017_cp09_notificaciones(navegador, evidencia):
    """CA-120C: correo ACEPTADO/RECHAZADO y registro consultable."""
    pass
