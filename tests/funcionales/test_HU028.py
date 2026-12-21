"""HU-028 - Consultar indicadores de artículos (subtarea SDGC-368).

Como administrador o miembro del comité científico, deseo consultar indicadores de los artículos
de la conferencia (por línea temática y por estado) para analizar la participación en la conferencia.

SDGC-368: probar cantidades, porcentajes, estado vacío y actualización de los datos.

Preparación (por la API, en sgc_flujo.py): una conferencia nueva con tres líneas temáticas.
- «Inteligencia artificial»: 3 artículos; uno de ellos queda ACEPTADO (tres evaluaciones y
  decisión del comité).
- «Ingeniería de software»: 2 artículos; uno se deshabilita y no debe contarse.
- «Bases de datos»: sin artículos (en el CP05 se registra uno para ver la actualización).
Quedan 4 artículos habilitados: por línea 3 (75 %) y 1 (25 %); por estado 3 REGISTRADO (75 %)
y 1 ACEPTADO (25 %). Todos son de autor@pruebas.co.
Una segunda conferencia sin artículos sirve para el estado vacío.

Los cinco casos que leen la pantalla usan el dashboard de la pantalla de inicio y comparan con
el servicio GET /api/dashboard/articulos/?conferencia=<id>.
Matriz: HU-028 - DISEÑO DE PRUEBA (MT - HU028).
"""
import pytest

from sgc_dashboard import (
    abrir_dashboard, etiquetas_eje, recargar_dashboard, tarjeta, texto_grafico, valores_barras,
)
from sgc_flujo import (
    abrir_etapa, asegurar_evaluadores, asignar_y_aceptar, crear_articulo, crear_conferencia,
    datos, evaluar_y_decidir, id_corto, pedir,
)

ADMIN = 'admin@pruebas.co'
COMITE = 'comite@pruebas.co'
AUTOR = 'autor@pruebas.co'
IA = 'Inteligencia artificial'
IS = 'Ingeniería de software'
BD = 'Bases de datos'
POR_ESTADO = 'Artículos por estado'
POR_LINEA = 'Artículos por línea temática'


# ─────────────── preparación ───────────────

@pytest.fixture(scope='module')
def conferencia():
    clave = id_corto()
    conf = crear_conferencia('Indicadores QA HU028', [IA, IS, BD])
    id_conf = conf['id_conferencia']
    lineas = conf['lineas']
    ids_evaluadores = asegurar_evaluadores()

    abrir_etapa(id_conf, 'POSTULACION')
    ids = {
        'ia1': crear_articulo(id_conf, lineas[IA], f'HU028 {clave} Redes neuronales en agricultura'),
        'ia2': crear_articulo(id_conf, lineas[IA], f'HU028 {clave} Chatbots academicos'),
        'ia3': crear_articulo(id_conf, lineas[IA], f'HU028 {clave} Vision artificial en museos'),
        'is1': crear_articulo(id_conf, lineas[IS], f'HU028 {clave} Pruebas automatizadas'),
        'is2': crear_articulo(id_conf, lineas[IS], f'HU028 {clave} Articulo que se deshabilita'),
    }
    abrir_etapa(id_conf, 'EVALUACION')
    asignar_y_aceptar(ids['ia1'], ids_evaluadores)
    evaluar_y_decidir(ids['ia1'])
    datos('POST', f'/articulos/{ids["is2"]}/deshabilitar/', 'comite', 'COMITE', json={'confirmar': True})

    vacia = crear_conferencia('Indicadores vacia QA HU028', [IA])
    return {'id': id_conf, 'clave': clave, 'lineas': lineas, 'ids': ids,
            'vacia': vacia['id_conferencia']}


def indicadores(id_conf, quien='comite', rol='COMITE'):
    return datos('GET', f'/dashboard/articulos/?conferencia={id_conf}', quien, rol)


def por_linea(respuesta):
    return {fila['id_linea__nombre']: (fila['total'], fila['porcentaje']) for fila in respuesta['por_linea']}


def por_estado(respuesta):
    return {fila['estado_articulo']: (fila['total'], fila['porcentaje']) for fila in respuesta['por_estado']}


# ─────────────── casos ───────────────

def test_hu028_cp01_cantidad_de_articulos_en_el_dashboard(navegador, conferencia):
    """CA-209, CA-211: las tarjetas muestran la cantidad real de artículos habilitados."""
    respuesta = indicadores(conferencia['id'])
    assert respuesta['total_articulos'] == 4, respuesta
    assert respuesta['sin_datos'] is False

    abrir_dashboard(navegador, ADMIN, conferencia['id'])
    valor, apoyo = tarjeta(navegador, 'Artículos postulados')
    assert valor == '4', f'La tarjeta muestra {valor!r} y no 4 artículos'
    assert apoyo == 'De 1 autores', apoyo
    valor, apoyo = tarjeta(navegador, 'Listos para presentar')
    assert valor == '0' and apoyo == '0% de los artículos', (valor, apoyo)


def test_hu028_cp02_articulos_por_linea_tematica(navegador, conferencia):
    """CA-214A: cantidad y porcentaje de artículos por línea temática, de mayor a menor."""
    lineas = por_linea(indicadores(conferencia['id']))
    assert lineas == {IA: (3, 75.0), IS: (1, 25.0)}, lineas

    abrir_dashboard(navegador, COMITE, conferencia['id'])
    etiquetas = etiquetas_eje(navegador, POR_LINEA)
    assert etiquetas[:2] == [IA, IS], f'El gráfico muestra las líneas {etiquetas}'
    assert BD not in etiquetas, 'Una línea sin artículos no debería tener barra'
    assert valores_barras(navegador, POR_LINEA) == ['3', '1'], valores_barras(navegador, POR_LINEA)


def test_hu028_cp03_articulos_por_estado(navegador, conferencia):
    """CA-214B: cantidad y porcentaje de artículos por estado."""
    estados = por_estado(indicadores(conferencia['id']))
    assert estados == {'REGISTRADO': (3, 75.0), 'ACEPTADO': (1, 25.0)}, estados

    abrir_dashboard(navegador, COMITE, conferencia['id'])
    etiquetas = etiquetas_eje(navegador, POR_ESTADO)
    assert 'Registrado' in etiquetas and 'Aceptado' in etiquetas, etiquetas
    valores = valores_barras(navegador, POR_ESTADO)
    assert sorted(valores) == ['1', '3'], f'El gráfico muestra {valores}'


def test_hu028_cp04_articulo_deshabilitado_no_se_cuenta(navegador, conferencia):
    """CA-214C: el artículo deshabilitado no entra en ningún indicador."""
    respuesta = indicadores(conferencia['id'])
    assert respuesta['total_articulos'] == 4
    assert por_linea(respuesta)[IS] == (1, 25.0), 'La línea cuenta el artículo deshabilitado'
    assert 'DESHABILITADO' not in por_estado(respuesta)

    abrir_dashboard(navegador, ADMIN, conferencia['id'])
    assert 'Deshabilitado' not in etiquetas_eje(navegador, POR_ESTADO)
    assert tarjeta(navegador, 'Artículos postulados')[0] == '4'


def test_hu028_cp05_estado_vacio(navegador, conferencia):
    """CA-214: una conferencia sin artículos muestra el estado vacío y no números inventados."""
    respuesta = indicadores(conferencia['vacia'])
    assert respuesta['sin_datos'] is True and respuesta['total_articulos'] == 0, respuesta
    assert respuesta['por_linea'] == [] and respuesta['por_estado'] == []

    abrir_dashboard(navegador, COMITE, conferencia['vacia'])
    assert tarjeta(navegador, 'Artículos postulados')[0] == '0'
    assert 'No hay artículos registrados en esta conferencia.' in texto_grafico(navegador, POR_ESTADO)
    assert 'No hay artículos por línea temática para mostrar.' in texto_grafico(navegador, POR_LINEA)


def test_hu028_cp06_actualizacion_de_los_datos(navegador, conferencia):
    """CA-211: al registrar un artículo nuevo, los indicadores cambian al volver a consultar."""
    abrir_dashboard(navegador, ADMIN, conferencia['id'])
    assert tarjeta(navegador, 'Artículos postulados')[0] == '4'

    abrir_etapa(conferencia['id'], 'POSTULACION')
    crear_articulo(conferencia['id'], conferencia['lineas'][BD],
                   f'HU028 {conferencia["clave"]} Consultas en bases de datos grandes')

    respuesta = indicadores(conferencia['id'])
    assert respuesta['total_articulos'] == 5
    assert por_linea(respuesta) == {IA: (3, 60.0), IS: (1, 20.0), BD: (1, 20.0)}, por_linea(respuesta)

    recargar_dashboard(navegador, conferencia['id'])
    assert tarjeta(navegador, 'Artículos postulados')[0] == '5'
    assert BD in etiquetas_eje(navegador, POR_LINEA)


def test_hu028_cp07_autor_no_consulta_los_indicadores(conferencia):
    """CA-213: un usuario sin permiso (autor) no recibe los indicadores."""
    respuesta = pedir('GET', f'/dashboard/articulos/?conferencia={conferencia["id"]}', 'autor', 'AUTOR')
    assert respuesta.status_code == 403, respuesta.text
    assert 'total_articulos' not in respuesta.text
    sin_sesion = pedir('GET', f'/dashboard/articulos/?conferencia={conferencia["id"]}')
    assert sin_sesion.status_code == 401, sin_sesion.text
