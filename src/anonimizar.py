"""Anonimización del catálogo: así el CSV de ejemplo puede ir al repositorio.

Por producto se elige un factor aleatorio entre 0,5 y 1,5 (con semilla fija, reproducible) y se
aplica a los tres números. Se conservan descripciones, códigos y pedir_texto (son marcas públicas
y son el material de prueba).

Tradeoff: con un solo factor por producto se conservan las proporciones entre columnas. Alcanza
para el curso, pero no protegería frente a alguien que conozca uno de los valores reales.
"""

import math
import random

from catalogo import ItemCatalogo

SEMILLA = 42
FACTOR_MINIMO = 0.5
FACTOR_MAXIMO = 1.5
CAMPOS_NUMERICOS = ("stock_general", "stock_almacen", "vendido_mes")


def _escalar(valor: float | None, factor: float) -> float | None:
    """Multiplica y redondea a entero conservando el cero, el signo y el orden entre valores."""
    if valor is None:
        return None
    if valor == 0:
        return 0.0
    redondeado = math.floor(valor * factor + 0.5)  # redondeo monótono: x <= y => f(x) <= f(y)
    # Lo que no era cero no puede volverse cero, ni cambiar de signo.
    return float(max(1, redondeado) if valor > 0 else min(-1, redondeado))


def anonimizar(items: list[ItemCatalogo], semilla: int = SEMILLA) -> list[ItemCatalogo]:
    """Devuelve copias con los números escalados. No modifica los ítems recibidos."""
    azar = random.Random(semilla)
    anonimos = []
    for item in items:
        factor = azar.uniform(FACTOR_MINIMO, FACTOR_MAXIMO)  # siempre se sortea: orden estable
        cambios = {campo: _escalar(getattr(item, campo), factor) for campo in CAMPOS_NUMERICOS}
        anonimos.append(item.model_copy(update=cambios, deep=True))
    return anonimos
