# Plan · Ingesta y anonimización de la lista de pedido

Objetivo: convertir la planilla del cliente (una hoja por proveedor, sin formato estándar) en un **catálogo canónico**
que el motor HU3 pueda consultar, y generar una versión **anonimizada** que sí puede ir al repositorio.

```
data/raw/lista_pedido.xlsx  ──►  ingesta  ──►  catálogo canónico  ──►  anonimizar  ──►  data/catalogo_ejemplo.csv
   (real, gitignored)          (determinística)   (en memoria)          (semilla fija)      (al repo)
                                     │
                                     └──►  resultados/reporte_ingesta.md  (qué se leyó y qué problemas hubo)
```

El motor solo conoce el catálogo canónico. Cuando el cliente entregue un CSV de su sistema de stock, se reemplaza
la ingesta y el motor no cambia.

---

## Esquema canónico (`ItemCatalogo`)

| Campo | Tipo | Notas |
|---|---|---|
| `proveedor` | `str` | Nombre de la hoja, sin espacios sobrantes |
| `codigo` | `str \| None` | Opcional: ZEUS, TACUBA, SAUVER, ZENGAZ no tienen |
| `descripcion` | `str` | Obligatoria; filas sin descripción se descartan |
| `stock_general` | `float \| None` | Total incluyendo locales |
| `stock_almacen` | `float \| None` | Distribuidora |
| `vendido_mes` | `float \| None` | Ventas del mes (supuesto a confirmar con el cliente) |
| `pedir_texto` | `str \| None` | Texto libre tal como está (`"1/2 BULTO"`, `"5 UNIDADEES"`) |
| `problemas` | `list[Problema]` | `sin_codigo`, `stock_negativo`, `sin_stock_informado`, `codigo_duplicado` |

Propiedad derivada: `stock_locales = stock_general - stock_almacen`.

## Reglas de lectura

1. **Encabezado por nombre, no por posición.** En las primeras 5 filas se busca la fila que contiene `GENERAL`,
   `ALMACEN`, `VENDIDO` o `PEDIR` (sin distinguir mayúsculas, con `strip()`). Cada columna se mapea por su nombre:
   el orden cambia entre hojas (por ejemplo, STAMPS PROMO BULTO y LION/BLUNT/RAW).
2. **Código y descripción:** son las columnas sin encabezado a la izquierda de las numéricas. Cuando hay una sola
   columna de texto, es la descripción y el código queda en `None`.
3. **Hojas sin encabezado** (ZENGAZ, TACUBA, SAUVER): solo catálogo, con `descripcion` y `pedir_texto`. Las filas que
   son títulos de sección (`LINEA CLASICA`, `TUBOS REGULARES`) o notas (`VER SI POR BULTO HACEN DTO...`) se
   descartan y quedan registradas en el reporte.
4. **Dos columnas `PEDIR`** (CERRITO/OCB): la de texto va a `pedir_texto` y la numérica se ignora por ahora.
5. **Duplicados entre hojas** (dos LION, dos FRANCISCO MIRANDA): se conservan todos los ítems marcados con
   `codigo_duplicado` y se listan en el reporte. **Pendiente: preguntarle al cliente cuál hoja es la vigente.**

## Anonimización

- Semilla fija, así el resultado es reproducible.
- Por producto se elige un factor aleatorio entre 0,5 y 1,5 y se aplica a los tres números, redondeados a entero.
- Se conserva: el 0 sigue siendo 0, el signo negativo se mantiene, `general ≥ almacen` sigue valiendo si valía antes,
  y el orden de magnitud se mantiene.
- Descripciones, códigos y `pedir_texto` quedan iguales: son marcas públicas y son el material de prueba.
- Tradeoff: con un solo factor por producto se conservan las **proporciones** entre columnas. Alcanza para el curso,
  pero no protegería frente a alguien que conozca uno de los valores reales.

## Pasos (TDD estricto: primero la prueba en rojo, después el código)

| # | Paso | Archivos |
|---|---|---|
| 0 | Preparación: renombrar el proyecto a `fde-bocanada`, agregar `openpyxl`, ignorar `data/raw/` y sacar `.env.example` del `.gitignore` | `pyproject.toml`, `.gitignore`, `.env.example` |
| 1 | Esquema canónico y enum de problemas | `src/catalogo.py`, `tests/test_catalogo.py` |
| 2 | Ingesta: detección de encabezado, mapeo de columnas, hojas sin encabezado y marcado de problemas | `src/ingesta.py`, `tests/test_ingesta.py` |
| 3 | Anonimización con semilla | `src/anonimizar.py`, `tests/test_anonimizar.py` |
| 4 | Línea de comandos: `uv run python src/ingesta.py data/raw/lista_pedido.xlsx` genera el CSV y el reporte | `src/ingesta.py` |
| 5 | Ejecutar con la planilla real y revisar el reporte | `data/catalogo_ejemplo.csv`, `resultados/reporte_ingesta.md` |

Las pruebas arman planillas chicas en memoria con `openpyxl`: **ningún dato real del cliente entra en `tests/`**.

## Fuera de alcance de este plan

- Interpretar `pedir_texto` como cantidad y unidad (candidato para el LLM en la PE3).
- Adaptar `contratos.py` y `motor.py` a HU3: es el plan siguiente y usa este catálogo como entrada.
