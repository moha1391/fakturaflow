"""Pydantic-model for de data, vi trækker ud af en faktura.

Felterne svarer til facit-filerne i data/ground_truth/ (plus "sikkerhed").
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, WithJsonSchema

# Beløb er Decimal i Python (ingen afrundingsfejl), men et almindeligt tal i
# JSON-skemaet til Claude og i output-filerne, så de kan sammenlignes med facit.
Beloeb = Annotated[
    Decimal,
    Field(ge=0, decimal_places=2),
    WithJsonSchema({"type": "number"}),
    PlainSerializer(float, return_type=float, when_used="json"),
]


class Faktura(BaseModel):
    model_config = ConfigDict(extra="forbid")

    leverandoer: str = Field(
        min_length=1,
        description="Navnet på SÆLGEREN, der har udstedt fakturaen (ikke kunden).",
    )
    cvr: str = Field(
        pattern=r"^\d{8}$",
        description="Sælgerens CVR-nummer: præcis 8 cifre, uden 'DK' og mellemrum.",
    )
    fakturanummer: str = Field(min_length=1, description="Fakturanummeret præcis som det står.")
    dato: date = Field(description="Fakturadatoen (ikke forfaldsdatoen) i formatet ÅÅÅÅ-MM-DD.")
    beloeb_ex_moms: Beloeb = Field(description="Beløb ekskl. moms i DKK.")
    moms: Beloeb = Field(description="Momsbeløbet i DKK.")
    total: Beloeb = Field(description="Totalbeløb inkl. moms i DKK.")
    sikkerhed: float = Field(
        ge=0, le=1, description="Din egen vurdering af, hvor sikker du er på udtrækket (0-1)."
    )


# Strict tool use understøtter ikke tal- og længdebegrænsninger i JSON-skemaet.
# De fjernes derfor i skemaet til Claude, men Pydantic håndhæver dem stadig,
# når svaret valideres.
_IKKE_UNDERSTOETTET = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
                       "minLength", "maxLength", "pattern"}


def tool_schema() -> dict:
    """JSON-skemaet fra Faktura, renset så det kan bruges som strict tool-skema."""

    def rens(node):
        if isinstance(node, dict):
            return {k: rens(v) for k, v in node.items() if k not in _IKKE_UNDERSTOETTET}
        if isinstance(node, list):
            return [rens(v) for v in node]
        return node

    schema = rens(Faktura.model_json_schema())
    schema["additionalProperties"] = False
    return schema
