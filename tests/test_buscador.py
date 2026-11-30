"""Pruebas del buscador léxico top-k."""

from buscador import buscar, normalizar
from catalogo import ItemCatalogo, cargar_catalogo


def item(codigo, descripcion, proveedor="PROV"):
    return ItemCatalogo(proveedor=proveedor, codigo=codigo, descripcion=descripcion)


CATALOGO = [
    item("LI24", "FILTRO LIBELLA EXTRA SLIM (26)", "LIBELLA  FLANDRIA"),
    item("LI29", "FILTRO LIBELLA MENTHOL (20)", "LIBELLA  FLANDRIA"),
    item("A10013", "GAS CLAER 250 CC (12)", "CLAER  LLAMITA"),
    item("A10014", "GAS CLAER 325 CC (12)", "CLAER  LLAMITA"),
    item("DPCL0100-2", "PAPEL DE LIAR BLANCO", "DP"),
    item(None, "ENCENDEDOR ZENGAZ", "ZENGAZ"),
]


def test_normalizar_saca_acentos_mayusculas_y_signos():
    assert normalizar("¿Cuánto STOCK hay, de Él?") == "cuanto stock hay de el"


def test_codigo_exacto_en_la_consulta_gana_siempre():
    r = buscar("¿Cuánto stock hay de LI29 y cuánto se vendió?", CATALOGO)
    assert r[0].codigo == "LI29"


def test_codigo_en_minusculas_tambien_se_encuentra():
    assert buscar("stock de li29 por favor", CATALOGO)[0].codigo == "LI29"


def test_codigo_con_guion():
    assert buscar("hay dpcl0100-2 en stock?", CATALOGO)[0].codigo == "DPCL0100-2"


def test_parametro_codigo_producto_tiene_prioridad():
    r = buscar("filtros libella menthol", CATALOGO, codigo="LI24")
    assert r[0].codigo == "LI24"


def test_busca_por_palabras_de_descripcion_y_proveedor():
    r = buscar("¿Cuántos gas Claer de 250 cc tenemos?", CATALOGO)
    assert r[0].codigo == "A10013"


def test_ignora_plural_simple():
    codigos = {i.codigo for i in buscar("filtros Libella", CATALOGO)}
    assert codigos == {"LI24", "LI29"}


def test_respeta_el_tope_k():
    assert len(buscar("filtro libella", CATALOGO, k=1)) == 1


def test_sin_coincidencias_devuelve_lista_vacia():
    assert buscar("¿Quién ganó el partido de anoche?", CATALOGO) == []


def test_en_el_catalogo_real_las_consultas_de_la_consigna_encuentran_su_codigo():
    catalogo = cargar_catalogo()
    assert "LI29" in {i.codigo for i in buscar("¿Cuánto stock hay de LI29?", catalogo)}
    assert "A10013" in {i.codigo for i in
                        buscar("¿Cuántos gas Claer de 250 cc tenemos?", catalogo)}
    libella = buscar("¿Qué tenemos anotado para pedir de filtros Libella?", catalogo)
    assert len(libella) == 8 and all("LIBELLA" in i.proveedor for i in libella)
