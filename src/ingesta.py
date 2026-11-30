"""Ingesta de la lista de pedido de Bocanada: planilla del cliente -> catálogo canónico.

Flujo (las funciones son puras; solo leer_libro y main tocan el disco):

    planilla .xlsx --leer_libro--> [ResultadoHoja] --construir_catalogo--> [ItemCatalogo]
                                         |                                      |
                                         +--generar_reporte--> .md              +--anonimizar--> .csv

Uso:
    uv run python src/ingesta.py data/raw/lista_pedido.xlsx
"""

import argparse
import csv
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from catalogo import ItemCatalogo, Problema

RAIZ = Path(__file__).resolve().parent.parent
FILAS_PARA_BUSCAR_ENCABEZADO = 5
# Un código es un token corto: letras y números, por ejemplo C600, LI24, A10017 o AB12-3.
PATRON_CODIGO = re.compile(r"^[A-Z]{1,4}\d{2,6}(-\d+)?$")
NOMBRES_ENCABEZADO = {"GENERAL", "ALMACEN", "VENDIDO", "PEDIR"}
NOTA_SIN_ENCABEZADO_NUMERICO = (
    "sin encabezado con columnas numéricas: solo se cargan código, descripción y pedir; "
    "se ignoran las columnas numéricas porque no se sabe qué significa cada una")


@dataclass
class DescarteFila:
    """Una fila que no se convirtió en ítem, con el motivo."""

    fila: int  # número de fila en la hoja, empezando en 1
    motivo: str
    texto: str


@dataclass
class ResultadoHoja:
    """Lo que salió de leer una hoja: ítems, descartes y notas para el reporte."""

    proveedor: str
    filas_leidas: int = 0  # filas con algún contenido debajo del encabezado
    items: list[ItemCatalogo] = field(default_factory=list)
    descartadas: list[DescarteFila] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)


# --- Utilidades de celdas -----------------------------------------------------------
def _normalizar(valor) -> str:
    """Mayúsculas, sin espacios sobrantes y sin tildes: 'Almacén ' -> 'ALMACEN'."""
    texto = unicodedata.normalize("NFD", str(valor if valor is not None else ""))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return texto.strip().upper()


def _celda(fila, indice):
    if indice is None or indice >= len(fila):
        return None
    return fila[indice]


def _vacia(valor) -> bool:
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _es_numero(valor) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _a_numero(valor) -> float | None:
    """Número o texto numérico ('12', '3,5') -> float; cualquier otra cosa -> None."""
    if _es_numero(valor):
        return float(valor)
    if isinstance(valor, str):
        try:
            return float(valor.strip().replace(",", "."))
        except ValueError:
            return None
    return None


def _a_texto(valor) -> str | None:
    """Siempre texto limpio o None: 6 -> '6', 2.5 -> '2.5', ' 1 BULTO ' -> '1 BULTO'."""
    if _vacia(valor):
        return None
    if _es_numero(valor):
        return str(int(valor)) if float(valor).is_integer() else str(valor)
    return str(valor).strip()


def _texto_fila(fila) -> str:
    return " | ".join(str(c).strip() for c in fila if not _vacia(c))


def _asignar_textos(fila) -> tuple[str | None, str | None, str | None]:
    """(código, descripción, pedir) según el contenido de las celdas, no su posición.

    Se miran las celdas de texto en orden (los números, incluso guardados como texto, se
    ignoran). Si la primera parece un código, es el código; después vienen descripción y pedir.
    """
    textos = [str(c).strip() for c in fila if not _vacia(c) and _a_numero(c) is None]
    codigo = None
    if textos and PATRON_CODIGO.match(textos[0].upper()):
        codigo = textos.pop(0)
    descripcion = textos[0] if textos else None
    pedir = textos[1] if len(textos) > 1 else None
    return codigo, descripcion, pedir


# --- Detección de encabezado --------------------------------------------------------
def _buscar_encabezado(filas) -> tuple[int, dict[str, list[int]]] | None:
    """Busca en las primeras filas la que tiene GENERAL/ALMACEN/VENDIDO/PEDIR.

    Devuelve (índice de la fila, {nombre: [columnas]}). PEDIR puede aparecer dos veces.
    """
    for indice, fila in enumerate(filas[:FILAS_PARA_BUSCAR_ENCABEZADO]):
        columnas: dict[str, list[int]] = defaultdict(list)
        for columna, valor in enumerate(fila):
            nombre = _normalizar(valor)
            if nombre in NOMBRES_ENCABEZADO:
                columnas[nombre].append(columna)
        if columnas:
            return indice, dict(columnas)
    return None


def _marcar_problemas(item: ItemCatalogo) -> None:
    if item.codigo is None:
        item.problemas.append(Problema.SIN_CODIGO)
    if any(v is not None and v < 0 for v in (item.stock_general, item.stock_almacen)):
        item.problemas.append(Problema.STOCK_NEGATIVO)
    if item.stock_general is None and item.stock_almacen is None and item.vendido_mes is None:
        item.problemas.append(Problema.SIN_STOCK_INFORMADO)


# --- Lectura de una hoja -------------------------------------------------------------
def leer_hoja(nombre: str, filas: list) -> ResultadoHoja:
    """Convierte las filas de una hoja en ítems. No toca el disco."""
    resultado = ResultadoHoja(proveedor=nombre.strip())
    encabezado = _buscar_encabezado(filas)
    if encabezado is not None:
        _leer_con_encabezado(resultado, filas, *encabezado)
    else:
        _leer_sin_encabezado(resultado, filas)
    return resultado


def _leer_con_encabezado(resultado, filas, indice_encabezado, columnas) -> None:
    # Reglas 1 y 2: las columnas se ubican por nombre. Las que están a la izquierda de la
    # primera columna con nombre son texto: [código, descripción] o solo [descripción].
    primera = min(c for cols in columnas.values() for c in cols)
    izquierda = list(range(primera))
    col_codigo = izquierda[0] if len(izquierda) >= 2 else None
    col_descripcion = izquierda[1] if len(izquierda) >= 2 else (izquierda[0] if izquierda else None)
    if col_descripcion is None:
        resultado.notas.append("encabezado sin columna de descripción: no se cargó ningún ítem")
    # Regla 4: con dos columnas PEDIR se usa la primera (la de texto) y se ignora la otra.
    col_pedir = columnas.get("PEDIR", [None])[0]
    if len(columnas.get("PEDIR", [])) > 1:
        resultado.notas.append("dos columnas PEDIR: se usa la primera como texto y se ignora la otra")

    for numero, fila in enumerate(filas, start=1):
        if numero <= indice_encabezado + 1 or all(_vacia(c) for c in fila):
            continue
        resultado.filas_leidas += 1
        if any(_normalizar(c) in NOMBRES_ENCABEZADO for c in fila):
            # Otro encabezado a mitad de la hoja: no es un producto.
            resultado.descartadas.append(DescarteFila(numero, "encabezado repetido", _texto_fila(fila)))
            continue
        codigo = _celda(fila, col_codigo)
        descripcion = _celda(fila, col_descripcion)
        pedir = _celda(fila, col_pedir)
        if _vacia(descripcion):
            # Bloque con otro formato dentro de la misma hoja (por ejemplo, filas inferiores sin
            # código con la descripción y el pedir en otras columnas): se busca por contenido.
            codigo, descripcion, pedir = _asignar_textos(fila)
            if _vacia(descripcion):
                resultado.descartadas.append(
                    DescarteFila(numero, "sin descripción", _texto_fila(fila)))
                continue

        def numero_de(nombre):
            return _a_numero(_celda(fila, columnas.get(nombre, [None])[0]))

        item = ItemCatalogo(
            proveedor=resultado.proveedor,
            codigo=_a_texto(codigo),
            descripcion=str(descripcion),
            stock_general=numero_de("GENERAL"),
            stock_almacen=numero_de("ALMACEN"),
            vendido_mes=numero_de("VENDIDO"),
            pedir_texto=_a_texto(pedir),
        )
        _marcar_problemas(item)
        resultado.items.append(item)


def _leer_sin_encabezado(resultado, filas) -> None:
    contenido = [(n, f) for n, f in enumerate(filas, start=1) if not all(_vacia(c) for c in f)]
    # Regla 3: si hay números a partir de la cuarta columna, la hoja tiene stock pero no
    # encabezado. Como no sabemos qué es cada número, cargamos solo código/descripción/pedir.
    # Los números pueden venir guardados como texto ('138.00'): también cuentan.
    con_numeros = any(not _vacia(c) and _a_numero(c) is not None
                      for _, f in contenido for c in f[3:])
    if con_numeros:
        resultado.notas.append(NOTA_SIN_ENCABEZADO_NUMERICO)

    for numero, fila in contenido:
        resultado.filas_leidas += 1
        codigo, descripcion, pedir = _asignar_textos(fila)
        if _vacia(descripcion):
            resultado.descartadas.append(DescarteFila(numero, "sin descripción", _texto_fila(fila)))
            continue
        # Hoja de solo catálogo: sin segunda columna no se puede distinguir un producto de un
        # título de sección o una nota, así que se descarta y queda en el reporte.
        if not con_numeros and _vacia(pedir):
            resultado.descartadas.append(
                DescarteFila(numero, "título o nota (sin segunda columna)", _texto_fila(fila)))
            continue
        item = ItemCatalogo(
            proveedor=resultado.proveedor,
            codigo=_a_texto(codigo),
            descripcion=str(descripcion),
            pedir_texto=_a_texto(pedir),
        )
        _marcar_problemas(item)
        resultado.items.append(item)


# --- Duplicados entre hojas ----------------------------------------------------------
def marcar_duplicados(resultados: list[ResultadoHoja]) -> None:
    """Regla 5: un código que aparece en más de una hoja se marca en todas sus apariciones."""
    hojas_por_codigo: dict[str, set[str]] = defaultdict(set)
    for resultado in resultados:
        for item in resultado.items:
            if item.codigo:
                hojas_por_codigo[item.codigo.upper()].add(resultado.proveedor)
    for resultado in resultados:
        for item in resultado.items:
            es_duplicado = item.codigo and len(hojas_por_codigo[item.codigo.upper()]) > 1
            if es_duplicado and Problema.CODIGO_DUPLICADO not in item.problemas:
                item.problemas.append(Problema.CODIGO_DUPLICADO)


def construir_catalogo(resultados: list[ResultadoHoja]) -> list[ItemCatalogo]:
    """Junta los ítems de todas las hojas, marcando los códigos duplicados."""
    marcar_duplicados(resultados)
    return [item for resultado in resultados for item in resultado.items]


# --- Lectura del libro (borde de I/O) -------------------------------------------------
def leer_libro(ruta: Path) -> list[ResultadoHoja]:
    """Abre la planilla y lee todas las hojas."""
    from openpyxl import load_workbook

    libro = load_workbook(ruta, read_only=True, data_only=True)
    try:
        return [leer_hoja(hoja.title, [list(f) for f in hoja.iter_rows(values_only=True)])
                for hoja in libro.worksheets]
    finally:
        libro.close()


# --- Reporte -------------------------------------------------------------------------
def generar_reporte(resultados: list[ResultadoHoja]) -> str:
    """Texto en Markdown con lo que se leyó, lo que se descartó y los problemas."""
    lineas = ["# Reporte de ingesta", "",
              f"Hojas leídas: {len(resultados)}", ""]
    total_items = sum(len(r.items) for r in resultados)
    total_descartes = sum(len(r.descartadas) for r in resultados)
    lineas += [f"Ítems cargados en total: {total_items}",
               f"Filas descartadas en total: {total_descartes}", ""]

    for r in resultados:
        lineas += [f"## {r.proveedor}", "",
                   f"- Filas leídas: {r.filas_leidas}",
                   f"- Ítems cargados: {len(r.items)}",
                   f"- Filas descartadas: {len(r.descartadas)}"]
        for nota in r.notas:
            lineas.append(f"- Nota: {nota}")
        problemas = Counter(p.value for i in r.items for p in i.problemas)
        if problemas:
            detalle = ", ".join(f"{nombre}: {cantidad}" for nombre, cantidad in sorted(problemas.items()))
            lineas.append(f"- Problemas: {detalle}")
        if r.descartadas:
            lineas += ["", "Descartadas:"]
            lineas += [f"  - fila {d.fila}: {d.motivo} — {d.texto}" for d in r.descartadas]
        lineas.append("")

    hojas_por_codigo: dict[str, list[str]] = defaultdict(list)
    for r in resultados:
        for i in r.items:
            if Problema.CODIGO_DUPLICADO in i.problemas and r.proveedor not in hojas_por_codigo[i.codigo]:
                hojas_por_codigo[i.codigo].append(r.proveedor)
    lineas += ["## Códigos duplicados entre hojas", ""]
    if hojas_por_codigo:
        lineas += [f"- {codigo}: {', '.join(hojas)}" for codigo, hojas in sorted(hojas_por_codigo.items())]
        lineas += ["", "Pendiente: preguntarle al cliente cuál hoja es la vigente."]
    else:
        lineas.append("Ninguno.")
    return "\n".join(lineas) + "\n"


# --- Línea de comandos (borde de I/O) --------------------------------------------------
COLUMNAS_CSV = ["proveedor", "codigo", "descripcion", "stock_general", "stock_almacen",
                "vendido_mes", "pedir_texto", "problemas"]


def _numero_csv(valor: float | None) -> str:
    if valor is None:
        return ""
    return str(int(valor)) if float(valor).is_integer() else str(valor)


def item_a_fila(item: ItemCatalogo) -> dict[str, str]:
    """Una fila de CSV: vacío donde falta el dato y problemas separados por ';'."""
    return {
        "proveedor": item.proveedor,
        "codigo": item.codigo or "",
        "descripcion": item.descripcion,
        "stock_general": _numero_csv(item.stock_general),
        "stock_almacen": _numero_csv(item.stock_almacen),
        "vendido_mes": _numero_csv(item.vendido_mes),
        "pedir_texto": item.pedir_texto or "",
        "problemas": ";".join(p.value for p in item.problemas),
    }


def escribir_csv(items: list[ItemCatalogo], ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_CSV)
        escritor.writeheader()
        escritor.writerows(item_a_fila(i) for i in items)


def main(argv: list[str] | None = None) -> int:
    from anonimizar import SEMILLA, anonimizar
    import sys

    parser = argparse.ArgumentParser(description="Convierte la lista de pedido en un catálogo anonimizado.")
    parser.add_argument("planilla", type=Path, help="planilla .xlsx del cliente (data/raw/lista_pedido.xlsx)")
    parser.add_argument("--csv", type=Path, default=RAIZ / "data" / "catalogo_ejemplo.csv",
                        help="CSV anonimizado de salida")
    parser.add_argument("--reporte", type=Path, default=RAIZ / "resultados" / "reporte_ingesta.md",
                        help="reporte de ingesta de salida")
    parser.add_argument("--semilla", type=int, default=SEMILLA, help="semilla de la anonimización")
    args = parser.parse_args(argv)

    if not args.planilla.is_file():
        print(f"Error: la planilla no existe: {args.planilla}", file=sys.stderr)
        return 1

    resultados = leer_libro(args.planilla)
    catalogo = construir_catalogo(resultados)
    escribir_csv(anonimizar(catalogo, args.semilla), args.csv)
    args.reporte.parent.mkdir(parents=True, exist_ok=True)
    args.reporte.write_text(generar_reporte(resultados), encoding="utf-8")
    print(f"{len(catalogo)} ítems -> {args.csv}\nReporte -> {args.reporte}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
