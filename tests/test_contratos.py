"""Pruebas del contrato de Bocanada: Entrada, Salida y sus reglas de negocio."""

import pytest
from pydantic import ValidationError

from contratos import Entrada, Rol, Salida, TipoConsulta

RESPUESTA = "Hay 5 unidades del producto LI29 en total, según el catálogo."


def salida(**cambios) -> dict:
    """Una salida válida que cada prueba modifica en lo que quiere probar."""
    base = {"tipo_consulta": "stock", "respuesta": RESPUESTA, "sabe_respuesta": True,
            "codigos_citados": ["LI29"], "requiere_revision": False, "confianza": 0.9}
    return {**base, **cambios}


# --- Entrada -------------------------------------------------------------------
def test_entrada_valida_con_codigo_opcional():
    e = Entrada(consulta="¿Cuánto stock hay de LI29?", rol="compras")
    assert e.rol == Rol.compras and e.codigo_producto is None


@pytest.mark.parametrize("codigo", ["C600", "DPCL0100-2", "CL101010", "LI29"])
def test_entrada_acepta_codigos_con_formato_valido(codigo):
    assert Entrada(consulta="¿Cuánto stock hay?", rol="deposito", codigo_producto=codigo)


@pytest.mark.parametrize("codigo", ["li29", "29", "ABCDE12", "LI-29", "L1"])
def test_entrada_rechaza_codigos_con_formato_invalido(codigo):
    with pytest.raises(ValidationError):
        Entrada(consulta="¿Cuánto stock hay?", rol="deposito", codigo_producto=codigo)


def test_entrada_rechaza_consulta_corta_y_larga():
    with pytest.raises(ValidationError):
        Entrada(consulta="hola", rol="compras")
    with pytest.raises(ValidationError):
        Entrada(consulta="a" * 1001, rol="compras")


def test_entrada_rechaza_consulta_sin_contenido_real():
    with pytest.raises(ValidationError):
        Entrada(consulta="          ?", rol="compras")
    with pytest.raises(ValidationError):
        Entrada(consulta="1234567890 !!", rol="compras")


def test_entrada_rechaza_rol_inventado():
    with pytest.raises(ValidationError):
        Entrada(consulta="¿Cuánto stock hay?", rol="gerente")


# --- Salida --------------------------------------------------------------------
def test_salida_valida():
    s = Salida(**salida())
    assert s.tipo_consulta == TipoConsulta.stock


def test_salida_rechaza_tipo_inventado_y_confianza_fuera_de_rango():
    with pytest.raises(ValidationError) as info:
        Salida(**salida(tipo_consulta="receta", confianza=1.4, respuesta="Ok"))
    campos = {e["loc"][0] for e in info.value.errors()}
    assert {"tipo_consulta", "respuesta", "confianza"} <= campos


def test_salida_rechaza_campos_inventados():
    with pytest.raises(ValidationError):
        Salida(**salida(descuento=10))


@pytest.mark.parametrize("tipo", ["fuera_de_tema", "ambigua"])
def test_fuera_de_tema_o_ambigua_no_pueden_saber_la_respuesta(tipo):
    with pytest.raises(ValidationError):
        Salida(**salida(tipo_consulta=tipo, sabe_respuesta=True, requiere_revision=True,
                        codigos_citados=[]))


def test_si_no_sabe_exige_revision():
    with pytest.raises(ValidationError):
        Salida(**salida(sabe_respuesta=False, requiere_revision=False))
    assert Salida(**salida(sabe_respuesta=False, requiere_revision=True))


def test_confianza_baja_exige_revision():
    with pytest.raises(ValidationError):
        Salida(**salida(confianza=0.5, requiere_revision=False))
    assert Salida(**salida(confianza=0.5, requiere_revision=True))


# --- Anclaje (grounding) con contexto de Pydantic ----------------------------------
def test_codigo_citado_fuera_de_los_candidatos_se_rechaza():
    with pytest.raises(ValidationError) as info:
        Salida.model_validate(salida(codigos_citados=["ZZ99"]),
                              context={"codigos_validos": {"LI29", "LI24"}})
    assert info.value.errors()[0]["loc"] == ("codigos_citados",)


def test_codigo_citado_dentro_de_los_candidatos_se_acepta():
    s = Salida.model_validate(salida(), context={"codigos_validos": {"LI29"}})
    assert s.codigos_citados == ["LI29"]


def test_sin_contexto_no_se_valida_el_anclaje():
    assert Salida.model_validate(salida(codigos_citados=["ZZ99"]))
    assert Salida.model_json_schema()["properties"]["codigos_citados"]


def test_anclaje_funciona_con_model_validate_json():
    texto = Salida(**salida(codigos_citados=["ZZ99"])).model_dump_json()
    with pytest.raises(ValidationError):
        Salida.model_validate_json(texto, context={"codigos_validos": {"LI29"}})


# --- sin_permiso: negativa por rol ---------------------------------------------------
def test_sin_permiso_valido_no_requiere_revision():
    s = Salida(**salida(tipo_consulta="sin_permiso", sabe_respuesta=False,
                        codigos_citados=[], requiere_revision=False, confianza=1.0))
    assert s.tipo_consulta == TipoConsulta.sin_permiso


def test_sin_permiso_con_sabe_respuesta_true_se_rechaza():
    with pytest.raises(ValidationError):
        Salida(**salida(tipo_consulta="sin_permiso", sabe_respuesta=True, codigos_citados=[]))


def test_sin_permiso_con_codigos_citados_se_rechaza():
    with pytest.raises(ValidationError):
        Salida(**salida(tipo_consulta="sin_permiso", sabe_respuesta=False,
                        codigos_citados=["LI29"]))


def test_sin_permiso_con_revision_true_tambien_se_acepta():
    assert Salida(**salida(tipo_consulta="sin_permiso", sabe_respuesta=False,
                           codigos_citados=[], requiere_revision=True))
