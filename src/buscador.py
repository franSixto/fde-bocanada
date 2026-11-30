"""Buscador léxico del catálogo: elige los candidatos que se le pasan al modelo.

Sin dependencias nuevas ni embeddings: con un catálogo de ~2200 filas alcanza una búsqueda por
palabras. El LLM redacta y clasifica; no busca ni calcula.

Tradeoff: no entiende sinónimos ("encendedor" no encuentra "ZENGAZ").
"""

import re
import unicodedata

from catalogo import ItemCatalogo
from configuracion import CONFIG

# Palabras que aparecen en casi cualquier consulta y no ayudan a distinguir productos.
PALABRAS_VACIAS = {
    "de", "del", "la", "el", "los", "las", "lo", "un", "una", "y", "o", "en", "por", "para",
    "con", "que", "cuanto", "cuantos", "cuanta", "cuantas", "hay", "tenemos", "tengo", "se",
    "es", "este", "esta", "mes", "me", "mi", "nos", "al", "a", "e", "si", "no", "como", "cual",
    "quien", "tiene", "tienen", "stock", "anotado", "pedir",
}

# Códigos como LI29, A10013, CL101010 o DPCL0100-2 dentro de una frase.
PATRON_CODIGO = re.compile(r"\b[a-z]{1,4}\d{2,6}(?:-\d+)?\b")


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos y sin signos (el guion se conserva para los códigos)."""
    sin_acentos = unicodedata.normalize("NFD", texto.lower())
    sin_acentos = "".join(c for c in sin_acentos if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\- ]", " ", sin_acentos)).strip()


def _palabras(texto: str) -> set[str]:
    """Palabras normalizadas, sin las vacías y con el plural simple recortado."""
    palabras = set()
    for p in re.split(r"[ \-]+", normalizar(texto)):
        if p and p not in PALABRAS_VACIAS:
            palabras.add(p[:-1] if len(p) > 3 and p.endswith("s") else p)
    return palabras


def buscar(consulta: str, catalogo: list[ItemCatalogo], k: int | None = None,
           codigo: str | None = None) -> list[ItemCatalogo]:
    """Devuelve hasta k ítems: primero los de código exacto, después los de más palabras en común."""
    k = k or CONFIG["catalogo"]["max_candidatos"]
    codigos = set(PATRON_CODIGO.findall(normalizar(consulta)))
    if codigo:
        codigos.add(normalizar(codigo))
    palabras_consulta = _palabras(consulta)

    puntuados = []
    for orden, item in enumerate(catalogo):
        exacto = item.codigo is not None and normalizar(item.codigo) in codigos
        coincidencias = len(palabras_consulta & _palabras(f"{item.descripcion} {item.proveedor}"))
        if exacto or coincidencias:
            # Mayor puntaje primero; a igual puntaje, se respeta el orden del catálogo.
            puntuados.append((not exacto, -coincidencias, orden, item))
    puntuados.sort(key=lambda t: t[:3])
    return [t[3] for t in puntuados[:k]]
