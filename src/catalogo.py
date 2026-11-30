"""Esquema canónico del catálogo de Bocanada.

La planilla del cliente (una hoja por proveedor, sin formato estándar) se convierte a esta forma.
El motor solo conoce ItemCatalogo: si mañana el cliente entrega un CSV de su sistema de stock,
se reemplaza la ingesta y el motor no cambia.
"""

import csv
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, field_validator


# CSV anonimizado: es lo único que lee el motor (nunca data/raw/).
RUTA_CATALOGO = Path(__file__).resolve().parent.parent / "data" / "catalogo_ejemplo.csv"


class Problema(str, Enum):
    """Datos dudosos que se marcan en el ítem en lugar de descartarlo."""

    SIN_CODIGO = "sin_codigo"
    STOCK_NEGATIVO = "stock_negativo"
    SIN_STOCK_INFORMADO = "sin_stock_informado"
    CODIGO_DUPLICADO = "codigo_duplicado"  # el mismo código aparece en más de una hoja


class ItemCatalogo(BaseModel):
    """Un producto de una hoja de proveedor."""

    # Nombre de la hoja, sin espacios sobrantes.
    proveedor: str = Field(min_length=1, description="Nombre de la hoja del proveedor")
    # Opcional: algunas hojas (ZEUS, TACUBA, SAUVER, ZENGAZ) no tienen código.
    codigo: str | None = Field(default=None, description="Código del producto, si existe")
    # Obligatoria: una fila sin descripción no es un producto y se descarta en la ingesta.
    descripcion: str = Field(min_length=1, description="Descripción del producto")
    stock_general: float | None = Field(default=None, description="Stock total, incluyendo locales")
    stock_almacen: float | None = Field(default=None, description="Stock de la distribuidora")
    vendido_mes: float | None = Field(default=None, description="Ventas del mes (a confirmar)")
    # Texto libre tal cual: "1/2 BULTO", "5 UNIDADEES". Interpretarlo es trabajo del LLM más adelante.
    pedir_texto: str | None = Field(default=None, description="Cantidad a pedir, en texto libre")
    problemas: list[Problema] = Field(default_factory=list, description="Problemas detectados")

    # Limpia espacios y deja None donde solo había espacios: así "  " no cuenta como dato.
    @field_validator("proveedor", "descripcion", "codigo", "pedir_texto", mode="before")
    @classmethod
    def _limpiar(cls, valor):
        if isinstance(valor, str):
            valor = valor.strip()
        return valor

    @field_validator("codigo", "pedir_texto")
    @classmethod
    def _vacio_a_none(cls, valor: str | None) -> str | None:
        return valor or None

    @property
    def stock_locales(self) -> float | None:
        """Stock que está en los locales: general menos almacén."""
        if self.stock_general is None or self.stock_almacen is None:
            return None
        return self.stock_general - self.stock_almacen


def cargar_catalogo(ruta: Path | str = RUTA_CATALOGO) -> list[ItemCatalogo]:
    """Lee el CSV del catálogo. Las celdas vacías son None y los problemas vienen separados por ';'."""
    items = []
    with open(ruta, encoding="utf-8", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            datos = {clave: (valor if valor != "" else None) for clave, valor in fila.items()}
            problemas = datos.pop("problemas") or ""
            datos["problemas"] = [p for p in problemas.split(";") if p]
            items.append(ItemCatalogo(**datos))
    return items
