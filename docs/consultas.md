# PE2 · Consultas pendientes

Seguimiento de las decisiones necesarias para adaptar el ejemplo de TiendaSur al caso **Bocanada**
(PE1: sugerido de compras a proveedores). Respondé debajo de cada pregunta en **Respuesta:**.

Estado: ⬜ pendiente · ✅ respondida

---

## Estado actual del proyecto

- Dependencias instaladas con `uv sync` (se instaló `uv` con Homebrew). Las 22 pruebas pasan.
- El código actual sigue siendo el ejemplo de **TiendaSur** (atención al cliente). Hay que adaptarlo a Bocanada.
- Problemas detectados en la plantilla:
  - Falta `.env.example`, que la consigna exige. No vino porque el `.gitignore` lo ignora (`.env.example` figura ahí). Hay que sacarlo del `.gitignore` y crearlo.
  - Hay un `requirements.txt` duplicado dentro de `src/`.
  - `src/playground.py` (Streamlit) no lo pide la consigna.
  - Todavía no hay repositorio git.

---

## Checklist de la consigna oficial PE2 (verificado contra el texto, 2026-11-30)

| Requisito | Estado |
|---|---|
| Repo `fde-<caso>` → `fde-bocanada`, público o con acceso docente, tag `pe2` | ⬜ |
| `README.md` que corra desde un clon limpio | ⬜ (sigue siendo el de TiendaSur) |
| `requirements.txt` en la raíz | ⚠️ regenerar (falta `openpyxl`; borrar el duplicado de `src/`) |
| `.env.example` sin valores y `.gitignore` con `.env` | ✅ |
| `src/motor.py` | ✅ |
| `Entrada` y `Salida` con ≥ 3 reglas (Enum, rango, patrón, largo) | ✅ |
| Llamada real "a OpenAI o Anthropic", con la clave en una variable de entorno | ⚠️ usamos Groq: ver la nota de abajo |
| Prompt como plantilla separada y respuesta validada contra `Salida` | ✅ |
| Tokens del campo `usage`, costo USD con precios publicados, latencia en ms | ✅ |
| Si la salida no valida: registrar el campo, un reintento y error estructurado; capturar errores de la API | ✅ |
| 5 consultas reales (una confusa, una fuera de tema) con tabla: ¿validó?, tokens entrada/salida, costo, latencia, promedios contra el KPI | ⬜ falta la corrida real |
| Extra opcional: abstracción de proveedor | ✅ (4 proveedores) |
| PDF ≤ 3 páginas: link al repo en la 1.ª línea, contrato, ejecución exitosa y con error (terminal real), tabla, captura del repo con el tag, media página de decisiones (modelo precio/calidad, prompt de sistema, qué pasa si no valida) | ⬜ |

**Nota sobre el proveedor:** la consigna dice "OpenAI o Anthropic". El ejemplo oficial del curso (TiendaSur) viene
configurado con Groq, lo que sugiere que se acepta, pero no está escrito. Hay que confirmarlo con el docente o
medir también con OpenAI o Anthropic.

---

## 1. ✅ ¿Qué historia de usuario implementa el motor?

La consigna pide un motor que recibe **una consulta** y devuelve una salida validada, y probarlo con 5 consultas
(una confusa y una fuera de tema). Además, en la PE3 se le suman documentos de la empresa.

| Opción | Entrada | Salida | A favor | En contra |
|---|---|---|---|---|
| **A. HU3: consulta de catálogo y condiciones** (recomendada) | pregunta en texto libre + rol (`compras` / `deposito`) | tipo de consulta (Enum), respuesta, `sabe_respuesta`, `requiere_revision`, confianza | encaja con "consulta confusa / fuera de tema" y con la PE3 (documentos) | no mide todavía el KPI técnico de acierto del sugerido |
| B. HU1: sugerido de una línea de pedido | producto, stock, ventas del período, presentación | cantidad sugerida (múltiplo de la presentación), estado `ok` / `a_revisar`, motivo, confianza | es el corazón del caso y del KPI técnico | la cantidad es un cálculo: un LLM no es la herramienta adecuada para hacer cuentas, y "consulta fuera de tema" no tiene sentido |

**Recomendación:** A para el motor de la PE2. La cantidad del sugerido (HU1) conviene calcularla con código determinístico
más adelante y usar el LLM para explicar o marcar casos "a revisar".

**Respuesta:** Opción A (HU3). Fuente de datos de ejemplo: la lista de pedido en Excel/Google Sheets del cliente,
hasta conseguir un CSV exportado de su sistema de stock.

---

## 2. ✅ ¿Qué proveedor de LLM usás y tenés la API key?

El motor ya soporta Groq, Google, OpenAI y Anthropic. Groq es gratis y no pide tarjeta.
La key **no me la pases por acá**: la cargás vos en `.env` (yo dejo el `.env.example`).

**Respuesta:** Groq. La API key ya está generada (2026-11-30); falta cargarla en `.env`.

---

## 3. ✅ Metas de latencia y costo por consulta

El KPI técnico de la PE1 es **acierto del sugerido ≥ 80 %**, que no se puede medir con 5 consultas sueltas.
La PE2 pide comparar contra "precisión, tiempo o costo por consulta". Propuesta: agregar metas operativas
del motor y aclarar en el PDF que el acierto se mide en la PE6 con backtest.

- Latencia promedio ≤ 5000 ms
- Costo promedio ≤ 0,001 USD por consulta

¿Te sirven estos valores u otros?

**Respuesta:** Sí. Latencia promedio ≤ 5000 ms y costo promedio ≤ 0,001 USD por consulta. El acierto del sugerido
(≥ 80 %) se mide en la PE6 con backtest.

---

## 4. ⬜ Datos de ejemplo (anonimizados)

Para las 5 consultas y para las reglas de validación necesito:

- **Formato de código de producto interno** (para la validación por patrón). Ej.: `BOC-00123`. ¿Cómo es el real, o lo inventamos?
- **Proveedores de ejemplo**: 2 nombres ficticios (los "piloto").
- **3 o 4 productos de ejemplo** con presentación (ej.: "papel X, display de 25 libritos").

¿Me pasás algo de esto o lo invento con datos ficticios coherentes con el rubro?

**Respuesta (parcial):** el cliente compartió su lista de pedido real (Google Sheets "Copia BOCANADA de OCTUBRE").
Hallazgos:

- Una hoja por proveedor (~20). Columnas habituales: código, descripción, `PEDIR`, `GENERAL`, `ALMACEN`, `VENDIDO`,
  pero el orden cambia entre hojas y algunas no tienen código, encabezado ni stock (ZEUS, ZENGAZ, TACUBA, SAUVER).
- No hay un formato único de código: `C600`, `MK23`, `D0067`, `CW62`, `SDF035`, `DPCL0100-2`, `CL101010`, `FLAN12`.
  Patrón aproximado: `^[A-Z]{1,4}\d{2,6}(-\d+)?$`.
- `PEDIR` es texto libre con unidad variable y errores de tipeo: `5 UNIDADEES`, `1/2 BULTO`, `4 BLISTER`, `15 CAJAS`.
- La presentación viene dentro de la descripción: `(10)`, `x 30gr`, `X10`, `BOX X12`.
- Hay stock negativo (`-21.00`), hojas duplicadas (dos LION y dos FRANCISCO MIRANDA) y una fila sin código.
- Es data real del cliente: en el repo solo va un subconjunto anonimizado o ficticio, nunca la planilla completa.

Significado de las columnas de stock:

- `GENERAL`: stock total, incluyendo los locales.
- `ALMACEN`: stock en la distribuidora. Stock en locales = `GENERAL - ALMACEN`.
- `VENDIDO`: ventas del mes (**supuesto, a confirmar con el cliente**).

---

## 5. ⬜ Repositorio en GitHub

- Nombre sugerido: `fde-bocanada`.
- ¿Cuál es tu usuario de GitHub?
- ¿Lo creo yo con `gh` (público) o lo creás vos?

**Respuesta:**

---

## 6. ✅ Limpieza del ejemplo

Propuesta: borrar `src/playground.py`, `src/requirements.txt` duplicado, `resultados/comparacion.md` de TiendaSur y
la dependencia `streamlit`. Mantener los 4 proveedores, que cuentan como **extra opcional** (abstracción de proveedor).

¿De acuerdo?

**Respuesta:** Sí (2026-11-30).

---

## 7. ⬜ Entregable PDF

El PDF `FDE_PE2_Sixto_Francisco.pdf` lleva capturas reales (terminal y estructura del repo con el tag `pe2`).
¿Querés que te deje un borrador en Markdown con todo el texto y las salidas reales de la terminal, y vos lo pasás a PDF
con las capturas? ¿O preferís que genere el PDF directamente?

**Respuesta:**
