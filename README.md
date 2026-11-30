# fde-bocanada · Motor LLM base (Preentrega 2)

Motor LLM para **Bocanada**, una distribuidora argentina de accesorios para fumadores. Recibe una
consulta en lenguaje natural, busca los productos relevantes en el catálogo real, se los pasa a un
modelo y devuelve una respuesta **validada con Pydantic**, junto con **tokens, costo en USD y latencia en ms**.

Podés elegir entre **cuatro proveedores** sin tocar el motor:

| Proveedor | Modelo | Plan | Clave en `.env` | Dónde se crea la clave |
|---|---|---|---|---|
| Groq (por defecto) | `openai/gpt-oss-20b` | gratis, con límites de uso | `GROQ_API_KEY` | [console.groq.com/keys](https://console.groq.com/keys) |
| Google | `gemini-3.5-flash-lite` | gratis, con límites de uso | `GEMINI_API_KEY` | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| OpenAI | `gpt-6-luna` | pago (prepago desde 5 USD) | `OPENAI_API_KEY` | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| Anthropic | `claude-haiku-5-5` | pago (prepago desde 5 USD) | `ANTHROPIC_API_KEY` | [platform.claude.com](https://platform.claude.com) |

Viene configurado con **Groq**, que no pide tarjeta. Modelos y precios están en `config.toml`:
verificalos en la página de cada proveedor antes de medir.

## Historia de usuario (HU3)

Como persona de compras o de depósito de Bocanada, quiero preguntar en lenguaje natural por un
producto y recibir una respuesta basada en el catálogo real, para no tener que buscar a mano en la
planilla de cada proveedor.

## Contrato de datos (`src/contratos.py`)

| Clase | Campo | Regla de validación |
|---|---|---|
| Entrada | `consulta` | texto de 10 a 1000 caracteres; se recorta con `strip()`, necesita 10 caracteres reales y al menos una letra |
| Entrada | `rol` | solo `compras` o `deposito` (Enum) |
| Entrada | `codigo_producto` | opcional, patrón de código de producto (`LI29`, `DPCL0100-2`) |
| Salida | `tipo_consulta` | solo `stock`, `catalogo`, `pedido`, `ambigua`, `fuera_de_tema` o `sin_permiso` (Enum) |
| Salida | `respuesta` | texto de 20 a 600 caracteres |
| Salida | `sabe_respuesta` | verdadero o falso |
| Salida | `codigos_citados` | lista de códigos; con contexto de validación, cada uno tiene que estar entre los candidatos |
| Salida | `requiere_revision` | verdadero o falso |
| Salida | `confianza` | número entre 0 y 1 (rango) |
| Salida | regla de negocio | si `tipo_consulta` es `ambigua` o `fuera_de_tema`, `sabe_respuesta` tiene que ser `false` |
| Salida | regla de negocio | si `tipo_consulta` es `sin_permiso`, `sabe_respuesta` tiene que ser `false` y `codigos_citados` tiene que estar vacío |
| Salida | regla de negocio | si `sabe_respuesta` es `false`, `requiere_revision` tiene que ser `true` (excepto en `sin_permiso`: una negativa por permisos no necesita revisión) |
| Salida | regla de negocio | si `confianza` es menor a 0.6, `requiere_revision` tiene que ser `true` |
| Salida | campos extra | prohibidos: el modelo no puede inventar campos |

**Anclaje de `codigos_citados`:** el motor valida la salida con
`Salida.model_validate_json(texto, context={"codigos_validos": {...}})`. Si el modelo cita un código
que no estaba entre los candidatos que le pasamos, la salida es inválida y entra al reintento.

**Revisión forzada (`motivos_revision`):** después de validar, el motor mira los ítems citados. Si
alguno tiene `stock_negativo` o `sin_stock_informado`, marca `requiere_revision = true` y lo
explica en `motivos_revision` (por ejemplo `LI29: stock_negativo`), diga lo que diga el modelo. Si no hay
motivo de datos pero el modelo pidió revisión, el motivo es `revisión pedida por el modelo`.

## Cómo funciona el motor

1. **Valida la entrada** con `Entrada`. Si falla, devuelve `VALIDACION_ENTRADA` sin gastar tokens.
2. **Revisa permisos**: depósito solo ve productos y cantidades. Si su consulta nombra algún término
   de `[permisos] terminos_restringidos_deposito` en `config.toml` (costo, precio, descuento,
   condiciones comerciales...), devuelve `PERMISO_DENEGADO` con `tipo_consulta = sin_permiso`, sin
   llamar al modelo (0 tokens, no pide clave). Compras no tiene esta restricción. Como segunda barrera,
   el prompt le indica al modelo que también rechace con `sin_permiso` las preguntas de depósito sobre
   costos formuladas con otras palabras.
3. **Revisa el proveedor y su clave**. Si falta, devuelve `CONFIGURACION` con el nombre de la variable.
4. **Busca los candidatos** con `src/buscador.py`: los `max_candidatos` (8) ítems del catálogo con
   código exacto o más palabras en común con la consulta. El modelo no busca.
5. **Arma el prompt** desde `prompts/bocanada_v1.txt`, inyectando los candidatos (solo los campos
   que le sirven al rol) y el esquema JSON de `Salida`.
6. **Llama al modelo** y **valida** con `Salida` y el contexto de códigos válidos.
7. Si la salida es inválida, **registra qué campo falló**, le muestra los errores al modelo y
   **reintenta una vez** (`max_reintentos_validacion`). Si vuelve a fallar, devuelve `VALIDACION_SALIDA` con la lista de errores.
8. Traduce los **errores de la API** a cuatro etapas: clave inválida (`CONFIGURACION`), límite o
   crédito agotado (`API_LIMITE`), sin conexión o timeout (`API_CONEXION`) y cualquier otro (`API_ERROR`).
9. Toda respuesta, exitosa o no, trae `intentos`, `tokens_entrada`, `tokens_salida`, `costo_usd`,
   `latencia_ms`, `proveedor`, `modelo`, `plan` y `version_prompt`.

**Por qué buscar antes de llamar al modelo:** el catálogo completo (2205 filas) son unos 55.000 tokens
de entrada por consulta, contra un presupuesto de unos 10.000 tokens para no pasar de 0.001 USD.
Con 8 candidatos la entrada ronda los 1.200 tokens.

## Datos

`data/catalogo_ejemplo.csv` es el **catálogo anonimizado** (2205 ítems, 20 hojas de proveedor). Lo
genera `src/ingesta.py` a partir de la planilla del cliente. **La planilla real (`data/raw/`) nunca se
sube al repositorio**: está en `.gitignore`. El motor solo lee el CSV.

Para regenerarlo, con la planilla en `data/raw/`:

```bash
uv run python src/ingesta.py data/raw/lista_pedido.xlsx
```

Escribe `data/catalogo_ejemplo.csv` y `resultados/reporte_ingesta.md` (filas leídas, descartadas y problemas por hoja).

**Qué conserva la anonimización** (`src/anonimizar.py`): códigos, descripciones y `pedir_texto`
(son marcas públicas y el material de prueba). Los tres números (`stock_general`, `stock_almacen`,
`vendido_mes`) se multiplican por un factor aleatorio entre 0,5 y 1,5 por producto, con semilla fija
(42) para que sea reproducible; se conservan los ceros y los signos. Con un solo factor por producto se
mantienen las proporciones entre columnas: alcanza para el curso, pero no protegería frente a
alguien que conozca un valor real.

## Estructura

```
fde-bocanada/
├── README.md               este archivo
├── requirements.txt        dependencias (exportadas con uv)
├── pyproject.toml / uv.lock
├── .env.example            nombres de las claves, sin valores
├── .gitignore              incluye .env y data/raw/
├── config.toml             proveedor activo, modelos, precios, reintentos, candidatos y metas del KPI
├── prompts/bocanada_v1.txt el prompt, separado del código
├── data/catalogo_ejemplo.csv  catálogo anonimizado (data/raw/ no se sube)
├── resultados/             medicion_groq.md, reporte_ingesta.md
├── src/
│   ├── contratos.py        Entrada y Salida (Pydantic)
│   ├── motor.py            validar → buscar → llamar al modelo → validar → medir
│   ├── buscador.py         búsqueda léxica de candidatos en el catálogo
│   ├── catalogo.py         esquema del ítem de catálogo y lectura del CSV
│   ├── ingesta.py          planilla .xlsx del cliente → catálogo + reporte
│   ├── anonimizar.py       escala los números del catálogo para poder subirlo
│   ├── proveedores.py      cómo hablar con OpenAI, Anthropic, Google y Groq
│   ├── configuracion.py    lee .env y config.toml
│   ├── medir.py            corre las 5 consultas y arma la tabla
│   ├── demo_reintento.py   muestra el reintento sin API key
│   └── modelo_simulado.py  modelo falso para pruebas
└── tests/                  pruebas que corren sin API key
```

## Cómo correrlo desde un clon limpio

Necesitás [uv](https://docs.astral.sh/uv/) instalado y **al menos una** clave de la tabla de arriba.

```bash
git clone https://github.com/franSixto/fde-bocanada.git
cd fde-bocanada
uv sync                       # crea .venv e instala todo desde uv.lock
cp .env.example .env          # en Windows: copy .env.example .env
# Abrí .env y completá solo las claves que tengas, por ejemplo: GROQ_API_KEY=gsk_...
```

| Para | Comando |
|---|---|
| Ver una ejecución exitosa, una con error y una negativa de permiso (depósito pidiendo costos) | `uv run python src/motor.py` |
| Lo mismo con otro proveedor | `uv run python src/motor.py --proveedor google` |
| Medir las 5 consultas (genera `resultados/medicion_<proveedor>.md`) | `uv run python src/medir.py` |
| Comparar todos los proveedores con clave (genera `resultados/comparacion.md`) | `uv run python src/medir.py --todos` |
| Ver el reintento y el error estructurado sin gastar | `uv run python src/demo_reintento.py` |
| Correr las pruebas sin API key | `uv run pytest` |
| Regenerar el catálogo anonimizado desde la planilla del cliente | `uv run python src/ingesta.py <xlsx>` |

Para cambiar el proveedor por defecto, editá `proveedor = "groq"` en `config.toml`, o agregá
`PROVEEDOR=google` en tu `.env`.

¿Sin uv? `python -m venv .venv`, activalo e instalá con `pip install -r requirements.txt`.
Después corré los mismos scripts con `python` en lugar de `uv run python`.

## Medición (Groq, `openai/gpt-oss-20b`)

Detalle completo en `resultados/medicion_groq.md`.

| # | Consulta | Tokens (entrada / salida) | Costo USD | Latencia ms |
|---|---|---|---|---|
| 1 | Stock con dato negativo | 1135 / 933 | 0.000580 | 1729 |
| 2 | Stock sin dato informado | 1392 / 367 | 0.000323 | 872 |
| 3 | Pedido de varios ítems | 1526 / 891 | 0.000598 | 1597 |
| 4 | Ambigua | 1064 / 316 | 0.000264 | 863 |
| 5 | Fuera de tema | 1061 / 448 | 0.000330 | 9202 |
| | **Promedio** | 1236 / 591 | **0.000419** | **2853** |

| KPI | Meta | Promedio medido | Resultado |
|---|---|---|---|
| Latencia | ≤ 5000 ms | 2853 ms | cumple |
| Costo por consulta | ≤ 0.001 USD | 0.000419 USD | cumple |

Las 5 consultas validaron al primer intento. La consulta 5 (9202 ms) es un valor atípico: el resto
ronda 0,9 a 1,7 s, y atribuimos el pico a la variabilidad del plan gratuito, no al motor.

## Sobre los planes gratuitos

- **No mandes datos personales reales.** En el plan gratuito de Google, tus prompts pueden
  usarse para mejorar sus productos.
- **Tienen límites por minuto y por día.** Si los superás, el motor devuelve `API_LIMITE`:
  esperá un minuto y volvé a correr.
- **El costo igual se calcula.** El motor usa la tarifa del plan pago de ese modelo, así la tabla
  muestra cuánto costaría en producción. Eso es lo que se compara con el KPI.

## Decisiones y trade-offs

- **Modelo:** para clasificar y redactar 2 o 3 oraciones sobre 8 candidatos alcanza un modelo
  chico. Elegimos `openai/gpt-oss-20b` en Groq por precio: cumple las dos metas con margen
  (0.000419 USD y 2853 ms). Si la calidad no alcanza, se prueba un modelo más grande, a costa de precio y latencia.
- **Prompt de sistema (`bocanada_v1`):** define el rol, 7 reglas numeradas y exige responder solo
  con el JSON del esquema. Las reglas: clasificar en un solo tipo, usar solo los candidatos (no
  buscar, no inventar, no calcular; campo ausente = dato no informado), mirar los campos según el
  rol, citar solo códigos presentes, marcar revisión cuando no alcanza la información o la confianza es
  menor a 0.6, avisar de los datos dudosos y responder breve.
- **Cuando la salida no valida:** el motor registra el campo que falló, reintenta una vez con los
  errores a la vista del modelo y, si vuelve a fallar, devuelve `VALIDACION_SALIDA`. Nunca se
  entrega una respuesta sin validar: el caso queda para que lo resuelva una persona.
- **Búsqueda léxica:** sin embeddings ni dependencias nuevas; con ~2200 filas alcanza una búsqueda
  por palabras, que es determinística y barata. El costo: no entiende sinónimos
  ("encendedor" no encuentra "ZENGAZ"), y si el producto no aparece entre los candidatos, el modelo
  responde que no sabe.
