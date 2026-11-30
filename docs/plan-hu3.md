# Plan · Motor HU3: consulta de catálogo y stock

**Historia de usuario:** como persona de compras o de depósito de Bocanada, quiero preguntar en lenguaje natural por
un producto y recibir una respuesta basada en el catálogo real, para no tener que buscar a mano en la planilla de
cada proveedor.

---

## Decisión central: buscar primero, preguntar después

El catálogo tiene 2205 ítems. Mandarlo entero en cada consulta no es viable:

- ~2205 filas × ~25 tokens ≈ **55.000 tokens de entrada** por consulta.
- La meta de costo es 0,001 USD. A 0,10 USD por millón de tokens (Groq, `gpt-oss-20b`) eso alcanza para
  **~10.000 tokens** de entrada como máximo.

Por eso el motor primero **busca candidatos con código determinístico** y le pasa al modelo solo los mejores
(por defecto 8). El LLM redacta y clasifica; **no busca ni calcula**.

```
consulta + rol ──► Entrada (Pydantic) ──► buscador (top-k del catálogo) ──► LLM ──► Salida (Pydantic + contexto)
                        │                                                              │
                   inválida: no                                       códigos citados ∉ candidatos → reintento
                   gasta tokens                                       problemas en ítems citados → requiere_revision
```

---

## Contratos (`src/contratos.py`, reemplaza a TiendaSur)

### `Entrada`

| Campo | Regla |
|---|---|
| `consulta: str` | 10 a 1000 caracteres; validador de contenido real (no solo símbolos ni espacios) |
| `rol: Rol` | Enum `compras` / `deposito` |
| `codigo_producto: str \| None` | Opcional, patrón `^[A-Z]{1,4}\d{2,6}(-\d+)?$` (cubre `C600`, `DPCL0100-2`, `CL101010`) |

### `TipoConsulta` (Enum, el modelo no puede inventar valores)

`stock` · `catalogo` (si existe, presentación, proveedor) · `pedido` (qué figura en `PEDIR`) · `ambigua` · `fuera_de_tema`

### `Salida` (`extra="forbid"`)

| Campo | Regla |
|---|---|
| `tipo_consulta: TipoConsulta` | |
| `respuesta: str` | 20 a 600 caracteres |
| `sabe_respuesta: bool` | `False` si los candidatos no alcanzan para responder |
| `codigos_citados: list[str]` | **Deben estar entre los candidatos**: se valida con el contexto de Pydantic (`model_validate_json(..., context=...)`). Así se atrapan códigos inventados. |
| `requiere_revision: bool` | |
| `confianza: float` | 0 a 1 |

Reglas de negocio (`model_validator`):

1. `fuera_de_tema` o `ambigua` → `sabe_respuesta` debe ser `False`.
2. `sabe_respuesta == False` → `requiere_revision` debe ser `True`.
3. `confianza < 0.6` → `requiere_revision` debe ser `True`.

Regla que aplica **el motor, no el modelo**: si algún ítem citado tiene problemas de datos (`stock_negativo`,
`sin_stock_informado`), `requiere_revision` se fuerza a `True`. Un dato determinístico no se le delega al LLM.

## Rol

El prompt le indica qué columnas mirar según el rol:

- `deposito`: `stock_almacen`.
- `compras`: `stock_general`, `stock_locales`, `vendido_mes` y `pedir_texto`.

## Buscador (`src/buscador.py`)

- Sin dependencias nuevas ni embeddings: con un catálogo de 2205 filas, una búsqueda léxica alcanza.
- Normalización: minúsculas, sin acentos, sin signos.
- Puntaje: el código exacto gana siempre; después cuenta la superposición de palabras entre la consulta y
  `descripcion + proveedor`.
- Devuelve el top-k (`config.toml → [catalogo] max_candidatos = 8`). Puede devolver 0 candidatos: el modelo igual
  clasifica, por ejemplo como `fuera_de_tema`.
- Tradeoff: no entiende sinónimos ("encendedor" no encuentra "ZENGAZ"). Si las pruebas muestran que falla seguido,
  se evalúa `rapidfuzz` o embeddings en la PE3.

## Pasos (TDD estricto)

| # | Paso | Archivos |
|---|---|---|
| 1 | Contratos nuevos y reglas de negocio | `src/contratos.py`, `tests/test_contratos.py` |
| 2 | Carga del catálogo desde el CSV | `src/catalogo.py`, `tests/test_catalogo.py` |
| 3 | Buscador léxico top-k | `src/buscador.py`, `tests/test_buscador.py` |
| 4 | Prompt `prompts/bocanada_v1.txt` (con `{esquema_json}` y `{candidatos}`) y sección `[catalogo]` en `config.toml` | `prompts/`, `config.toml` |
| 5 | Motor: búsqueda, validación con contexto, revisión forzada; adaptar `ModeloSimulado` y los tests existentes | `src/motor.py`, `src/modelo_simulado.py`, `tests/test_motor.py` |
| 6 | Las 5 consultas de la consigna en `medir.py` y corrida real contra Groq | `src/medir.py`, `resultados/comparacion.md` |

### Las 5 consultas de prueba (paso 6)

| # | Rol | Consulta | Esperado |
|---|---|---|---|
| 1 | compras | "¿Cuánto stock hay de LI29 y cuánto se vendió este mes?" | `stock`, cita `LI29`, `requiere_revision` por stock negativo |
| 2 | deposito | "¿Cuántos gas Claer de 250 cc tenemos en la distribuidora?" | `stock`, cita `A10013`, revisión por `sin_stock_informado` |
| 3 | compras | "¿Qué tenemos anotado para pedir de filtros Libella?" | `pedido`, cita varios `LI..` |
| 4 | compras | "che lo de siempre de la otra vez llegó o no?" | `ambigua`, `sabe_respuesta=false` |
| 5 | deposito | "¿Quién ganó el partido de anoche?" | `fuera_de_tema`, `sabe_respuesta=false` |

## Fuera de alcance

- Limpieza de `playground.py` y `streamlit` (consulta #6 pendiente).
- Interpretar `pedir_texto` como cantidad y unidad (PE3).
- Repositorio y PDF (consultas #5 y #7).
