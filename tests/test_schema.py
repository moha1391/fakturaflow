"""Tests af Pydantic-modellen. Kalder ikke Claude API'et."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from fakturaflow.schema import Faktura, tool_schema


def gyldige_data(**aendringer) -> dict:
    data = {
        "leverandoer": "Christiansen & Søn A/S",
        "cvr": "43890832",
        "fakturanummer": "30926",
        "dato": "2026-01-13",
        "beloeb_ex_moms": 371.0,
        "moms": 92.75,
        "total": 463.75,
        "sikkerhed": 0.95,
    }
    return data | aendringer


def test_gyldigt_input():
    f = Faktura.model_validate(gyldige_data())
    assert f.dato == date(2026, 1, 13)
    assert f.total == Decimal("463.75")
    assert f.cvr == "43890832"


@pytest.mark.parametrize("cvr", ["1234567", "123456789", "DK43890832", "4389 0832", ""])
def test_forkert_cvr_afvises(cvr):
    with pytest.raises(ValidationError, match="cvr"):
        Faktura.model_validate(gyldige_data(cvr=cvr))


def test_negativ_total_afvises():
    with pytest.raises(ValidationError, match="total"):
        Faktura.model_validate(gyldige_data(total=-463.75))


def test_mere_end_to_decimaler_afvises():
    with pytest.raises(ValidationError, match="moms"):
        Faktura.model_validate(gyldige_data(moms=92.755))


@pytest.mark.parametrize("sikkerhed", [-0.1, 1.5])
def test_sikkerhed_skal_vaere_mellem_0_og_1(sikkerhed):
    with pytest.raises(ValidationError, match="sikkerhed"):
        Faktura.model_validate(gyldige_data(sikkerhed=sikkerhed))


def test_beloeb_gemmes_som_tal_i_json():
    json_data = Faktura.model_validate(gyldige_data()).model_dump(mode="json")
    assert json_data["total"] == 463.75


def test_tool_schema_kan_bruges_som_strict_skema():
    schema = tool_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(Faktura.model_fields)
    assert "pattern" not in schema["properties"]["cvr"]
