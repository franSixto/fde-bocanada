"""Contrato de datos de Bocanada: qué entra al motor y qué tiene que salir.

Historia de usuario (HU3):
    Como persona de compras o de depósito de Bocanada, quiero preguntar en lenguaje
    natural por un producto y recibir una respuesta basada en el catálogo real, para
    no tener que buscar a mano en la planilla de cada proveedor.
"""

from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)


class Rol(str, Enum):
    """Quién pregunta. Define qué columnas del catálogo importan en la respuesta."""

    compras = "compras"
    deposito = "deposito"


class Entrada(BaseModel):
    """Lo que la persona nos manda."""

    # Regla 1 (largo mínimo y máximo): no pagamos tokens por mensajes vacíos.
    consulta: str = Field(
        min_length=10,
        max_length=1000,
        description="Pregunta de la persona, tal como la escribió",
    )
    # Regla 2 (valores permitidos): el rol es compras o deposito, nada más.
    rol: Rol = Field(description="Rol de quien pregunta: compras o deposito")
    # Regla 3 (formato con patrón): códigos como C600, DPCL0100-2 o CL101010.
    # Es opcional porque no todas las consultas mencionan un código.
    codigo_producto: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{1,4}\d{2,6}(-\d+)?$",
        description="Código del producto, por ejemplo LI29 o DPCL0100-2",
    )

    # Regla 4 (contenido real): rechaza mensajes hechos solo de espacios o símbolos
    # (que pasarían min_length=10) y limpia espacios al inicio y al final.
    @field_validator("consulta")
    @classmethod
    def validar_contenido_real(cls, valor: str) -> str:
        texto = valor.strip()
        if len(texto) < 10:
            raise ValueError(
                "la consulta debe tener al menos 10 caracteres reales sin contar espacios"
            )
        if not any(caracter.isalpha() for caracter in texto):
            raise ValueError("la consulta debe incluir texto legible, no solo números o símbolos")
        return texto


class TipoConsulta(str, Enum):
    """Regla 5 (valores permitidos): el modelo no puede inventar tipos de consulta."""

    stock = "stock"
    catalogo = "catalogo"  # si existe un producto, su presentación o su proveedor
    pedido = "pedido"  # qué figura en la columna PEDIR
    ambigua = "ambigua"
    fuera_de_tema = "fuera_de_tema"
    sin_permiso = "sin_permiso"  # el rol no puede ver lo que pide (ej.: depósito pidiendo costos)


class Salida(BaseModel):
    """Lo que el motor le devuelve a la persona de compras o de depósito."""

    # extra="forbid": si el modelo agrega campos que no pedimos, la salida es inválida.
    model_config = ConfigDict(extra="forbid")

    tipo_consulta: TipoConsulta = Field(description="Tipo de la consulta")
    respuesta: str = Field(
        min_length=20,
        max_length=600,
        description="Respuesta breve en español, basada solo en los candidatos",
    )
    sabe_respuesta: bool = Field(
        description="False si los candidatos no alcanzan para responder"
    )
    codigos_citados: list[str] = Field(
        description="Códigos de los candidatos en los que se basa la respuesta"
    )
    requiere_revision: bool = Field(description="True si una persona tiene que revisar el caso")
    # Regla 6 (rango): la confianza va de 0 a 1.
    confianza: float = Field(ge=0, le=1, description="Qué tan seguro está el modelo, de 0 a 1")

    # Regla 7 (anclaje): los códigos citados tienen que estar entre los candidatos que le
    # pasamos al modelo. Los candidatos llegan por el contexto de validación de Pydantic:
    #   Salida.model_validate_json(texto, context={"codigos_validos": {...}})
    # Sin contexto (por ejemplo, al generar el esquema JSON) no se valida.
    @field_validator("codigos_citados")
    @classmethod
    def validar_anclaje(cls, valor: list[str], info: ValidationInfo) -> list[str]:
        if not info.context or "codigos_validos" not in info.context:
            return valor
        inventados = [c for c in valor if c not in info.context["codigos_validos"]]
        if inventados:
            raise ValueError(f"códigos que no están entre los candidatos: {inventados}")
        return valor

    # Regla 8 (reglas de negocio que cruzan campos).
    @model_validator(mode="after")
    def revisar_reglas_de_negocio(self) -> "Salida":
        sin_respuesta = {TipoConsulta.fuera_de_tema, TipoConsulta.ambigua}
        if self.tipo_consulta in sin_respuesta and self.sabe_respuesta:
            raise ValueError(
                "si la consulta es 'fuera_de_tema' o 'ambigua', sabe_respuesta debe ser false"
            )
        if self.tipo_consulta == TipoConsulta.sin_permiso:
            # Una negativa por permisos no responde nada y no cita productos.
            if self.sabe_respuesta:
                raise ValueError("si la consulta es 'sin_permiso', sabe_respuesta debe ser false")
            if self.codigos_citados:
                raise ValueError("si la consulta es 'sin_permiso', codigos_citados debe estar vacío")
        # Excepción: 'sin_permiso' no pide revisión humana, la negativa es el resultado correcto.
        elif not self.sabe_respuesta and not self.requiere_revision:
            raise ValueError("si sabe_respuesta es false, requiere_revision debe ser true")
        if self.confianza < 0.6 and not self.requiere_revision:
            raise ValueError("si la confianza es menor a 0.6, requiere_revision debe ser true")
        return self
