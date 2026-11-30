Proveedor: groq · modelo: openai/gpt-oss-20b · plan: gratis

| # | Consulta | ¿Validó? | Tipo · ¿sabe? · revisión · códigos citados | Tokens (entrada / salida) | Costo USD | Latencia ms | Intentos |
|---|---|---|---|---|---|---|---|
| 1 | Stock con dato negativo | Sí | stock · sabe=sí · revisión (LI29: stock_negativo) · LI29 | 1226 / 754 | 0.000500 | 1555 | 1 |
| 2 | Stock sin dato informado | Sí | stock · sabe=no · revisión (A10013: sin_stock_informado) · A10013 | 1483 / 478 | 0.000387 | 955 | 1 |
| 3 | Pedido de varios ítems | Sí | pedido · sabe=sí · revisión (LI29: stock_negativo) · LI24, LI29, LI20, LI28, LI30 | 1617 / 595 | 0.000459 | 1256 | 1 |
| 4 | Ambigua | Sí | ambigua · sabe=no · revisión (revisión pedida por el modelo) · - | 1155 / 325 | 0.000278 | 852 | 1 |
| 5 | Fuera de tema | Sí | fuera_de_tema · sabe=no · revisión (revisión pedida por el modelo) · - | 1152 / 685 | 0.000458 | 1620 | 1 |
| | **Promedio** | | | 1327 / 567 | 0.000416 | 1248 | |

- Consultas validadas: 5 de 5
- Meta de latencia (PE1): 5000 ms → cumple
- Meta de costo por consulta (PE1): 0.001 USD → cumple
- Plan gratuito: no pagás, pero el costo se calcula con la tarifa paga para que la medición sirva para decidir.
