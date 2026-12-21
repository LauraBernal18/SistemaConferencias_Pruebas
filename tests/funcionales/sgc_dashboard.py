"""Utilidades para probar el dashboard del administrador y el comité (HU-026, HU-028 y HU-029).

El dashboard está en la pantalla de inicio del administrador y del comité. Tiene un selector de
conferencia (#conferencia-dashboard), cinco tarjetas (article con aria-label = título de la
tarjeta) y cuatro gráficos (article con un h3 que tiene el título del gráfico).
"""
import time

from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait

from sgc_articulos import cambiar_usuario
from sgc_helpers import body

ESPERA = 90
DATOS_LISTOS = 'Datos actualizados desde el sistema'


def esperar(driver, condicion, mensaje=''):
    return WebDriverWait(driver, ESPERA, ignored_exceptions=(
        NoSuchElementException, StaleElementReferenceException)).until(condicion, mensaje)


def elegir_conferencia(driver, id_conferencia):
    """Elige la conferencia en el selector y espera a que lleguen sus datos."""
    esperar(driver, lambda d: d.find_element(
        By.CSS_SELECTOR, f'#conferencia-dashboard option[value="{id_conferencia}"]'),
        f'La conferencia {id_conferencia} no aparece en el selector del dashboard')
    selector = Select(driver.find_element(By.ID, 'conferencia-dashboard'))
    selector.select_by_value(str(id_conferencia))
    esperar(driver, lambda d: DATOS_LISTOS in body(d)
            and not d.find_elements(By.CSS_SELECTOR, '[aria-label="Consultando datos de la conferencia"]'),
            'El dashboard no terminó de cargar los datos de la conferencia')


def abrir_dashboard(driver, usuario, id_conferencia):
    """Inicia sesión con `usuario` y deja el dashboard en la conferencia indicada."""
    cambiar_usuario(driver, usuario)
    esperar(driver, lambda d: d.find_element(By.ID, 'conferencia-dashboard'),
            'La pantalla de inicio no muestra el dashboard')
    elegir_conferencia(driver, id_conferencia)


def recargar_dashboard(driver, id_conferencia):
    """Recarga la página (los datos se vuelven a consultar) y elige otra vez la conferencia."""
    driver.refresh()
    esperar(driver, lambda d: d.find_element(By.ID, 'conferencia-dashboard'))
    elegir_conferencia(driver, id_conferencia)


def tarjeta(driver, titulo):
    """(número grande, texto de apoyo) de la tarjeta con ese título."""
    articulo = driver.find_element(By.CSS_SELECTOR, f'article[aria-label="{titulo}"]')
    textos = articulo.find_elements(By.TAG_NAME, 'p')
    return textos[0].text.strip(), textos[-1].text.strip()


def grafico(driver, titulo):
    """Elemento del gráfico con ese título (para leer su texto o buscar dentro)."""
    return driver.find_element(By.XPATH, f'//article[.//h3[normalize-space()="{titulo}"]]')


def texto_grafico(driver, titulo):
    return grafico(driver, titulo).text


def etiquetas_eje(driver, titulo):
    """Etiquetas del eje de categorías del gráfico (ApexCharts las dibuja como texto SVG)."""
    elementos = grafico(driver, titulo).find_elements(By.CSS_SELECTOR, '.apexcharts-yaxis-texts-g text')
    etiquetas = []
    for elemento in elementos:
        # Una etiqueta larga se parte en varias líneas (tspan): se vuelven a unir con espacio.
        partes = [t.text.strip() for t in elemento.find_elements(By.TAG_NAME, 'tspan') if t.text.strip()]
        texto = ' '.join(partes) if partes else elemento.text.strip()
        if texto:
            etiquetas.append(texto)
    return etiquetas


def valores_barras(driver, titulo):
    """Números que el gráfico muestra sobre las barras. Se espera a que termine la animación
    de las barras, porque los números aparecen al final."""
    def leer(d):
        elementos = grafico(d, titulo).find_elements(By.CSS_SELECTOR, '.apexcharts-datalabel')
        return [e.text.strip() for e in elementos if e.text.strip()]
    try:
        WebDriverWait(driver, 10, ignored_exceptions=(StaleElementReferenceException,)).until(
            lambda d: leer(d))
    except Exception:
        return []
    time.sleep(1)
    return leer(driver)
