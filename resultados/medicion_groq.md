Proveedor: groq · modelo: openai/gpt-oss-20b · plan: gratis

| # | Consulta | ¿Validó? | Tipo · ¿sabe? · revisión · códigos citados | Tokens (entrada / salida) | Costo USD | Latencia ms | Intentos |
|---|---|---|---|---|---|---|---|
| 1 | Stock con dato negativo | Sí | stock · sabe=sí · revisión (LI29: stock_negativo) · LI29 | 1135 / 933 | 0.000580 | 1729 | 1 |
| 2 | Stock sin dato informado | Sí | stock · sabe=no · revisión (A10013: sin_stock_informado) · A10013 | 1392 / 367 | 0.000323 | 872 | 1 |
| 3 | Pedido de varios ítems | Sí | pedido · sabe=sí · revisión (LI29: stock_negativo) · LI24, LI29, LI20, LI28, LI30 | 1526 / 891 | 0.000598 | 1597 | 1 |
| 4 | Ambigua | Sí | ambigua · sabe=no · revisión (revisión pedida por el modelo) · - | 1064 / 316 | 0.000264 | 863 | 1 |
| 5 | Fuera de tema | Sí | fuera_de_tema · sabe=no · revisión (revisión pedida por el modelo) · - | 1061 / 448 | 0.000330 | 9202 | 1 |
| | **Promedio** | | | 1236 / 591 | 0.000419 | 2853 | |

- Consultas validadas: 5 de 5
- Meta de latencia (PE1): 5000 ms → cumple
- Meta de costo por consulta (PE1): 0.001 USD → cumple
- Plan gratuito: no pagás, pero el costo se calcula con la tarifa paga para que la medición sirva para decidir.
