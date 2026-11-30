"""Muestra el manejo de errores sin API key, con un modelo simulado.

Correlo con:  uv run python src/demo_reintento.py

Caso A: el modelo responde mal, el motor registra el campo, reintenta y se corrige.
Caso B: el modelo responde mal dos veces y el motor devuelve un error estructurado.
"""

import json

from modelo_simulado import ModeloSimulado, salida_json
from motor import procesar

MAL = salida_json(tipo_consulta="receta", respuesta="Ok", confianza=1.4)
BIEN = salida_json(codigos_citados=["LI29"], requiere_revision=True,
                   respuesta="Según el catálogo, LI29 tiene stock general 5 y almacén -12: "
                             "hay que revisar el dato.")
CONSULTA = {"consulta": "¿Cuánto stock hay de LI29 y cuánto se vendió este mes?",
            "rol": "compras"}

print("== Caso A: falla el primer intento y el reintento lo corrige ==")
print(json.dumps(procesar(CONSULTA, llamar=ModeloSimulado([MAL, BIEN])),
                 ensure_ascii=False, indent=2))

print("\n== Caso B: falla dos veces y devuelve un error estructurado ==")
print(json.dumps(procesar(CONSULTA, llamar=ModeloSimulado([MAL, MAL])),
                 ensure_ascii=False, indent=2))
