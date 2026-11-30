"""Un modelo falso para probar el motor sin API key y sin gastar.

Reemplaza a llamar_modelo(): recibe lo mismo y devuelve (texto, tokens_entrada, tokens_salida).
Se usa en los tests y en src/demo_reintento.py.
"""

import json


def salida_json(**cambios) -> str:
    """Una Salida válida en JSON; cada llamada cambia solo los campos que le pases."""
    base = {
        "tipo_consulta": "stock",
        "respuesta": "Según el catálogo, hay stock del producto consultado.",
        "sabe_respuesta": True,
        "codigos_citados": [],
        "requiere_revision": False,
        "confianza": 0.9,
    }
    return json.dumps({**base, **cambios}, ensure_ascii=False)


class ModeloSimulado:
    """Devuelve, en orden, las respuestas que le pases y guarda lo que recibió en cada llamada."""

    def __init__(self, respuestas: list[str], tokens_entrada=900, tokens_salida=120):
        self.respuestas = list(respuestas)
        self.llamadas = 0
        self.tokens_entrada = tokens_entrada
        self.tokens_salida = tokens_salida
        self.sistemas: list[str] = []  # prompt de sistema de cada llamada
        self.mensajes_recibidos: list[list[dict]] = []  # mensajes de cada llamada

    def __call__(self, sistema: str, mensajes: list[dict], proveedor: str):
        texto = self.respuestas[self.llamadas]
        self.llamadas += 1
        self.sistemas.append(sistema)
        self.mensajes_recibidos.append(list(mensajes))  # copia: el motor sigue agregando
        return texto, self.tokens_entrada, self.tokens_salida
