"""Pruebas del esquema canónico del catálogo."""

import pytest
from pydantic import ValidationError

from catalogo import ItemCatalogo, Problema


def test_item_minimo_solo_exige_proveedor_y_descripcion():
    item = ItemCatalogo(proveedor="MONK", descripcion="PRODUCTO X")
    assert item.codigo is None
    assert item.stock_general is None
    assert item.pedir_texto is None
    assert item.problemas == []


def test_descripcion_vacia_se_rechaza():
    with pytest.raises(ValidationError):
        ItemCatalogo(proveedor="MONK", descripcion="   ")


def test_proveedor_vacio_se_rechaza():
    with pytest.raises(ValidationError):
        ItemCatalogo(proveedor="", descripcion="PRODUCTO X")


def test_textos_se_limpian_de_espacios():
    item = ItemCatalogo(proveedor=" MONK ", descripcion=" X ", codigo=" A1 ", pedir_texto=" 1 BULTO ")
    assert (item.proveedor, item.descripcion, item.codigo, item.pedir_texto) == (
        "MONK", "X", "A1", "1 BULTO")


def test_codigo_y_pedir_vacios_pasan_a_none():
    item = ItemCatalogo(proveedor="M", descripcion="X", codigo="  ", pedir_texto="")
    assert item.codigo is None and item.pedir_texto is None


def test_stock_locales_es_general_menos_almacen():
    item = ItemCatalogo(proveedor="M", descripcion="X", stock_general=12, stock_almacen=5)
    assert item.stock_locales == 7


def test_stock_locales_es_none_si_falta_algun_dato():
    assert ItemCatalogo(proveedor="M", descripcion="X", stock_general=12).stock_locales is None
    assert ItemCatalogo(proveedor="M", descripcion="X", stock_almacen=1).stock_locales is None


def test_problemas_validos():
    assert {p.value for p in Problema} == {
        "sin_codigo", "stock_negativo", "sin_stock_informado", "codigo_duplicado"}


def test_problema_invalido_se_rechaza():
    with pytest.raises(ValidationError):
        ItemCatalogo(proveedor="M", descripcion="X", problemas=["inventado"])


# --- Carga desde el CSV anonimizado -------------------------------------------------
def test_cargar_catalogo_lee_el_csv_y_separa_problemas(tmp_path):
    from catalogo import cargar_catalogo

    csv = tmp_path / "c.csv"
    csv.write_text(
        "proveedor,codigo,descripcion,stock_general,stock_almacen,vendido_mes,pedir_texto,problemas\n"
        "LIBELLA,LI29,FILTRO MENTHOL,5,-12,73,3 BULTOS,stock_negativo;codigo_duplicado\n"
        "ZEUS,,SIN CODIGO,,,,,sin_codigo\n",
        encoding="utf-8",
    )
    items = cargar_catalogo(csv)
    assert len(items) == 2
    assert items[0].codigo == "LI29" and items[0].stock_almacen == -12
    assert items[0].problemas == [Problema.STOCK_NEGATIVO, Problema.CODIGO_DUPLICADO]
    assert items[1].codigo is None and items[1].stock_general is None
    assert items[1].problemas == [Problema.SIN_CODIGO]


def test_cargar_catalogo_real_tiene_2205_items():
    from catalogo import cargar_catalogo

    assert len(cargar_catalogo()) == 2205
