"""HU-029 - Consultar indicadores del proceso de revisión (subtarea SDGC-373).

Como administrador o miembro del comité científico, deseo consultar indicadores del proceso de
revisión para saber cuántas evaluaciones están pendientes y cuántas se completaron.

SDGC-373: validar los cálculos con evaluaciones pendientes, completas y sin registros.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con dos artículos y los tres
evaluadores del comité asignados a cada uno (6 asignaciones):
- Artículo 1: los tres aceptan; comite2 registra ACEPTAR y comite3 registra RECHAZAR
  (2 completadas y 1 aceptada sin evaluar).
- Artículo 2: nadie acepta (3 pendientes por aceptar).
Resultado esperado: 6 asignaciones, 2 completadas, 4 pendientes (3 por aceptar y 1 aceptada sin
evaluar), avance 33,33 %, estado EN_CURSO, recomendaciones 1 aceptar y 1 rechazar.
Además: una conferencia con un artículo asignado y ninguna evaluación (SIN_INICIAR) y otra sin
asignaciones (SIN_ASIGNACIONES, estado vacío).

Cada caso compara el servicio GET /api/dashboard/revision/?conferencia=<id> con el dashboard de la
pantalla de inicio. Matriz: HU-029 - DISEÑO DE PRUEBA (MT - HU029).
"""
import pytest

from sgc_dashboard import (
    abrir_dashboard, recargar_dashboard, tarjeta, texto_grafico, valores_barras,
)
from sgc_flujo import (
    EVALUADORES, abrir_etapa, asegurar_evaluadores, crear_articulo, crear_conferencia, datos,
    id_corto, pedir, registrar_evaluacion,
)

ADMIN = 'admin@pruebas.co'
COMITE = 'comite@pruebas.co'
IA = 'Inteligencia artificial'
RECOMENDACIONES = 'Recomendaciones de los evaluadores'
ESTADO_REVISION = 'Estado de la revisión'


# ─────────────── preparación ───────────────

def asignar(id_articulo, ids_evaluadores, aceptan=()):
    """Asigna los evaluadores al artículo; solo los correos de `aceptan` aceptan evaluar."""
    datos('POST', f'/articulos/{id_articulo}/evaluadores/', 'comite', 'COMITE',
          json={'evaluadores': ids_evaluadores})
    for correo in aceptan:
        datos('POST', f'/articulos/{id_articulo}/evaluaciones/aceptar/', correo, 'COMITE')


@pytest.fixture(scope='module')
def revision():
    clave = id_corto()
    ids_evaluadores = asegurar_evaluadores()
    c2, c3, c4 = EVALUADORES

    conf = crear_conferencia('Revision QA HU029', [IA])
    id_conf = conf['id_conferencia']
    abrir_etapa(id_conf, 'POSTULACION')
    art1 = crear_articulo(id_conf, conf['lineas'][IA], f'HU029 {clave} Articulo con evaluaciones')
    art2 = crear_articulo(id_conf, conf['lineas'][IA], f'HU029 {clave} Articulo sin aceptar')
    abrir_etapa(id_conf, 'EVALUACION')
    asignar(art1, ids_evaluadores, aceptan=EVALUADORES)
    registrar_evaluacion(art1, c2, 'ACEPTAR')
    registrar_evaluacion(art1, c3, 'RECHAZAR')
    asignar(art2, ids_evaluadores)

    sin_iniciar = crear_conferencia('Revision sin iniciar QA HU029', [IA])
    abrir_etapa(sin_iniciar['id_conferencia'], 'POSTULACION')
    art3 = crear_articulo(sin_iniciar['id_conferencia'], sin_iniciar['lineas'][IA],
                          f'HU029 {clave} Articulo asignado sin evaluaciones')
    abrir_etapa(sin_iniciar['id_conferencia'], 'EVALUACION')
    asignar(art3, ids_evaluadores, aceptan=EVALUADORES)

    vacia = crear_conferencia('Revision vacia QA HU029', [IA])
    abrir_etapa(vacia['id_conferencia'], 'POSTULACION')
    crear_articulo(vacia['id_conferencia'], vacia['lineas'][IA], f'HU029 {clave} Articulo sin evaluadores')

    return {'id': id_conf, 'art1': art1, 'ultimo_evaluador': c4,
            'sin_iniciar': sin_iniciar['id_conferencia'], 'vacia': vacia['id_conferencia']}


def indicadores(id_conf, quien='comite', rol='COMITE'):
    respuesta = datos('GET', f'/dashboard/revision/?conferencia={id_conf}', quien, rol)
    assert len(respuesta['conferencias']) == 1, respuesta
    return respuesta['conferencias'][0]


# ─────────────── casos ───────────────

def test_hu029_cp01_evaluaciones_pendientes(navegador, revision):
    """CA-221A: se cuentan las evaluaciones pendientes, separadas en por aceptar y aceptadas sin evaluar."""
    fila = indicadores(revision['id'])
    assert (fila['asignaciones_total'], fila['pendientes'], fila['pendientes_por_aceptar'],
            fila['aceptadas_sin_evaluar']) == (6, 4, 3, 1), fila

    abrir_dashboard(navegador, COMITE, revision['id'])
    valor, apoyo = tarjeta(navegador, 'Revisiones pendientes')
    assert valor == '4', f'La tarjeta muestra {valor!r} y no 4 pendientes'
    assert apoyo == '3 por aceptar · 1 aceptadas sin evaluar', apoyo


def test_hu029_cp02_evaluaciones_completadas(navegador, revision):
    """CA-221B: se cuentan las asignaciones completadas y las evaluaciones registradas."""
    fila = indicadores(revision['id'])
    assert fila['completadas'] == 2 and fila['evaluaciones_registradas'] == 2, fila
    assert fila['asignaciones_total'] == fila['completadas'] + fila['pendientes']

    abrir_dashboard(navegador, ADMIN, revision['id'])
    assert tarjeta(navegador, 'Avance de las evaluaciones')[1] == '2 de 6 asignaciones completadas'


def test_hu029_cp03_porcentaje_y_estado_de_avance(navegador, revision):
    """CA-217, CA-221C: el avance es completadas / asignaciones y el estado general es EN_CURSO."""
    fila = indicadores(revision['id'])
    assert fila['avance_porcentaje'] == 33.33, fila['avance_porcentaje']
    assert fila['pendientes_porcentaje'] == 66.67, fila['pendientes_porcentaje']
    assert fila['estado_avance'] == 'EN_CURSO', fila['estado_avance']

    abrir_dashboard(navegador, COMITE, revision['id'])
    assert tarjeta(navegador, 'Avance de las evaluaciones')[0] == '33,33%'


def test_hu029_cp04_recomendaciones_salen_de_las_evaluaciones(navegador, revision):
    """CA-216: los indicadores coinciden con los registros (recomendaciones y artículos con asignaciones)."""
    fila = indicadores(revision['id'])
    assert fila['decisiones'] == {'aceptar': 1, 'rechazar': 1}, fila['decisiones']
    assert fila['articulos_con_asignaciones'] == 2, fila
    assert 'comite' not in str(fila).lower(), 'El indicador no debe identificar a los evaluadores'

    abrir_dashboard(navegador, COMITE, revision['id'])
    assert valores_barras(navegador, RECOMENDACIONES) == ['1', '1'], valores_barras(navegador, RECOMENDACIONES)
    texto = texto_grafico(navegador, ESTADO_REVISION)
    assert 'Por aceptar' in texto and 'Completadas' in texto, texto


def test_hu029_cp05_se_actualiza_al_registrar_una_evaluacion(navegador, revision):
    """CA-219: al registrar otra evaluación, los cálculos cambian al volver a consultar."""
    abrir_dashboard(navegador, ADMIN, revision['id'])
    antes = indicadores(revision['id'])

    registrar_evaluacion(revision['art1'], revision['ultimo_evaluador'], 'ACEPTAR')

    fila = indicadores(revision['id'])
    assert fila['completadas'] == antes['completadas'] + 1 == 3, fila
    assert fila['aceptadas_sin_evaluar'] == 0 and fila['pendientes'] == 3, fila
    assert fila['avance_porcentaje'] == 50.0 and fila['decisiones']['aceptar'] == 2, fila

    recargar_dashboard(navegador, revision['id'])
    assert tarjeta(navegador, 'Avance de las evaluaciones') == ('50%', '3 de 6 asignaciones completadas')
    assert tarjeta(navegador, 'Revisiones pendientes')[0] == '3'


def test_hu029_cp06_asignaciones_sin_evaluaciones_registradas(navegador, revision):
    """CA-221C: con asignaciones pero sin evaluaciones el avance es 0 % y el estado SIN_INICIAR."""
    fila = indicadores(revision['sin_iniciar'])
    assert (fila['asignaciones_total'], fila['completadas'], fila['aceptadas_sin_evaluar']) == (3, 0, 3), fila
    assert fila['avance_porcentaje'] == 0 and fila['estado_avance'] == 'SIN_INICIAR', fila

    abrir_dashboard(navegador, COMITE, revision['sin_iniciar'])
    assert tarjeta(navegador, 'Avance de las evaluaciones') == ('0%', '0 de 3 asignaciones completadas')
    assert 'Aún no hay recomendaciones registradas.' in texto_grafico(navegador, RECOMENDACIONES)


def test_hu029_cp07_conferencia_sin_asignaciones(navegador, revision):
    """CA-221: sin asignaciones se muestra el estado vacío y no un cálculo dividido por cero."""
    fila = indicadores(revision['vacia'])
    assert fila['sin_datos'] is True and fila['estado_avance'] == 'SIN_ASIGNACIONES', fila
    assert fila['asignaciones_total'] == 0 and fila['avance_porcentaje'] == 0, fila

    abrir_dashboard(navegador, ADMIN, revision['vacia'])
    assert tarjeta(navegador, 'Revisiones pendientes')[0] == '0'
    assert 'Esta conferencia aún no tiene asignaciones de revisión.' in texto_grafico(navegador, ESTADO_REVISION)
    assert 'Aún no hay recomendaciones registradas.' in texto_grafico(navegador, RECOMENDACIONES)


def test_hu029_cp08_autor_no_consulta_los_indicadores(revision):
    """CA-220: el usuario no autorizado (autor o sin sesión) no accede a los indicadores."""
    respuesta = pedir('GET', f'/dashboard/revision/?conferencia={revision["id"]}', 'autor', 'AUTOR')
    assert respuesta.status_code == 403, respuesta.text
    assert 'asignaciones_total' not in respuesta.text
    assert pedir('GET', f'/dashboard/revision/?conferencia={revision["id"]}').status_code == 401
