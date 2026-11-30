"""Pruebas de la línea de comandos de la ingesta (con archivos temporales)."""

import csv

from openpyxl import Workbook

from ingesta import main


def _planilla(ruta):
    wb = Workbook()
    ws = wb.active
    ws.title = "MONK "
    ws.append(["", "", "PEDIR", "GENERAL ", "ALMACEN ", "VENDIDO "])
    ws.append(["C600", "PRODUCTO UNO", 6, 100, 40, 20])
    ws.append(["C601", "PRODUCTO DOS", None, -21, 0, 0])
    wb.create_sheet("OTRA").append(["TITULO", None])
    wb.save(ruta)


def test_main_genera_csv_anonimizado_y_reporte(tmp_path):
    entrada = tmp_path / "lista.xlsx"
    _planilla(entrada)
    salida_csv, salida_md = tmp_path / "out" / "cat.csv", tmp_path / "out" / "rep.md"

    codigo = main([str(entrada), "--csv", str(salida_csv), "--reporte", str(salida_md)])

    assert codigo == 0
    with salida_csv.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    assert [f["codigo"] for f in filas] == ["C600", "C601"]
    assert filas[0]["proveedor"] == "MONK"
    assert filas[0]["pedir_texto"] == "6"
    assert filas[0]["descripcion"] == "PRODUCTO UNO"
    assert filas[0]["stock_general"] != "100" or filas[0]["stock_almacen"] != "40"  # anonimizado
    assert int(filas[1]["stock_general"]) < 0
    assert filas[1]["problemas"] == "stock_negativo"
    reporte = salida_md.read_text(encoding="utf-8")
    assert "MONK" in reporte and "TITULO" in reporte


def test_main_es_reproducible_con_la_misma_semilla(tmp_path):
    entrada = tmp_path / "lista.xlsx"
    _planilla(entrada)
    for nombre in ("a", "b"):
        main([str(entrada), "--csv", str(tmp_path / f"{nombre}.csv"),
              "--reporte", str(tmp_path / f"{nombre}.md"), "--semilla", "5"])
    assert (tmp_path / "a.csv").read_text() == (tmp_path / "b.csv").read_text()


def test_main_falla_con_mensaje_si_no_existe_la_planilla(tmp_path, capsys):
    codigo = main([str(tmp_path / "no_existe.xlsx"), "--csv", str(tmp_path / "c.csv"),
                   "--reporte", str(tmp_path / "r.md")])
    assert codigo == 1
    assert "no existe" in capsys.readouterr().err
    assert not (tmp_path / "c.csv").exists()
