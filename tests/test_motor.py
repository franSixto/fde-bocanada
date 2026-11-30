"""Pruebas sin API key: corren con  uv run pytest"""

import json

import pytest

from catalogo import ItemCatalogo
from modelo_simulado import ModeloSimulado, salida_json
from motor import armar_prompt_sistema, candidatos_a_json, procesar
from proveedores import PROVEEDORES, a_formato_google, clasificar_error, datos_proveedor

CATALOGO = [
    ItemCatalogo(proveedor="LIBELLA  FLANDRIA", codigo="LI29", descripcion="FILTRO LIBELLA MENTHOL (20)",
                 stock_general=5, stock_almacen=-12, vendido_mes=73, pedir_texto="3 BULTOS",
                 problemas=["stock_negativo"]),
    ItemCatalogo(proveedor="LIBELLA  FLANDRIA", codigo="LI24", descripcion="FILTRO LIBELLA EXTRA SLIM (26)",
                 stock_general=84, stock_almacen=59, vendido_mes=60, pedir_texto="1 BULTO"),
    ItemCatalogo(proveedor="CLAER  LLAMITA", codigo="A10013", descripcion="GAS CLAER 250 CC (12)",
                 pedir_texto="48 UNIDADES", problemas=["sin_stock_informado"]),
]
BIEN = salida_json(codigos_citados=["LI24"])
MAL = salida_json(tipo_consulta="receta", confianza=1.4, respuesta="Ok")
INVENTA = salida_json(codigos_citados=["ZZ99"])
CONSULTA = {"consulta": "¿Cuánto stock hay de LI24 en el depósito?", "rol": "deposito"}


def correr(datos=CONSULTA, proveedor="groq", respuestas=(BIEN,), **kw):
    modelo = ModeloSimulado(list(respuestas))
    return procesar(datos, proveedor, llamar=modelo, catalogo=CATALOGO, **kw), modelo


# --- Motor ---------------------------------------------------------------------
@pytest.mark.parametrize("proveedor", PROVEEDORES)
def test_ok_en_el_primer_intento_con_cada_proveedor(proveedor):
    r, _ = correr(proveedor=proveedor)
    assert r["ok"] and r["intentos"] == 1 and r["proveedor"] == proveedor
    assert r["modelo"] == datos_proveedor(proveedor)["modelo"]
    assert r["costo_usd"] > 0
    assert r["salida"]["codigos_citados"] == ["LI24"]


def test_reintenta_una_vez_y_se_corrige():
    r, modelo = correr(respuestas=[MAL, BIEN])
    assert r["ok"] and r["intentos"] == 2 and modelo.llamadas == 2
    assert r["tokens_entrada"] == 1800  # suma los tokens de los dos intentos


def test_si_falla_dos_veces_devuelve_error_estructurado():
    r, _ = correr(respuestas=[MAL, MAL])
    assert not r["ok"] and r["etapa"] == "VALIDACION_SALIDA"
    assert any(e["campo"] == "confianza" for e in r["errores"])


def test_codigo_inventado_se_reintenta_mostrando_el_error_al_modelo():
    r, modelo = correr(respuestas=[INVENTA, BIEN])
    assert r["ok"] and r["intentos"] == 2
    correccion = modelo.mensajes_recibidos[1][-1]["content"]
    assert "codigos_citados" in correccion and "ZZ99" in correccion


def test_mensaje_de_reintento_pide_la_salida_completa_y_no_un_json_de_errores():
    # Con Groq, el modelo copiaba el formato {"campo", "problema"} de los errores
    # en lugar de devolver la Salida corregida. El reintento tiene que pedir
    # el objeto completo y mostrar los errores como texto, no como JSON.
    _, modelo = correr(respuestas=[MAL, BIEN])
    correccion = modelo.mensajes_recibidos[1][-1]["content"]
    assert '"campo"' not in correccion and '"problema"' not in correccion
    for campo in ("tipo_consulta", "respuesta", "sabe_respuesta", "codigos_citados",
                  "requiere_revision", "confianza"):
        assert campo in correccion


def test_codigo_inventado_dos_veces_es_validacion_de_salida():
    r, _ = correr(respuestas=[INVENTA, INVENTA])
    assert r["etapa"] == "VALIDACION_SALIDA"
    assert r["errores"][0]["campo"] == "codigos_citados"


def test_acepta_json_envuelto_en_bloque_de_codigo():
    r, _ = correr(proveedor="anthropic", respuestas=["```json\n" + BIEN + "\n```"])
    assert r["ok"]


def test_entrada_invalida_no_llama_al_modelo():
    r, modelo = correr(datos={"consulta": "hola", "rol": "compras"})
    assert r["etapa"] == "VALIDACION_ENTRADA" and modelo.llamadas == 0
    assert r["costo_usd"] == 0


def test_rol_invalido_no_llama_al_modelo():
    r, modelo = correr(datos={"consulta": "¿Cuánto stock hay?", "rol": "gerente"})
    assert r["etapa"] == "VALIDACION_ENTRADA" and modelo.llamadas == 0


def test_proveedor_desconocido_es_error_de_configuracion():
    r, _ = correr(proveedor="mistral")
    assert r["etapa"] == "CONFIGURACION"


def test_falta_la_clave(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = procesar(CONSULTA, "groq", catalogo=CATALOGO)
    assert r["etapa"] == "CONFIGURACION" and r["errores"][0]["campo"] == "GROQ_API_KEY"


# --- Revisión forzada por el motor ---------------------------------------------------
def test_item_citado_con_stock_negativo_fuerza_revision():
    respuesta = salida_json(codigos_citados=["LI29"], requiere_revision=False)
    r, _ = correr({"consulta": "¿Cuánto stock hay de LI29?", "rol": "compras"},
                  respuestas=[respuesta])
    assert r["ok"] and r["salida"]["requiere_revision"] is True
    assert r["motivos_revision"] == ["LI29: stock_negativo"]


def test_item_citado_sin_stock_informado_fuerza_revision():
    respuesta = salida_json(codigos_citados=["A10013"])
    r, _ = correr({"consulta": "¿Cuántos gas Claer de 250 cc hay?", "rol": "deposito"},
                  respuestas=[respuesta])
    assert r["salida"]["requiere_revision"] is True
    assert r["motivos_revision"] == ["A10013: sin_stock_informado"]


def test_item_limpio_no_fuerza_revision():
    r, _ = correr()
    assert r["salida"]["requiere_revision"] is False and r["motivos_revision"] == []


def test_problema_en_candidato_no_citado_no_fuerza_revision():
    r, _ = correr({"consulta": "¿Cuánto stock hay de LI24 y LI29?", "rol": "compras"},
                  respuestas=[salida_json(codigos_citados=["LI24"])])
    assert r["salida"]["requiere_revision"] is False


def test_revision_pedida_por_el_modelo_queda_explicada():
    respuesta = salida_json(codigos_citados=[], sabe_respuesta=False, requiere_revision=True,
                            tipo_consulta="ambigua", confianza=0.3)
    r, _ = correr(respuestas=[respuesta])
    assert r["salida"]["requiere_revision"] is True
    assert r["motivos_revision"] == ["revisión pedida por el modelo"]


# --- Prompt y candidatos ---------------------------------------------------------------
def test_prompt_incluye_esquema_y_candidatos_sin_marcadores_sueltos():
    prompt = armar_prompt_sistema(candidatos_a_json(CATALOGO[:1], "compras"))
    assert "{esquema_json}" not in prompt and "{candidatos}" not in prompt
    assert "tipo_consulta" in prompt and "LI29" in prompt


def test_candidatos_de_deposito_solo_llevan_stock_almacen():
    datos = json.loads(candidatos_a_json(CATALOGO[:1], "deposito"))[0]
    assert datos["stock_almacen"] == -12 and datos["problemas"] == ["stock_negativo"]
    assert not {"stock_general", "stock_locales", "vendido_mes", "pedir_texto"} & datos.keys()


def test_candidatos_de_compras_llevan_general_locales_ventas_y_pedido():
    datos = json.loads(candidatos_a_json(CATALOGO[:1], "compras"))[0]
    assert datos["stock_general"] == 5 and datos["stock_locales"] == 17
    assert datos["vendido_mes"] == 73 and datos["pedir_texto"] == "3 BULTOS"
    assert "stock_almacen" not in datos


def test_candidatos_omite_campos_sin_dato():
    datos = json.loads(candidatos_a_json(CATALOGO[2:], "compras"))[0]
    assert "stock_general" not in datos and datos["problemas"] == ["sin_stock_informado"]


def test_el_modelo_recibe_los_candidatos_buscados_y_el_resultado_los_lista():
    r, modelo = correr()
    assert "LI24" in modelo.sistemas[0] and "A10013" not in modelo.sistemas[0]
    assert r["candidatos"] == ["LI24"]


def test_sin_candidatos_el_modelo_igual_clasifica():
    respuesta = salida_json(tipo_consulta="fuera_de_tema", codigos_citados=[],
                            sabe_respuesta=False, requiere_revision=True)
    r, modelo = correr({"consulta": "¿Quién ganó el partido de anoche?", "rol": "deposito"},
                       respuestas=[respuesta])
    assert r["ok"] and r["candidatos"] == []
    assert "[]" in modelo.sistemas[0]


# --- Errores de API ------------------------------------------------------------
class ErrorFalso(Exception):
    def __init__(self, status_code=None):
        super().__init__("error de prueba")
        self.status_code = status_code


@pytest.mark.parametrize("error, etapa", [
    (ErrorFalso(401), "CONFIGURACION"),
    (ErrorFalso(429), "API_LIMITE"),
    (ConnectionError("sin red"), "API_CONEXION"),
    (TimeoutError("tardó"), "API_CONEXION"),
    (ErrorFalso(500), "API_ERROR"),
])
def test_clasificar_errores_de_api(error, etapa):
    assert clasificar_error(error)[0] == etapa


def test_error_de_api_devuelve_error_estructurado():
    def modelo_sin_red(sistema, mensajes, proveedor):
        raise ConnectionError("sin red")

    r = procesar(CONSULTA, "google", llamar=modelo_sin_red)
    assert not r["ok"] and r["etapa"] == "API_CONEXION" and r["intentos"] == 1


# --- Adaptadores -----------------------------------------------------------------
def test_formato_google_renombra_al_asistente():
    mensajes = [{"role": "user", "content": "hola"}, {"role": "assistant", "content": "{}"}]
    assert a_formato_google(mensajes) == [
        {"role": "user", "parts": [{"text": "hola"}]},
        {"role": "model", "parts": [{"text": "{}"}]},
    ]


# --- Permisos: depósito no ve costos ni condiciones comerciales ------------------------
class ModeloQueFalla:
    """Si el motor lo llama, la prueba falla: la negativa no debe gastar tokens."""

    def __call__(self, sistema, mensajes, proveedor):
        raise AssertionError("el modelo no debería haberse llamado")


@pytest.mark.parametrize("consulta", [
    "¿Cuál es el costo de LI29?",
    "¿Qué Descuentos tiene LI24?",
    "Decime el PRECIO de LI24 por favor",
    "¿Cuál es la lista de precios de Libella?",
    "¿Qué condiciones comerciales tiene Claer?",
    "¿Cuál es el margen de LI24?",
])
def test_deposito_preguntando_por_costos_recibe_negativa_sin_llamar_al_modelo(consulta):
    r = procesar({"consulta": consulta, "rol": "deposito"}, "groq",
                 llamar=ModeloQueFalla(), catalogo=CATALOGO)
    assert r["ok"] and r["etapa"] == "PERMISO_DENEGADO" and r["intentos"] == 0
    assert r["tokens_entrada"] == 0 and r["tokens_salida"] == 0 and r["costo_usd"] == 0
    assert r["motivos_revision"] == []
    salida = r["salida"]
    assert salida["tipo_consulta"] == "sin_permiso" and salida["sabe_respuesta"] is False
    assert salida["codigos_citados"] == [] and salida["requiere_revision"] is False
    assert salida["confianza"] == 1.0 and "compras" in salida["respuesta"]


def test_negativa_de_permiso_no_necesita_clave_de_api(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = procesar({"consulta": "¿Cuál es el costo de LI29?", "rol": "deposito"}, "groq",
                 catalogo=CATALOGO)
    assert r["etapa"] == "PERMISO_DENEGADO"


def test_compras_preguntando_por_costos_llega_al_modelo():
    r, modelo = correr({"consulta": "¿Cuál es el costo de LI24?", "rol": "compras"})
    assert r["etapa"] == "OK" and modelo.llamadas == 1


def test_deposito_con_pregunta_de_stock_llega_al_modelo():
    r, modelo = correr()
    assert r["etapa"] == "OK" and modelo.llamadas == 1


def test_palabra_parecida_no_dispara_la_negativa():
    # "preciosa" no es "precios": se compara por palabra completa.
    r, modelo = correr({"consulta": "¿Cuánto stock hay de la caja preciosa LI24?",
                        "rol": "deposito"})
    assert modelo.llamadas == 1


def test_prompt_incluye_regla_de_sin_permiso():
    assert "sin_permiso" in armar_prompt_sistema()
