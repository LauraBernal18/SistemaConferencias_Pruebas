# Preparación de datos por la API para HU-022 (Generar agenda) y HU-033 (Recordatorios).
#
# Estas historias necesitan artículos en etapas avanzadas del proceso (evaluados, aceptados y con
# aval para presentación). Hacer todo eso desde la interfaz tomaría cientos de pasos, así que se
# prepara por la API, igual que en sgc_api.py. Las verificaciones de HU-022 se hacen con Selenium.
#
# Cada ejecución crea su propia conferencia («Agenda QA HU022 ...» o «Recordatorios QA HU033 ...»),
# así las pruebas no dependen de datos anteriores ni dañan la «Conferencia de Pruebas QA».
#
# Variables de entorno opcionales:
#   SGC_URL / SGC_API          frontend y API (igual que las demás pruebas)
#   SGC_EVALUADORES            tres cuentas del comité que evalúan, separadas por coma
#                              (por defecto comite2, comite3 y comite4 @pruebas.co; si no existen,
#                              el administrador las crea)
#   SGC_AUTOR2                 segundo autor (por defecto destino@pruebas.co)

import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from sgc_helpers import BASE, PASSWORD, USERS

if 'localhost' in BASE or '127.0.0.1' in BASE:
    API = os.getenv('SGC_API', 'http://127.0.0.1:8000/api').rstrip('/')
else:
    API = os.getenv('SGC_API', 'https://conferencia-cientifica-ds1-pruebas.onrender.com/api').rstrip('/')

TOKEN_CAPTCHA = os.getenv('SGC_CAPTCHA_TOKEN', 'token-de-prueba')
EVALUADORES = [c.strip() for c in os.getenv(
    'SGC_EVALUADORES', 'comite2@pruebas.co,comite3@pruebas.co,comite4@pruebas.co').split(',')]
AUTOR2 = os.getenv('SGC_AUTOR2', 'destino@pruebas.co')

DATOS = Path(__file__).resolve().parents[1] / 'datos'
PDF_V1 = DATOS / 'articulo_prueba_v1.pdf'
PDF_V2 = DATOS / 'articulo_prueba_v2.pdf'

# Orden cronológico obligatorio de las etapas de una conferencia
ETAPAS = ['POSTULACION', 'EVALUACION', 'VERSIONES_CORREGIDAS', 'AVALES', 'PRESENTACION',
          'DOCUMENTOS_FINALES']

ESTADO_AVAL = 'CON AVAL PARA PRESENTACIÓN'


def ahora():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(fecha):
    return fecha.isoformat().replace('+00:00', 'Z')


def id_corto():
    return uuid.uuid4().hex[:6].upper()


# ─────────────── llamadas a la API ───────────────

_tokens = {}


def token_de(quien):
    """Inicia sesión por la API (admin, comite, autor o un correo) y devuelve el token."""
    correo = USERS.get(quien, quien)
    if correo not in _tokens:
        respuesta = requests.post(f'{API}/auth/login/', timeout=120, json={
            'email': correo, 'password': PASSWORD, 'captcha_token': TOKEN_CAPTCHA})
        if respuesta.status_code == 401 and correo.lower() == AUTOR2.lower():
            # El segundo autor no existe en este entorno (por ejemplo en Render): se crea y se reintenta.
            crear_autor2()
            respuesta = requests.post(f'{API}/auth/login/', timeout=120, json={
                'email': correo, 'password': PASSWORD, 'captcha_token': TOKEN_CAPTCHA})
        assert respuesta.status_code == 200, (
            f'No se pudo iniciar sesión con {correo}: {respuesta.status_code} {respuesta.text[:200]}')
        _tokens[correo] = respuesta.json()['access']
    return _tokens[correo]


def pedir(metodo, ruta, quien=None, rol=None, esperado=None, **kwargs):
    """Hace la petición con la sesión de `quien`. Si `esperado` no coincide, falla con el detalle."""
    cabeceras = {'Accept': 'application/json'}
    if quien:
        cabeceras['Authorization'] = f'Bearer {token_de(quien)}'
    if rol:
        cabeceras['X-Rol-Activo'] = rol
    respuesta = requests.request(metodo, API + ruta, headers=cabeceras, timeout=120, **kwargs)
    if esperado is not None:
        codigos = esperado if isinstance(esperado, (list, tuple, set)) else [esperado]
        assert respuesta.status_code in codigos, (
            f'{metodo} {ruta} respondió {respuesta.status_code}: {respuesta.text[:400]}')
    return respuesta


def datos(metodo, ruta, quien=None, rol=None, esperado=(200, 201), **kwargs):
    return pedir(metodo, ruta, quien, rol, esperado, **kwargs).json()


# ─────────────── cuentas ───────────────

def id_usuario(correo):
    for usuario in datos('GET', '/usuarios/', 'admin', 'ADMIN'):
        if usuario['email'].lower() == correo.lower():
            return usuario['id']
    raise AssertionError(f'No existe la cuenta {correo}')


def crear_autor2():
    """Crea la cuenta del segundo autor (SGC_AUTOR2) con la contraseña de pruebas, si no existe."""
    existentes = {u['email'].lower() for u in datos('GET', '/usuarios/', 'admin', 'ADMIN')}
    assert AUTOR2.lower() not in existentes, (
        f'{AUTOR2} existe en este entorno pero no entra con la contraseña de pruebas. '
        'Use otro correo con: set SGC_AUTOR2=otro_correo@pruebas.co')
    datos('POST', '/usuarios/', 'admin', 'ADMIN', json={
        'first_name': 'Laura', 'last_name': 'Torres', 'email': AUTOR2,
        'password': PASSWORD, 'institucion': 'Universidad del Valle', 'roles': ['AUTOR']})


def asegurar_evaluadores():
    """Deja listas las tres cuentas del comité que evalúan y devuelve sus ids."""
    existentes = {u['email'].lower(): u['id'] for u in datos('GET', '/usuarios/', 'admin', 'ADMIN')}
    ids = []
    for numero, correo in enumerate(EVALUADORES, start=2):
        if correo.lower() not in existentes:
            nuevo = datos('POST', '/usuarios/', 'admin', 'ADMIN', json={
                'first_name': f'Comité {numero}', 'last_name': 'Pruebas', 'email': correo,
                'password': PASSWORD, 'institucion': 'Universidad del Valle', 'roles': ['COMITE']})
            existentes[correo.lower()] = nuevo['id']
        ids.append(existentes[correo.lower()])
    return ids


# ─────────────── conferencia y plazos ───────────────

def crear_conferencia(prefijo, lineas):
    """Crea y activa una conferencia nueva con sus líneas temáticas. Devuelve sus datos."""
    hoy = ahora().date()
    conferencia = datos('POST', '/conferencias/', 'admin', 'ADMIN', json={
        'nombre': f'{prefijo} {id_corto()}', 'edicion': '2027',
        'descripcion': 'Conferencia creada por las pruebas automatizadas.',
        'fecha_inicio': (hoy + timedelta(days=30)).isoformat(),
        'fecha_fin': (hoy + timedelta(days=31)).isoformat(),
        'zona_horaria': 'America/Bogota'})
    id_conf = conferencia['id_conferencia']
    datos('PATCH', f'/conferencias/{id_conf}/', 'admin', 'ADMIN', json={'estado': 'ACTIVA'})
    conferencia['lineas'] = {}
    for nombre in lineas:
        linea = datos('POST', f'/conferencias/{id_conf}/lineas-tematicas/', 'admin', 'ADMIN', json={
            'nombre': nombre, 'descripcion': f'Línea de pruebas: {nombre}', 'enunciado': nombre})
        conferencia['lineas'][nombre] = linea['id_linea']
    return conferencia


def ventanas_para(etapa, fin_etapa=None):
    """Fechas de las 6 etapas para que `etapa` esté abierta ahora y las demás en orden."""
    k = ETAPAS.index(etapa)
    momento = ahora()
    fin = fin_etapa or momento + timedelta(days=2)
    # Si el cierre pedido ya pasó, la etapa (y las anteriores) se ubican antes de ese cierre.
    referencia = min(momento, fin - timedelta(hours=1))
    ventanas = {}
    for i, nombre in enumerate(ETAPAS):
        if i < k:
            ventanas[nombre] = (referencia - timedelta(days=2 * (k - i) + 1),
                                referencia - timedelta(days=2 * (k - i)))
        elif i == k:
            ventanas[nombre] = (referencia - timedelta(hours=1), fin)
        else:
            base = max(fin, momento) + timedelta(days=3 * (i - k))
            ventanas[nombre] = (base, base + timedelta(days=1))
    return ventanas


def acomodar_plazos(id_conf, ventanas):
    """Guarda las fechas de las etapas. Como cada etapa debe empezar después de la anterior,
    se reintenta hasta que todas quedan en orden."""
    pendientes = list(ventanas)
    ultimo_error = ''
    for _ in range(len(ETAPAS) + 1):
        actuales = {p['tipo_plazo']: p['id_plazo']
                    for p in datos('GET', f'/conferencias/{id_conf}/plazos/', 'admin', 'ADMIN')}
        siguen = []
        for etapa in pendientes:
            inicio, fin = ventanas[etapa]
            cuerpo = {'fecha_inicio': iso(inicio), 'fecha_fin': iso(fin)}
            if etapa in actuales:
                respuesta = pedir('PATCH', f'/conferencias/{id_conf}/plazos/{actuales[etapa]}/',
                                  'admin', 'ADMIN', json=cuerpo)
            else:
                respuesta = pedir('POST', f'/conferencias/{id_conf}/plazos/', 'admin', 'ADMIN',
                                  json=dict(cuerpo, tipo_plazo=etapa))
            if respuesta.status_code >= 400:
                siguen.append(etapa)
                ultimo_error = respuesta.text[:300]
        if not siguen:
            return
        pendientes = siguen
    raise AssertionError(f'No se pudieron ordenar los plazos {pendientes}: {ultimo_error}')


def abrir_etapa(id_conf, etapa, fin_etapa=None):
    acomodar_plazos(id_conf, ventanas_para(etapa, fin_etapa))


def cambiar_fin_evaluacion(id_conf, fin):
    """Mueve el cierre del plazo de evaluación (lo demás se acomoda en orden)."""
    acomodar_plazos(id_conf, ventanas_para('EVALUACION', fin))


# ─────────────── artículos y proceso de revisión ───────────────

def crear_articulo(id_conf, id_linea, titulo, autor='autor'):
    """Registra el artículo y carga su versión original en PDF (etapa de postulación)."""
    articulo = datos('POST', '/articulos/', autor, json={
        'id_conferencia': id_conf, 'id_linea': id_linea, 'titulo': titulo,
        'resumen': 'Artículo creado por las pruebas automatizadas de la agenda.',
        'palabras_clave': 'pruebas, agenda, selenium', 'coautores': []})
    with open(PDF_V1, 'rb') as archivo:
        datos('POST', f'/articulos/{articulo["id_articulo"]}/versiones/', autor, 'AUTOR',
              files={'archivo': ('version1.pdf', archivo, 'application/pdf')})
    return articulo['id_articulo']


def asignar_y_aceptar(id_articulo, ids_evaluadores):
    datos('POST', f'/articulos/{id_articulo}/evaluadores/', 'comite', 'COMITE',
          json={'evaluadores': ids_evaluadores})
    for correo in EVALUADORES:
        datos('POST', f'/articulos/{id_articulo}/evaluaciones/aceptar/', correo, 'COMITE')


def registrar_evaluacion(id_articulo, correo, decision='ACEPTAR'):
    datos('POST', f'/articulos/{id_articulo}/evaluaciones/', correo, 'COMITE', json={
        'decision': decision, 'comentarios': 'Evaluación registrada por las pruebas automatizadas.',
        'calificaciones_por_dimension': [{'dimension': 'Originalidad', 'calificacion': 4}]})


def evaluar_y_decidir(id_articulo):
    for correo in EVALUADORES:
        registrar_evaluacion(id_articulo, correo)
    datos('POST', f'/articulos/{id_articulo}/decision-comite/', 'comite', 'COMITE', json={
        'decision': 'ACEPTADO', 'fundamentos': 'Cumple los criterios de la conferencia.'})


def cargar_version_corregida(id_articulo, autor='autor'):
    with open(PDF_V2, 'rb') as archivo:
        datos('POST', f'/articulos/{id_articulo}/versiones/', autor, 'AUTOR',
              files={'archivo': ('version2.pdf', archivo, 'application/pdf')})


def dar_avales(id_articulo):
    for correo in EVALUADORES:
        datos('POST', f'/articulos/{id_articulo}/aval/', correo, 'COMITE', json={
            'decision_aval': 'FAVORABLE', 'comentarios': 'Correcciones atendidas.'})


def estado_articulo(id_articulo):
    return datos('GET', f'/articulos/{id_articulo}/', 'comite', 'COMITE')['estado']


def articulos_con_aval(id_conf, articulos, sin_aval=()):
    """Lleva cada artículo de `articulos` ([(titulo, linea, autor)]) hasta CON AVAL PARA
    PRESENTACIÓN. Los de `sin_aval` solo se registran (quedan en REGISTRADO).
    Devuelve {titulo: id_articulo} con todos."""
    ids_evaluadores = asegurar_evaluadores()
    abrir_etapa(id_conf, 'POSTULACION')
    otros = {titulo: crear_articulo(id_conf, linea, titulo, autor) for titulo, linea, autor in sin_aval}
    ids = {titulo: crear_articulo(id_conf, linea, titulo, autor) for titulo, linea, autor in articulos}
    abrir_etapa(id_conf, 'EVALUACION')
    for id_articulo in ids.values():
        asignar_y_aceptar(id_articulo, ids_evaluadores)
        evaluar_y_decidir(id_articulo)
    abrir_etapa(id_conf, 'VERSIONES_CORREGIDAS')
    autores = {titulo: autor for titulo, _, autor in articulos}
    for titulo, id_articulo in ids.items():
        cargar_version_corregida(id_articulo, autores[titulo])
    abrir_etapa(id_conf, 'AVALES')
    for titulo, id_articulo in ids.items():
        dar_avales(id_articulo)
        estado = estado_articulo(id_articulo)
        assert estado == ESTADO_AVAL, f'«{titulo}» quedó en {estado}, no en {ESTADO_AVAL}'
    return {**ids, **otros}


# ─────────────── agenda (HU-022) ───────────────

def configurar_agenda(id_conf, configuracion):
    return datos('PUT', f'/conferencias/{id_conf}/configuracion-agenda/', 'comite', 'COMITE',
                 json=configuracion)


def consultar_agenda(id_conf):
    return datos('GET', f'/conferencias/{id_conf}/agenda/', 'comite', 'COMITE')


# ─────────────── recordatorios (HU-033) ───────────────

def ejecutar_recordatorios(clave):
    """Ejecuta el envío programado de recordatorios, como lo hace el cron del sistema."""
    respuesta = requests.post(f'{API}/recordatorios/ejecutar/', timeout=120,
                              headers={'X-Recordatorios-Token': clave})
    return respuesta
