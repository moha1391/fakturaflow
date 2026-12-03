"""Tests af prisberegningen. Kalder ikke Claude API'et."""

from decimal import Decimal

import pytest

from fakturaflow.extract import UkendtModelError, beregn_pris


def test_pris_for_opus():
    # 1 mio. input à $4 + 1 mio. output à $20
    assert beregn_pris("claude-opus-5-5", 1_000_000, 1_000_000) == Decimal(24)


def test_ukendt_model_giver_tydelig_fejl():
    with pytest.raises(UkendtModelError, match="claude-ukendt-1"):
        beregn_pris("claude-ukendt-1", 100, 100)


def test_haiku_er_dyrere_over_100k_input_tokens():
    kort = beregn_pris("claude-haiku-5-5", 100_000, 0)
    lang = beregn_pris("claude-haiku-5-5", 100_001, 0)
    assert kort == Decimal("0.01")
    assert lang > kort * 4
