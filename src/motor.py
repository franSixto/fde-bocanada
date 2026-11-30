"""Motor LLM de Bocanada: consultas de catálogo y stock (HU3).

Recibe una consulta y un rol, la valida, busca los candidatos del catálogo con código determinístico,
se los pasa a un modelo real (OpenAI, Anthropic, Google o Groq) y devuelve una respuesta validada
con Pydantic, junto con tokens, costo y latencia.

Correlo con:  uv run python src/motor.py
Otro proveedor: uv run python src/motor.py --proveedor google
"""

import argparse
import json
import logging
import time
from functools import lru_cache

from pydantic import ValidationError

from buscador import buscar, normalizar
from catalogo import ItemCatalogo, Problema, cargar_catalogo
from configuracion import CONFIG, RAIZ
from contratos import Entrada, Rol, Salida
from proveedores import (
    PROVEEDORES,
    clasificar_error,
    datos_proveedor,
    falta_clave,
    llamar_modelo,
    proveedor_activo,
)

logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
log = logging.getLogger("motor")


# --- 1. Prompt y candidatos --------------------------------------------------
@lru_cache(maxsize=1)
def catalogo_completo() -> list[ItemCatalogo]:
    """El CSV se lee una sola vez por proceso."""
    return cargar_catalogo()


# Problemas de datos que el motor (no el modelo) convierte en revisión obligatoria.
PROBLEMAS_QUE_FUERZAN_REVISION = {Problema.STOCK_NEGATIVO, Problema.SIN_STOCK_INFORMADO}


def candidatos_a_json(candidatos: list[ItemCatalogo], rol: str) -> str:
    """JSON compacto con solo los campos que le sirven al rol, más los problemas de datos.

    Se omiten los campos sin dato: ahorran tokens y el prompt aclara que ausente = no informado.
    """
    def numero(valor):
        return int(valor) if valor is not None and valor == int(valor) else valor

    filas = []
    for item in candidatos:
        fila = {"codigo": item.codigo, "proveedor": " ".join(item.proveedor.split()),
                "descripcion": item.descripcion}
        if Rol(rol) == Rol.deposito:
            fila["stock_almacen"] = numero(item.stock_almacen)
        else:
            fila["stock_general"] = numero(item.stock_general)
            fila["stock_locales"] = numero(item.stock_locales)
            fila["vendido_mes"] = numero(item.vendido_mes)
            fila["pedir_texto"] = item.pedir_texto
        fila = {clave: valor for clave, valor in fila.items() if valor is not None}
        fila["problemas"] = [p.value for p in item.problemas]
        filas.append(fila)
    return json.dumps(filas, ensure_ascii=False, separators=(",", ":"))


def armar_prompt_sistema(candidatos_json: str = "[]") -> str:
    plantilla = (RAIZ / CONFIG["prompt"]["archivo"]).read_text(encoding="utf-8")
    esquema = json.dumps(Salida.model_json_schema(), ensure_ascii=False, indent=2)
    return plantilla.replace("{candidatos}", candidatos_json).replace("{esquema_json}", esquema)


def motivos_de_revision(salida: Salida, candidatos: list[ItemCatalogo]) -> list[str]:
    """Reglas determinísticas: un dato dudoso en un ítem citado exige revisión, diga lo que diga el modelo."""
    motivos = []
    for item in candidatos:
        if item.codigo in salida.codigos_citados:
            motivos += [f"{item.codigo}: {p.value}" for p in item.problemas
                        if p in PROBLEMAS_QUE_FUERZAN_REVISION]
    if not motivos and salida.requiere_revision:
        motivos.append("revisión pedida por el modelo")
    return motivos


# --- 2. Permisos ---------------------------------------------------------------
MENSAJE_SIN_PERMISO = ("Con el rol de depósito no se pueden consultar costos, descuentos ni "
                       "condiciones comerciales. Esa información la maneja el área de compras.")


def consulta_restringida(consulta: str, rol: Rol) -> bool:
    """Depósito solo ve productos y cantidades: detecta términos de costos o condiciones comerciales.

    Compara por palabra completa sobre texto normalizado (sin acentos ni mayúsculas)."""
    if rol != Rol.deposito:
        return False
    texto = f" {normalizar(consulta)} "
    return any(f" {normalizar(t)} " in texto
               for t in CONFIG["permisos"]["terminos_restringidos_deposito"])


# --- 3. Medición y errores ---------------------------------------------------
def calcular_costo(tokens_entrada: int, tokens_salida: int, proveedor: str) -> float:
    """Usa la tarifa paga del modelo. En un plan gratuito es lo que costaría pagando."""
    datos = datos_proveedor(proveedor)
    costo = (
        tokens_entrada / 1_000_000 * datos["precio_entrada"]
        + tokens_salida / 1_000_000 * datos["precio_salida"]
    )
    return round(costo, 6)


def describir_errores(error: ValidationError) -> list[dict]:
    """Convierte un ValidationError en una lista simple: qué campo y por qué."""
    return [
        {
            "campo": ".".join(str(parte) for parte in e["loc"]) or "(respuesta completa)",
            "problema": e["msg"],
        }
        for e in error.errors()
    ]


def armar_mensaje_reintento(errores: list[dict], codigos_validos) -> str:
    """Pide la Salida completa corregida y lista los errores en texto plano."""
    campos = ", ".join(Salida.model_fields)
    detalle = "\n".join(f"- {e['campo']}: {e['problema']}" for e in errores)
    codigos = ", ".join(sorted(codigos_validos)) or "ninguno"
    return (
        "Tu respuesta anterior no cumple el esquema de salida. Problemas encontrados:\n"
        f"{detalle}\n\n"
        "Devolvé de nuevo el objeto de salida COMPLETO y corregido, con exactamente "
        f"estos campos: {campos}. No devuelvas la lista de problemas.\n"
        f"Códigos que podés citar: {codigos}."
    )


def extraer_json(texto: str) -> str:
    """Si el modelo envuelve el JSON en ```json ... ```, nos quedamos con el objeto."""
    inicio, fin = texto.find("{"), texto.rfind("}")
    return texto[inicio:fin + 1] if inicio != -1 and fin > inicio else texto


def armar_resultado(ok, etapa, proveedor, intentos, tokens_entrada, tokens_salida,
                    inicio, **datos):
    """Toda respuesta del motor, exitosa o no, lleva la misma medición."""
    conocido = proveedor in PROVEEDORES
    return {
        "ok": ok,
        "etapa": etapa,
        **datos,
        "intentos": intentos,
        "tokens_entrada": tokens_entrada,
        "tokens_salida": tokens_salida,
        "costo_usd": calcular_costo(tokens_entrada, tokens_salida, proveedor) if conocido else 0,
        "latencia_ms": int((time.perf_counter() - inicio) * 1000),
        "proveedor": proveedor,
        "modelo": datos_proveedor(proveedor)["modelo"] if conocido else None,
        "plan": datos_proveedor(proveedor)["plan"] if conocido else None,
        "version_prompt": CONFIG["prompt"]["version"],
    }


# --- 4. El motor -------------------------------------------------------------
def procesar(datos: dict, proveedor: str | None = None, llamar=None,
             catalogo: list[ItemCatalogo] | None = None) -> dict:
    """llamar sirve para las pruebas: les pasamos un modelo simulado y no se usa ninguna API.

    catalogo también: por defecto se lee data/catalogo_ejemplo.csv."""
    inicio = time.perf_counter()
    proveedor = proveedor_activo(proveedor)
    tokens_entrada = tokens_salida = 0
    intentos = 0

    # Etapa 1: validar la entrada ANTES de gastar tokens.
    try:
        entrada = Entrada(**datos)
    except ValidationError as error:
        log.warning("Entrada inválida: %s", describir_errores(error))
        return armar_resultado(False, "VALIDACION_ENTRADA", proveedor, 0, 0, 0, inicio,
                               errores=describir_errores(error))

    # Etapa 1b: permisos. Si depósito pide costos o condiciones, negamos sin llamar al modelo.
    if consulta_restringida(entrada.consulta, entrada.rol):
        salida = Salida(tipo_consulta="sin_permiso", respuesta=MENSAJE_SIN_PERMISO,
                        sabe_respuesta=False, codigos_citados=[], requiere_revision=False,
                        confianza=1.0)
        return armar_resultado(True, "PERMISO_DENEGADO", proveedor, 0, 0, 0, inicio,
                               salida=salida.model_dump(mode="json"),
                               motivos_revision=[], candidatos=[])

    # Etapa 2: revisar que el proveedor exista y que su clave esté en .env.
    if proveedor not in PROVEEDORES:
        return armar_resultado(False, "CONFIGURACION", proveedor, 0, 0, 0, inicio,
                               errores=[{"campo": "proveedor", "problema":
                                         f"usá uno de estos: {', '.join(PROVEEDORES)}"}])
    if llamar is None:
        variable = falta_clave(proveedor)
        if variable:
            return armar_resultado(False, "CONFIGURACION", proveedor, 0, 0, 0, inicio,
                                   errores=[{"campo": variable,
                                             "problema": "falta la clave en el archivo .env"}])
        llamar = llamar_modelo

    # Etapa 3: buscar los candidatos con código determinístico. El LLM no busca.
    candidatos = buscar(entrada.consulta, catalogo if catalogo is not None else catalogo_completo(),
                        codigo=entrada.codigo_producto)
    codigos_candidatos = [c.codigo for c in candidatos]
    codigos_validos = {c for c in codigos_candidatos if c}
    sistema = armar_prompt_sistema(candidatos_a_json(candidatos, entrada.rol))
    mensajes = [{"role": "user", "content": entrada.model_dump_json(exclude_none=True)}]

    # Etapa 4: llamar al modelo y validar. Si falla la validación, un reintento.
    max_intentos = 1 + CONFIG["motor"]["max_reintentos_validacion"]
    errores: list[dict] = []
    for intentos in range(1, max_intentos + 1):
        try:
            texto, t_in, t_out = llamar(sistema, mensajes, proveedor)
        except Exception as error:
            # Atrapamos cualquier error, pero SOLO alrededor de la llamada al proveedor
            # y sin esconderlo: lo clasificamos y guardamos su tipo y su mensaje.
            etapa, problema = clasificar_error(error)
            log.error("Intento %d: error de API (%s): %s", intentos, etapa, problema)
            return armar_resultado(False, etapa, proveedor, intentos, tokens_entrada,
                                   tokens_salida, inicio,
                                   errores=[{"campo": "api", "problema": problema}])

        tokens_entrada += t_in
        tokens_salida += t_out

        try:
            # El contexto le dice al contrato qué códigos son válidos (anclaje).
            salida = Salida.model_validate_json(
                extraer_json(texto), context={"codigos_validos": codigos_validos})
            # Revisión forzada: la decide el motor después de validar, no el modelo.
            motivos = motivos_de_revision(salida, candidatos)
            if motivos:
                salida.requiere_revision = True
            return armar_resultado(True, "OK", proveedor, intentos, tokens_entrada,
                                   tokens_salida, inicio, salida=salida.model_dump(mode="json"),
                                   motivos_revision=motivos, candidatos=codigos_candidatos)
        except ValidationError as error:
            errores = describir_errores(error)
            for e in errores:
                log.warning("Intento %d: falló el campo '%s': %s",
                            intentos, e["campo"], e["problema"])
            # Para el reintento, le mostramos al modelo su respuesta y qué corregir.
            mensajes.append({"role": "assistant", "content": texto})
            # Los errores van como texto, no como JSON: si se los mostramos como
            # [{"campo": ..., "problema": ...}], algunos modelos copian ese formato
            # en lugar de devolver la Salida corregida.
            mensajes.append({"role": "user", "content": armar_mensaje_reintento(
                errores, codigos_validos)})

    # Si llegamos acá, falló la validación en todos los intentos.
    return armar_resultado(False, "VALIDACION_SALIDA", proveedor, intentos, tokens_entrada,
                           tokens_salida, inicio, errores=errores)


# --- 5. Prueba rápida: ejecución exitosa, entrada inválida y permiso denegado -----------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prueba rápida del motor")
    parser.add_argument("--proveedor", choices=PROVEEDORES, help="por defecto, el de config.toml")
    proveedor = parser.parse_args().proveedor

    print("== Ejecución 1: consulta válida ==")
    ok = procesar({"consulta": "¿Cuánto stock hay de LI29 y cuánto se vendió este mes?",
                   "rol": "compras"}, proveedor)
    print(json.dumps(ok, ensure_ascii=False, indent=2))

    print("\n== Ejecución 2: entrada inválida (no gasta tokens) ==")
    error = procesar({"consulta": "hola", "rol": "gerente"}, proveedor)
    print(json.dumps(error, ensure_ascii=False, indent=2))

    print("\n== Ejecución 3: depósito pregunta por costos (negativa, no gasta tokens) ==")
    negada = procesar({"consulta": "¿Cuál es el costo de LI29?", "rol": "deposito"}, proveedor)
    print(json.dumps(negada, ensure_ascii=False, indent=2))
