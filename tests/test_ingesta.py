"""Pruebas de la ingesta. Las planillas se arman en memoria con datos ficticios."""

import pytest
from openpyxl import Workbook

from catalogo import Problema
from ingesta import (
    construir_catalogo,
    generar_reporte,
    leer_hoja,
    leer_libro,
    marcar_duplicados,
)


# --- Encabezado por nombre ------------------------------------------------------
def test_hoja_tipica_mapea_columnas_por_nombre():
    filas = [
        ["", "", "PEDIR", "GENERAL ", "ALMACEN ", "VENDIDO "],
        ["C600", "4G 55% PRODUCTO UNO", 6, 12.0, 6.0, 0.0],
    ]
    r = leer_hoja("MONK ", filas)
    assert r.proveedor == "MONK"
    (item,) = r.items
    assert item.codigo == "C600"
    assert item.descripcion == "4G 55% PRODUCTO UNO"
    assert (item.stock_general, item.stock_almacen, item.vendido_mes) == (12.0, 6.0, 0.0)
    assert item.pedir_texto == "6"
    assert item.stock_locales == 6.0


def test_encabezado_en_segunda_fila():
    filas = [
        [None] * 6,
        ["", "", "PEDIR ", "GENERAL ", "ALMACEN ", "VENDIDO "],
        ["C1", "PRODUCTO", None, 3, 1, 0],
    ]
    r = leer_hoja("X", filas)
    assert len(r.items) == 1 and r.items[0].codigo == "C1"


def test_orden_de_columnas_distinto():
    filas = [
        ["", "", "PEDIR", "VENDIDO ", "GENERAL ", "ALMACEN"],
        ["C1", "PRODUCTO", "2 CAJAS", 5, 20, 8],
    ]
    (item,) = leer_hoja("X", filas).items
    assert (item.stock_general, item.stock_almacen, item.vendido_mes) == (20, 8, 5)
    assert item.pedir_texto == "2 CAJAS"


def test_orden_distinto_con_columna_final_vacia():
    filas = [
        ["", "", "GENERAL ", "ALMACEN ", "VENDIDO ", "PEDIR ", ""],
        ["C1", "PRODUCTO", 20, 8, 5, "1/2 BULTO ", ""],
    ]
    (item,) = leer_hoja("X", filas).items
    assert (item.stock_general, item.stock_almacen, item.vendido_mes) == (20, 8, 5)
    assert item.pedir_texto == "1/2 BULTO"


def test_encabezado_sin_distinguir_mayusculas():
    filas = [["", "", "pedir", "General", "almacen", "Vendido"], ["C1", "P", 1, 2, 1, 0]]
    (item,) = leer_hoja("X", filas).items
    assert item.stock_general == 2


# --- Código y descripción -------------------------------------------------------
def test_hoja_sin_columna_de_codigo():
    filas = [
        ["", "", "PEDIR", "GENERAL", "ALMACEN", "VENDIDO"],
        ["", "BANDEJA CON TAPA", "2  UNIDADES", 4.0, 2.0, 2.0],
    ]
    (item,) = leer_hoja("ZEUS", filas).items
    assert item.codigo is None
    assert item.descripcion == "BANDEJA CON TAPA"
    assert item.pedir_texto == "2  UNIDADES"
    assert Problema.SIN_CODIGO in item.problemas


def test_hoja_con_una_sola_columna_de_texto():
    filas = [["", "PEDIR", "GENERAL", "ALMACEN", "VENDIDO"], ["BANDEJA", 1, 4, 2, 2]]
    (item,) = leer_hoja("ZEUS", filas).items
    assert item.codigo is None and item.descripcion == "BANDEJA"
    assert item.stock_general == 4


# --- PEDIR ----------------------------------------------------------------------
def test_dos_columnas_pedir_usa_la_primera_como_texto():
    filas = [
        ["", "", "PEDIR ", "PEDIR"],
        ["D088", "CERRITO MARRON x 40gr (10)", "1 BULTO ", 200],
    ]
    (item,) = leer_hoja("OCB", filas).items
    assert item.pedir_texto == "1 BULTO"


def test_pedir_numerico_se_guarda_como_texto_limpio():
    filas = [["", "", "PEDIR"], ["A", "P1", 6], ["B", "P2", 2.5], ["C", "P3", "  "], ["D", "P4", None]]
    r = leer_hoja("X", filas)
    assert [i.pedir_texto for i in r.items] == ["6", "2.5", None, None]


# --- Problemas ------------------------------------------------------------------
def test_stock_negativo_y_sin_stock_informado():
    filas = [
        ["", "", "PEDIR", "GENERAL", "ALMACEN", "VENDIDO"],
        ["A", "NEGATIVO", None, -21.0, 0.0, 0.0],
        ["B", "SIN DATOS", None, None, None, None],
        ["C", "OK", None, 3, 1, 0],
    ]
    a, b, c = leer_hoja("X", filas).items
    assert Problema.STOCK_NEGATIVO in a.problemas
    assert Problema.SIN_STOCK_INFORMADO in b.problemas
    assert c.problemas == []


def test_fila_sin_descripcion_se_descarta_y_se_registra():
    filas = [
        ["", "", "PEDIR", "GENERAL", "ALMACEN", "VENDIDO"],
        ["A100", "", None, 1, 1, 1],
        ["B", "VALIDO", None, 1, 1, 1],
        [None, None, None, None, None, None],
    ]
    r = leer_hoja("X", filas)
    assert len(r.items) == 1
    assert r.filas_leidas == 2  # la fila totalmente vacía no cuenta
    assert len(r.descartadas) == 1
    assert r.descartadas[0].fila == 2
    assert "sin descripción" in r.descartadas[0].motivo


def test_numeros_como_texto_se_convierten():
    filas = [["", "", "GENERAL", "ALMACEN"], ["A", "P", "12", "3,5"]]
    (item,) = leer_hoja("X", filas).items
    assert (item.stock_general, item.stock_almacen) == (12.0, 3.5)


# --- Hojas sin encabezado -------------------------------------------------------
def test_hoja_solo_catalogo_descarta_titulos_y_notas():
    filas = [
        ["LINEA CLASICA", ""],
        ["BLACK", "10 UNDIADES"],
        ["VER SI POR BULTO HACEN DTO - PENDIENTE A CONFIRMAR", ""],
        ["WHITE", "5 UNIDADEES"],
    ]
    r = leer_hoja(" ZENGAZ ", filas)
    assert [(i.descripcion, i.pedir_texto) for i in r.items] == [
        ("BLACK", "10 UNDIADES"), ("WHITE", "5 UNIDADEES")]
    assert all(i.codigo is None for i in r.items)
    assert [d.texto for d in r.descartadas] == [
        "LINEA CLASICA", "VER SI POR BULTO HACEN DTO - PENDIENTE A CONFIRMAR"]
    assert all("título o nota" in d.motivo for d in r.descartadas)


def test_hoja_sin_encabezado_con_columnas_numericas_carga_solo_codigo_descripcion_pedir():
    filas = [
        [None] * 6,
        ["A10017", "BENCINA X150 (12)", "", 138.0, 122.0, 113.0],
        ["A10018", "OTRO PRODUCTO", "2 CAJAS", 10.0, 5.0, 1.0],
    ]
    r = leer_hoja("CLAER", filas)
    a, b = r.items
    assert a.codigo == "A10017" and a.pedir_texto is None
    assert b.pedir_texto == "2 CAJAS"
    assert a.stock_general is None and a.vendido_mes is None
    assert Problema.SIN_STOCK_INFORMADO in a.problemas
    assert any("sin encabezado con columnas numéricas" in n for n in r.notas)


def test_hoja_vacia_no_falla():
    r = leer_hoja("VACIA", [[None, None], [None, None]])
    assert r.items == [] and r.filas_leidas == 0


# --- Duplicados -----------------------------------------------------------------
def _hoja_con_codigo(nombre, codigo):
    return leer_hoja(nombre, [["", "", "GENERAL"], [codigo, "PRODUCTO", 1]])


def test_codigo_repetido_entre_hojas_se_marca_en_todas():
    r1, r2, r3 = (_hoja_con_codigo("LION 1", "L1"), _hoja_con_codigo("LION 2", "l1 "),
                  _hoja_con_codigo("OTRA", "Z9"))
    marcar_duplicados([r1, r2, r3])
    assert Problema.CODIGO_DUPLICADO in r1.items[0].problemas
    assert Problema.CODIGO_DUPLICADO in r2.items[0].problemas
    assert Problema.CODIGO_DUPLICADO not in r3.items[0].problemas


def test_mismo_codigo_dentro_de_una_hoja_no_es_duplicado_entre_hojas():
    r = leer_hoja("X", [["", "", "GENERAL"], ["A", "P1", 1], ["A", "P2", 1]])
    marcar_duplicados([r])
    assert all(Problema.CODIGO_DUPLICADO not in i.problemas for i in r.items)


def test_no_duplica_marca_si_se_llama_dos_veces():
    r1, r2 = _hoja_con_codigo("A", "L1"), _hoja_con_codigo("B", "L1")
    marcar_duplicados([r1, r2])
    marcar_duplicados([r1, r2])
    assert r1.items[0].problemas.count(Problema.CODIGO_DUPLICADO) == 1


def test_construir_catalogo_junta_items_y_marca_duplicados():
    r1, r2 = _hoja_con_codigo("A", "L1"), _hoja_con_codigo("B", "L1")
    items = construir_catalogo([r1, r2])
    assert len(items) == 2
    assert all(Problema.CODIGO_DUPLICADO in i.problemas for i in items)


# --- Lectura del libro ----------------------------------------------------------
def test_leer_libro_lee_todas_las_hojas_y_limpia_nombres(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "MONK "
    ws.append(["", "", "PEDIR", "GENERAL ", "ALMACEN ", "VENDIDO "])
    ws.append(["C600", "PRODUCTO UNO", 6, 12.0, 6.0, 0.0])
    ws2 = wb.create_sheet(" CLAER - LLAMITA ")
    ws2.append(["LINEA CLASICA", None])
    ws2.append(["BLACK", "10 UNDIADES"])
    ruta = tmp_path / "lista.xlsx"
    wb.save(ruta)

    resultados = leer_libro(ruta)
    assert [r.proveedor for r in resultados] == ["MONK", "CLAER - LLAMITA"]
    assert resultados[0].items[0].codigo == "C600"
    assert resultados[1].items[0].descripcion == "BLACK"


# --- Reporte --------------------------------------------------------------------
def test_reporte_incluye_resumen_por_hoja_descartes_problemas_y_duplicados():
    r1 = leer_hoja("ZENGAZ", [["TITULO", ""], ["BLACK", "1"]])
    r2 = leer_hoja("A", [["", "", "GENERAL", "ALMACEN", "VENDIDO"], ["L1", "P", -1, 0, 0]])
    r3 = leer_hoja("B", [["", "", "GENERAL", "ALMACEN", "VENDIDO"], ["L1", "Q", 1, 0, 0]])
    marcar_duplicados([r1, r2, r3])
    texto = generar_reporte([r1, r2, r3])
    assert "ZENGAZ" in texto
    assert "TITULO" in texto
    assert "título o nota" in texto
    assert "stock_negativo" in texto
    assert "codigo_duplicado" in texto
    assert "L1" in texto
    assert "A, B" in texto  # hojas donde aparece el código duplicado
    assert "Ítems cargados" in texto


def test_reporte_menciona_notas_de_hoja():
    r = leer_hoja("CLAER", [["A1", "P", "", 1.0, 1.0, 1.0]])
    assert "sin encabezado con columnas numéricas" in generar_reporte([r])


# --- Regresiones de la planilla real (datos ficticios) ----------------------------------
def test_sin_encabezado_con_numeros_guardados_como_texto():
    # En la planilla real los números vienen como texto ('138.00'): igual cuentan como columnas numéricas.
    filas = [
        [None, None, None],
        ["A10017", "BENCINA X150 (12)", None, "138.00", "122.00", "113.00"],
        ["A10330", "OTRA BENCINA", "240 UNIDADES", "1.00", "-2.00", "131.00"],
    ]
    r = leer_hoja("CLAER", filas)
    a, b = r.items
    assert (a.codigo, a.descripcion, a.pedir_texto) == ("A10017", "BENCINA X150 (12)", None)
    assert (b.codigo, b.descripcion, b.pedir_texto) == ("A10330", "OTRA BENCINA", "240 UNIDADES")
    assert any("sin encabezado con columnas numéricas" in n for n in r.notas)
    assert r.descartadas == []


def test_sin_encabezado_codigo_se_detecta_por_contenido_no_por_posicion():
    filas = [
        [None, "AB123", "PRODUCTO DESPLAZADO", "2 CAJAS", "5.00", "1.00", "2.00"],
        ["", "", "CIG. UNO X20", "1 BULTO"],
    ]
    a, b = leer_hoja("X", filas).items
    assert (a.codigo, a.descripcion, a.pedir_texto) == ("AB123", "PRODUCTO DESPLAZADO", "2 CAJAS")
    assert (b.codigo, b.descripcion, b.pedir_texto) == (None, "CIG. UNO X20", "1 BULTO")


def test_catalogo_sin_encabezado_una_descripcion_parecida_a_codigo_no_rompe():
    r = leer_hoja("X", [["BLACK", "10 UNIDADES"], ["LINEA CLASICA", ""]])
    assert [(i.codigo, i.descripcion) for i in r.items] == [(None, "BLACK")]


def test_bloque_inferior_con_otro_formato_en_hoja_con_encabezado():
    filas = [
        ["", "", "PEDIR", "GENERAL", "ALMACEN", "VENDIDO"],
        ["LI24", "FILTRO UNO", "1 BULTO ", 148, 104, 105],
        [None] * 4,
        [None, None, "CIG. UNO GOLDEN x20 BOX (10)", "1 BULTO"],
        [None, None, "CIG. DOS x20", "3 BULTOS"],
    ]
    r = leer_hoja("LIBELLA", filas)
    assert len(r.items) == 3 and r.descartadas == []
    b = r.items[1]
    assert (b.codigo, b.descripcion, b.pedir_texto) == (None, "CIG. UNO GOLDEN x20 BOX (10)", "1 BULTO")
    assert Problema.SIN_CODIGO in b.problemas
    assert b.stock_general is None


def test_encabezado_repetido_dentro_de_la_hoja_se_descarta():
    filas = [
        ["", "", "PEDIR", "GENERAL", "ALMACEN", "VENDIDO"],
        ["A100", "PRODUCTO", None, 1, 1, 1],
        [None, None, "PEDIR", "GENERAL", None, None],
    ]
    r = leer_hoja("STAMPS", filas)
    assert len(r.items) == 1
    assert [d.motivo for d in r.descartadas] == ["encabezado repetido"]
