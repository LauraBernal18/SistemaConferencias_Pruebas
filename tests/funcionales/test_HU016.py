# HU-016 · Registrar evaluación de artículo · HU016-CP01 a HU016-CP18.
# Ejecutar en el entorno QA. Esperas explícitas para carga asíncrona. Los casos CP05 y CP06 REGISTRAN evaluaciones reales.
# No repetir con las mismas cuentas y artículos después de entregar las evaluaciones.
# Convención existente: fixtures navegador y evidencia, y helpers sgc_helpers/sgc_articulos.

import os
from datetime import datetime
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.common.exceptions import StaleElementReferenceException

from sgc_helpers import BASE, body, login
from sgc_articulos import cambiar_usuario, ir_a_ruta

COMITE = 'comite@pruebas.co'
COMITE_SIN_ASIGNACION = 'comite4@pruebas.co'
AUTOR = 'autor@pruebas.co'
ARTICULO_ACEPTAR = 'prueba1'
ARTICULO_RECHAZAR = 'prueba art'
ARTICULO_PENDIENTE = 'prueba2'
ARTICULO_PENDIENTE_2 = 'prueba art 2'
ID_ACEPTAR = 1
ID_RECHAZAR = 3
ID_PENDIENTE = 2

# Evita inscribir dos veces la misma evaluación durante una corrida.
REGISTROS = {}
ROOT = Path(__file__).resolve().parents[2]
CARPETA_EVIDENCIAS = ROOT / 'evidencias' / 'Sprint_3' / 'HU016'
ESPERA = 75


def guardar_evidencia(navegador, evidencia, etiqueta='EXITO'):
    """Garantiza evidencias en sprint_3/HU016 sin depender del conftest."""
    CARPETA_EVIDENCIAS.mkdir(parents=True, exist_ok=True)
    prueba = os.getenv('PYTEST_CURRENT_TEST', 'HU016').split(' ')[0].split('::')[-1]
    instante = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    navegador.save_screenshot(str(CARPETA_EVIDENCIAS / f'{prueba}_{etiqueta}_{instante}.png'))
    evidencia(etiqueta)  # conserva también el mecanismo de evidencias existente


def entrar(navegador, usuario=COMITE):
    cambiar_usuario(navegador, usuario)
    WebDriverWait(navegador, 45).until(lambda d: 'Cerrar sesión' in body(d))


def navegar(navegador, ruta, titulo=None):
    # React SPA de Vercel: navegación interna sin forzar recargas directas.
    ir_a_ruta(navegador, ruta)
    if titulo:
        WebDriverWait(navegador, 45).until(lambda d: titulo in body(d))


def esperar_tabla(navegador, titulos=None, estado=None, minimo=None, timeout=ESPERA):
    """Espera los datos reales (no solo el encabezado o el estado de un filtro)."""
    titulos = {x.lower() for x in (titulos or [])}

    def cargada(d):
        try:
            elementos = d.find_elements(By.CSS_SELECTOR, 'table tbody tr')
            observados = {
                f.find_element(By.CSS_SELECTOR, 'td:first-child').text.strip().lower()
                for f in elementos
            }
            if titulos and not titulos.issubset(observados):
                return False
            if minimo is not None and len(observados) < minimo:
                return False
            if estado and elementos and not all(estado in f.text for f in elementos):
                return False
            return observados if observados else (not titulos and minimo in (None, 0))
        except StaleElementReferenceException:
            return False

    try:
        return WebDriverWait(navegador, timeout, poll_frequency=0.4).until(cargada)
    except Exception:
        print('URL actual:', navegador.current_url)
        print('Texto visible:', body(navegador)[:2800])
        print('Filas encontradas:', filas(navegador))
        raise


def mis_evaluaciones(navegador, usuario=COMITE, esperados=None):
    entrar(navegador, usuario)
    navegar(navegador, '/comite/evaluaciones', 'Artículos por evaluar')
    if esperados:
        esperar_tabla(navegador, titulos=esperados)
    elif usuario == COMITE_SIN_ASIGNACION:
        WebDriverWait(navegador, ESPERA).until(lambda d:
            'no tienes artículos' in body(d).lower()
            or 'aún no tiene artículos' in body(d).lower()
            or 'no tienes artículos asignados' in body(d).lower())
    else:
        # Cuenta con asignaciones: esperar las filas de la API.
        esperar_tabla(navegador, minimo=1)


def pulsar_filtro(navegador, nombre, esperados=None):
    xpath = ('//div[@role="group" and @aria-label="Filtrar por estado de la asignación"]'
             f'//button[normalize-space()="{nombre}"]')
    boton = WebDriverWait(navegador, ESPERA).until(
        EC.element_to_be_clickable((By.XPATH, xpath)))
    boton.click()
    WebDriverWait(navegador, ESPERA).until(
        lambda d: d.find_element(By.XPATH, xpath).get_attribute('aria-pressed') == 'true')
    if esperados:
        esperar_tabla(navegador, titulos=esperados)


def filas(navegador):
    return [f.text for f in navegador.find_elements(By.CSS_SELECTOR, 'table tbody tr')]


def fila_articulo(navegador, titulo):
    titulo = titulo.lower()
    esperar_tabla(navegador, titulos=[titulo])
    for fila in navegador.find_elements(By.CSS_SELECTOR, 'table tbody tr'):
        if fila.find_element(By.CSS_SELECTOR, 'td:first-child').text.strip().lower() == titulo:
            return fila
    raise AssertionError(f'No se encontró la fila de {titulo!r}. Filas: {filas(navegador)}')


def esperar_formulario_listo(navegador):
    WebDriverWait(navegador, ESPERA).until(
        EC.visibility_of_element_located((By.ID, 'comentarios')))
    WebDriverWait(navegador, ESPERA).until(
        lambda d: len(d.find_elements(By.CSS_SELECTOR, 'form select')) == 4
        and len(d.find_elements(By.CSS_SELECTOR, 'input[name="decision"]')) == 2)


def esperar_validacion(navegador, selector):
    return WebDriverWait(navegador, ESPERA).until(
        lambda d: bool(d.find_elements(By.CSS_SELECTOR, selector)))


def esperar_resultado_envio(navegador, titulo):
    """Verifica que la entrega realmente cambia el estado; no acepta texto genérico."""
    WebDriverWait(navegador, ESPERA).until(
        lambda d: '/evaluar' not in d.current_url
        or 'registró correctamente' in body(d).lower()
        or 'evaluación entregada' in body(d).lower())
    navegar(navegador, '/comite/evaluaciones', 'Artículos por evaluar')
    WebDriverWait(navegador, ESPERA).until(
        lambda d: any(titulo.lower() == f.find_element(By.CSS_SELECTOR, 'td:first-child').text.strip().lower()
                      and 'Pendiente' not in f.text
                      for f in d.find_elements(By.CSS_SELECTOR, 'table tbody tr')))


def esperar_pantalla_restringida(navegador, texto_prohibido, ruta_prohibida):
    """Espera una pantalla de acceso denegado/redirección; no pasa durante carga vacía."""
    def verificado(d):
        texto = body(d).lower()
        redirigido = not d.current_url.split('?')[0].rstrip('/').endswith(ruta_prohibida)
        denegado = any(x in texto for x in ('no autorizado', 'sin permiso', 'acceso denegado',
                                           'no tienes acceso', 'no estás asignado',
                                           'no está asignado', 'no puedes evaluar',
                                           'debes aceptar', 'no tienes una asignación'))
        return (redirigido or denegado) and texto_prohibido.lower() not in texto
    return WebDriverWait(navegador, ESPERA).until(verificado)


def abrir_detalle(navegador, identificador, titulo):
    mis_evaluaciones(navegador)
    navegar(navegador, f'/comite/evaluaciones/{identificador}', 'Información del artículo')
    assert titulo.lower() in body(navegador).lower()


def abrir_formulario(navegador, identificador=ID_ACEPTAR, titulo=ARTICULO_ACEPTAR):
    abrir_detalle(navegador, identificador, titulo)
    enlace = WebDriverWait(navegador, 20).until(EC.element_to_be_clickable(
        (By.XPATH, '//a[normalize-space()="Registrar evaluación"]')))
    enlace.click()
    WebDriverWait(navegador, ESPERA).until(EC.visibility_of_element_located(
        (By.XPATH, '//h2[normalize-space()="Calificaciones por dimensión"]')))
    esperar_formulario_listo(navegador)


def select_de(navegador, dimension):
    return navegador.find_element(
        By.XPATH, f'//label[.//span[normalize-space()="{dimension}"]]//select')


def completar(navegador, notas, comentarios, decision):
    dimensiones = ['Originalidad', 'Rigor metodológico', 'Claridad y organización', 'Relevancia']
    for dimension, nota in zip(dimensiones, notas):
        Select(select_de(navegador, dimension)).select_by_value(str(nota))
    caja = navegador.find_element(By.ID, 'comentarios')
    caja.clear()
    caja.send_keys(comentarios)
    navegador.find_element(By.CSS_SELECTOR, f'input[name="decision"][value="{decision}"]').click()


def entregar(navegador):
    boton = navegador.find_element(By.XPATH, '//button[@type="submit" and contains(.,"Entregar evaluación")]')
    navegador.execute_script('arguments[0].scrollIntoView({block: "center"})', boton)
    boton.click()


def consultar_revisiones(navegador, usuario=COMITE, articulo=ID_ACEPTAR):
    entrar(navegador, usuario)
    navegar(navegador, f'/comite/articulos/{articulo}/evaluaciones', 'Evaluaciones de la versión original')
    WebDriverWait(navegador, ESPERA).until(lambda d: 'Evaluaciones recibidas' in body(d)
        and bool(d.find_elements(By.CSS_SELECTOR, 'section[aria-labelledby="titulo-evaluaciones"]')))


def seccion_evaluaciones(navegador):
    return navegador.find_element(
        By.XPATH, '//section[@aria-labelledby="titulo-evaluaciones"]').text


def usuario_no_evaluado(navegador):
    mis_evaluaciones(navegador)
    fila = fila_articulo(navegador, ARTICULO_ACEPTAR)
    assert 'Pendiente' in fila.text, (
        'La cuenta comite@pruebas.co ya entregó prueba1. Para repetir las pruebas se requiere '
        'otro evaluador con asignación aceptada y sin evaluación, y actualizar los IDs de prueba.')


def assert_anonimo(texto):
    for secreto in ('comite@pruebas.co', 'comite2@pruebas.co',
                    'comite3@pruebas.co', 'Comité Pruebas 2', 'Comité Pruebas 3'):
        assert secreto.lower() not in texto.lower(), f'Se expuso la identidad: {secreto}'


# ---- Consultas iniciales, sin alterar registros ----

def test_hu016_cp01_consultar_aceptados(navegador, evidencia):
    mis_evaluaciones(navegador, esperados=[ARTICULO_ACEPTAR, ARTICULO_RECHAZAR])
    pulsar_filtro(navegador, 'Aceptados', [ARTICULO_ACEPTAR, ARTICULO_RECHAZAR])
    titulos = esperar_tabla(navegador, titulos=[ARTICULO_ACEPTAR, ARTICULO_RECHAZAR], estado='Aceptada')
    assert titulos == {ARTICULO_ACEPTAR, ARTICULO_RECHAZAR}, titulos
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp02_consultar_por_aceptar(navegador, evidencia):
    mis_evaluaciones(navegador, esperados=[ARTICULO_PENDIENTE, ARTICULO_PENDIENTE_2])
    pulsar_filtro(navegador, 'Por aceptar', [ARTICULO_PENDIENTE, ARTICULO_PENDIENTE_2])
    titulos = esperar_tabla(navegador, titulos=[ARTICULO_PENDIENTE, ARTICULO_PENDIENTE_2],
                           estado='Por aceptar')
    assert titulos == {ARTICULO_PENDIENTE, ARTICULO_PENDIENTE_2}, titulos
    assert all('Aceptar evaluar' in texto for texto in filas(navegador))
    guardar_evidencia(navegador, evidencia, 'EXITO')




def test_hu016_cp03_detalle_y_pdf(navegador, evidencia):
    identificador = os.getenv("SGC_HU016_CP03_ID")
    titulo = "prueba art 2"

    assert identificador, (
        "Configura SGC_HU016_CP03_ID con el ID actual de prueba2."
    )

    # Abrir la información del artículo como evaluador.
    abrir_detalle(navegador, identificador, titulo)

    WebDriverWait(navegador, ESPERA).until(
        lambda d: "Versión a evaluar" in body(d)
        and "Plazo de evaluación" in body(d)
        and titulo.lower() in body(d).lower()
    )

    texto = body(navegador)

    assert "Información del artículo" in texto
    assert "v1 · original" in texto

    # Comprobar que se muestra un archivo PDF.
    archivo = navegador.find_element(
        By.XPATH,
        '//dt[normalize-space()="Archivo"]/following-sibling::dd[1]'
    ).text.strip()

    assert archivo.lower().endswith(".pdf"), (
        f"No se muestra un archivo PDF válido: {archivo}"
    )

    # Localizar el botón de apertura del PDF.
    boton = WebDriverWait(navegador, ESPERA).until(
        EC.element_to_be_clickable((
            By.XPATH,
            '//button[normalize-space()="Abrir PDF en otra pestaña"]'
        ))
    )

    ventana_original = navegador.current_window_handle
    ventanas_anteriores = set(navegador.window_handles)

    boton.click()

    # Esperar a que aparezca una nueva pestaña.
    WebDriverWait(navegador, ESPERA).until(
        lambda d: len(
            set(d.window_handles) - ventanas_anteriores
        ) > 0
    )

    nueva_ventana = next(
        iter(set(navegador.window_handles) - ventanas_anteriores)
    )

    navegador.switch_to.window(nueva_ventana)

    # La nueva pestaña puede iniciar como about:blank.
    WebDriverWait(navegador, ESPERA).until(
        lambda d: d.current_url.startswith(
            ("http://", "https://", "blob:")
        )
    )

    url_pdf = navegador.current_url

    print(f"Archivo encontrado: {archivo}")
    print(f"URL del documento: {url_pdf}")

    guardar_evidencia(navegador, evidencia, "PDF")

    navegador.close()
    navegador.switch_to.window(ventana_original)

    guardar_evidencia(navegador, evidencia, "EXITO")


def test_hu016_cp04_comentarios(navegador, evidencia):
    abrir_formulario(navegador)
    comentario = 'El artículo presenta una propuesta interesante, aunque puede mejorar su metodología.'
    caja = navegador.find_element(By.ID, 'comentarios')
    caja.send_keys(comentario)
    assert caja.get_attribute('value') == comentario
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp07_obligatorios(navegador, evidencia):
    abrir_formulario(navegador)
    # El formulario usa novalidate: se espera validación en React.
    entregar(navegador)
    esperar_validacion(navegador, 'select[aria-invalid="true"]')
    esperar_validacion(navegador, 'textarea[aria-invalid="true"]')
    esperar_validacion(navegador, 'input[name="decision"][aria-invalid="true"]')
    guardar_evidencia(navegador, evidencia, 'VACIO')
    completar(navegador, [5, 4, 4, 5], 'Comentario válido.', 'ACEPTAR')
    Select(select_de(navegador, 'Originalidad')).select_by_value('')
    entregar(navegador)
    WebDriverWait(navegador, ESPERA).until(
        lambda d: select_de(d, 'Originalidad').get_attribute('aria-invalid') == 'true')
    guardar_evidencia(navegador, evidencia, 'DIMENSION')


def test_hu016_cp08_opciones_calificacion(navegador, evidencia):
    abrir_formulario(navegador)
    for dimension in ('Originalidad', 'Rigor metodológico', 'Claridad y organización', 'Relevancia'):
        opciones = [(o.get_attribute('value') or '') for o in Select(select_de(navegador, dimension)).options]
        assert opciones == ['', '1', '2', '3', '4', '5'], (dimension, opciones)
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp11_comite_no_asignado(navegador, evidencia):
    mis_evaluaciones(navegador, COMITE_SIN_ASIGNACION)
    assert ARTICULO_ACEPTAR not in '\n'.join(filas(navegador)).lower()
    guardar_evidencia(navegador, evidencia, 'SIN_ASIGNACION')
    navegar(navegador, '/comite/evaluaciones/1/evaluar')
    esperar_pantalla_restringida(navegador, 'Calificaciones por dimensión', '/comite/evaluaciones/1/evaluar')
    assert not navegador.find_elements(By.XPATH, '//button[@type="submit" and contains(.,"Entregar evaluación")]')
    guardar_evidencia(navegador, evidencia, 'ACCESO_RESTRINGIDO')


def test_hu016_cp12_no_acepto_asignacion(navegador, evidencia):
    mis_evaluaciones(navegador)
    assert 'Por aceptar' in fila_articulo(navegador, ARTICULO_PENDIENTE).text
    navegar(navegador, f'/comite/evaluaciones/{ID_PENDIENTE}/evaluar')
    esperar_pantalla_restringida(navegador, 'Calificaciones por dimensión', f'/comite/evaluaciones/{ID_PENDIENTE}/evaluar')
    assert not navegador.find_elements(By.XPATH, '//button[@type="submit" and contains(.,"Entregar evaluación")]')
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp14_confidencialidad_antes(navegador, evidencia):
    usuario_no_evaluado(navegador)
    consultar_revisiones(navegador)
    texto = seccion_evaluaciones(navegador)
    WebDriverWait(navegador, ESPERA).until(
        lambda d: 'Aún no hay evaluaciones registradas para la versión original.'
        in seccion_evaluaciones(d))
    texto = seccion_evaluaciones(navegador)
    assert 'Aún no hay evaluaciones registradas para la versión original.' in texto
    assert 'comentario de prueba' not in texto.lower()
    assert 'Evaluación 1' not in texto
    assert_anonimo(texto)
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp17_autor_sin_acceso_comite(navegador, evidencia):
    entrar(navegador, AUTOR)
    navegar(navegador, '/comite/articulos/1/evaluaciones')
    esperar_pantalla_restringida(navegador, 'Resumen de evaluaciones originales', '/comite/articulos/1/evaluaciones')
    assert not navegador.find_elements(By.XPATH, '//h2[normalize-space()="Evaluaciones de la versión original"]')
    guardar_evidencia(navegador, evidencia, 'REVISION_RESTRINGIDA')
    navegar(navegador, '/comite/evaluaciones/1/evaluar')
    esperar_pantalla_restringida(navegador, 'Calificaciones por dimensión', '/comite/evaluaciones/1/evaluar')
    assert not navegador.find_elements(By.XPATH, '//button[@type="submit" and contains(.,"Entregar evaluación")]')
    guardar_evidencia(navegador, evidencia, 'EVALUACION_RESTRINGIDA')


def test_hu016_cp10_fuera_de_plazo(navegador, evidencia):
    # Requiere una asignación ACEPTADA y SIN evaluar de un artículo YA vencido.
    # No se cambian fechas ni se crea contenido desde la prueba.
    identificador = os.getenv('SGC_HU016_VENCIDO_ID')
    usuario = os.getenv('SGC_HU016_VENCIDO_USUARIO', COMITE)
    if not identificador:
        pytest.skip('Sin artículo vencido preparado. Configura SGC_HU016_VENCIDO_ID '
                    'y SGC_HU016_VENCIDO_USUARIO antes de ejecutar CP10.')
    mis_evaluaciones(navegador, usuario)
    fila = navegador.find_elements(By.XPATH,
        f'//a[contains(@href,"/comite/evaluaciones/{identificador}")]/ancestor::tr')
    assert fila, 'El usuario indicado no tiene la asignación vencida esperada'
    assert 'Vencido' in fila[0].text or 'Cerrado' in fila[0].text, 'El plazo no está vencido'
    navegar(navegador, f'/comite/evaluaciones/{identificador}/evaluar')
    WebDriverWait(navegador, ESPERA).until(lambda d: 'Plazo de evaluación' in body(d)
        or any(x in body(d).lower() for x in ('vencido', 'cerrado', 'fuera de plazo')))
    if navegador.find_elements(By.XPATH, '//button[@type="submit" and contains(.,"Entregar evaluación")]'):
        boton = navegador.find_element(By.XPATH, '//button[@type="submit" and contains(.,"Entregar evaluación")]')
        assert not boton.is_enabled(), 'El formulario permite intentar entrega fuera de plazo; revisar backend'
    guardar_evidencia(navegador, evidencia, 'EXITO')


# ---- Casos de registro. ATENCIÓN: modifican datos persistentes ----

def test_hu016_cp05_aceptar(navegador, evidencia):
    usuario_no_evaluado(navegador)
    abrir_formulario(navegador)
    completar(navegador, [5, 4, 4, 5],
              'El artículo cumple los criterios de evaluación establecidos.', 'ACEPTAR')
    assert navegador.find_element(By.CSS_SELECTOR, 'input[name="decision"][value="ACEPTAR"]').is_selected()
    entregar(navegador)
    esperar_resultado_envio(navegador, ARTICULO_ACEPTAR)
    REGISTROS['aceptar'] = True
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp09_entrega_dentro_plazo(navegador, evidencia):
    if not REGISTROS.get('aceptar'):
        pytest.skip('CP09 usa la entrega positiva realizada por CP05 en esta corrida')
    mis_evaluaciones(navegador)
    fila = fila_articulo(navegador, ARTICULO_ACEPTAR)
    assert 'Abierto' in fila.text
    assert 'Pendiente' not in fila.text, 'La entrega de CP05 no cambió el estado de mi evaluación'
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp13_almacenamiento_y_confirmacion(navegador, evidencia):
    if not REGISTROS.get('aceptar'):
        pytest.skip('CP13 necesita que CP05 complete un registro en esta corrida')
    mis_evaluaciones(navegador)
    fila = fila_articulo(navegador, ARTICULO_ACEPTAR)
    assert 'Pendiente' not in fila.text
    navegar(navegador, f'/comite/evaluaciones/{ID_ACEPTAR}', 'Versión a evaluar')
    WebDriverWait(navegador, ESPERA).until(lambda d:
        'Versión a evaluar' in body(d) and 'Aún no la has registrado.' not in body(d))
    texto = body(navegador)
    assert 'v1 · original' in texto
    WebDriverWait(navegador, ESPERA).until(
        lambda d: 'Aún no la has registrado.' not in body(d)
        and 'Versión a evaluar' in body(d))
    assert 'Aún no la has registrado.' not in texto
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp18_persistencia(navegador, evidencia):
    if not REGISTROS.get('aceptar'):
        pytest.skip('CP18 requiere entrega de CP05 en esta corrida')
    mis_evaluaciones(navegador)
    navegar(navegador, f'/comite/evaluaciones/{ID_ACEPTAR}', 'Versión a evaluar')
    WebDriverWait(navegador, ESPERA).until(lambda d:
        'Versión a evaluar' in body(d) and 'Aún no la has registrado.' not in body(d))
    texto_inicial = body(navegador)
    assert 'Aún no la has registrado.' not in texto_inicial
    # Regresar al listado como usuario y consultar otra vez.
    navegar(navegador, '/comite/evaluaciones', 'Artículos por evaluar')
    navegar(navegador, f'/comite/evaluaciones/{ID_ACEPTAR}', 'Versión a evaluar')
    assert 'Aún no la has registrado.' not in body(navegador)
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp15_consultar_despues(navegador, evidencia):
    if not REGISTROS.get('aceptar'):
        pytest.skip('CP15 requiere que CP05 se registre primero')
    consultar_revisiones(navegador)
    texto = seccion_evaluaciones(navegador)
    WebDriverWait(navegador, ESPERA).until(lambda d:
        'Evaluación 1' in seccion_evaluaciones(d) and 'Evaluación 2' in seccion_evaluaciones(d))
    texto = seccion_evaluaciones(navegador)
    assert 'Evaluación 1' in texto and 'Evaluación 2' in texto
    assert 'comentario de prueba' in texto.lower()
    assert 'ACEPTAR' in texto and 'RECHAZAR' in texto
    assert_anonimo(texto)
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp06_rechazar(navegador, evidencia):
    mis_evaluaciones(navegador)
    fila = fila_articulo(navegador, ARTICULO_RECHAZAR)
    assert 'Pendiente' in fila.text, ('prueba art ya fue evaluado; no se debe duplicar la entrega')
    abrir_formulario(navegador, ID_RECHAZAR, ARTICULO_RECHAZAR)
    completar(navegador, [2, 2, 3, 2],
              'El artículo requiere mejoras importantes en su desarrollo y metodología.', 'RECHAZAR')
    assert navegador.find_element(By.CSS_SELECTOR, 'input[name="decision"][value="RECHAZAR"]').is_selected()
    entregar(navegador)
    esperar_resultado_envio(navegador, ARTICULO_RECHAZAR)
    guardar_evidencia(navegador, evidencia, 'EXITO')


def test_hu016_cp16_autor_consulta_sin_identidades(navegador, evidencia):
    entrar(navegador, AUTOR)
    navegar(navegador, '/autor/articulos/1/retroalimentacion', 'Historial de versiones y comentarios')
    WebDriverWait(navegador, ESPERA).until(lambda d:
        'Evaluación 1' in body(d) and 'Evaluación 2' in body(d))
    texto = body(navegador)
    assert 'Evaluaciones de la versión original' in texto
    assert 'Evaluación 1' in texto and 'Evaluación 2' in texto
    assert 'comentario de prueba' in texto.lower()
    assert_anonimo(texto)
    guardar_evidencia(navegador, evidencia, 'EXITO')
