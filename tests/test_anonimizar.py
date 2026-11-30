"""Pruebas de la anonimización con semilla fija."""

from catalogo import ItemCatalogo, Problema
from anonimizar import anonimizar


def _item(general, almacen, vendido, descripcion="PRODUCTO", **extra):
    return ItemCatalogo(proveedor="MONK", descripcion=descripcion, stock_general=general,
                        stock_almacen=almacen, vendido_mes=vendido, **extra)


def _catalogo():
    return [_item(g, a, v, descripcion=f"P{i}")
            for i, (g, a, v) in enumerate([(12, 6, 3), (100, 40, 25), (7, 7, 0), (-21, 0, 4),
                                           (1, 1, 1), (500, 120, 60), (0, 0, 0)] * 10)]


def test_misma_semilla_mismo_resultado():
    assert anonimizar(_catalogo(), semilla=7) == anonimizar(_catalogo(), semilla=7)


def test_semillas_distintas_dan_resultados_distintos():
    assert anonimizar(_catalogo(), semilla=1) != anonimizar(_catalogo(), semilla=2)


def test_no_modifica_los_items_originales():
    originales = _catalogo()
    copia = [i.model_copy(deep=True) for i in originales]
    anonimizar(originales)
    assert originales == copia


def test_descripcion_codigo_pedir_proveedor_y_problemas_quedan_iguales():
    item = _item(10, 5, 1, codigo="C1", pedir_texto="1/2 BULTO", problemas=[Problema.SIN_CODIGO])
    (anonimo,) = anonimizar([item])
    for campo in ("proveedor", "codigo", "descripcion", "pedir_texto", "problemas"):
        assert getattr(anonimo, campo) == getattr(item, campo)


def test_numeros_son_enteros():
    for item in anonimizar(_catalogo()):
        for v in (item.stock_general, item.stock_almacen, item.vendido_mes):
            assert v == int(v)


def test_cero_sigue_siendo_cero_y_none_sigue_siendo_none():
    (a, b) = anonimizar([_item(0, 0, 0), _item(None, None, None)])
    assert (a.stock_general, a.stock_almacen, a.vendido_mes) == (0, 0, 0)
    assert (b.stock_general, b.stock_almacen, b.vendido_mes) == (None, None, None)


def test_signo_se_conserva_y_lo_no_cero_no_se_vuelve_cero():
    originales, anonimos = _catalogo(), anonimizar(_catalogo())
    for o, a in zip(originales, anonimos):
        for campo in ("stock_general", "stock_almacen", "vendido_mes"):
            ov, av = getattr(o, campo), getattr(a, campo)
            assert (ov > 0) == (av > 0) and (ov < 0) == (av < 0)


def test_general_mayor_o_igual_que_almacen_se_conserva():
    for o, a in zip(_catalogo(), anonimizar(_catalogo())):
        if o.stock_general >= o.stock_almacen:
            assert a.stock_general >= a.stock_almacen


def test_factor_entre_medio_y_uno_y_medio():
    (a,) = anonimizar([_item(1000, 400, 200)])
    assert 500 <= a.stock_general <= 1500
    # Un solo factor por producto: las proporciones se conservan (salvo redondeo).
    assert abs(a.stock_almacen / a.stock_general - 0.4) < 0.01
    assert abs(a.vendido_mes / a.stock_general - 0.2) < 0.01
