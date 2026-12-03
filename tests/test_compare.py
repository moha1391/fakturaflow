"""Tests af sammenligningen med facit. Kalder ikke Claude API'et."""

from decimal import Decimal

import pytest

from evals.compare import FELTER, normaliser, sammenlign_faktura, sammenlign_felt

FACIT = {
    "leverandoer": "Christiansen & Søn A/S", "cvr": "43890832", "fakturanummer": "INV-7482",
    "dato": "2026-01-13", "beloeb_ex_moms": 371.0, "moms": 92.75, "total": 463.75,
    "_layout": "moderne",
}


# ---------- normalisering ----------

def test_leverandoer_ignorerer_store_smaa_bogstaver_og_mellemrum():
    assert normaliser("leverandoer", "  CHRISTIANSEN &  søn a/s ") == "christiansen & søn a/s"


def test_cvr_og_fakturanummer_uden_mellemrum():
    assert normaliser("cvr", "4389 0832") == "43890832"
    assert normaliser("fakturanummer", " INV - 7482") == "INV-7482"


def test_beloeb_paa_oeret():
    assert normaliser("total", 463.75) == Decimal("463.75")
    assert normaliser("total", "463.750") == Decimal("463.75")


def test_tom_vaerdi_er_none():
    assert normaliser("cvr", None) is None
    assert normaliser("leverandoer", "   ") is None


# ---------- sammenligning af ét felt ----------

def test_leverandoer_med_anden_skrivemaade_er_korrekt():
    assert sammenlign_felt("leverandoer", FACIT["leverandoer"], "christiansen & søn a/s") == "korrekt"


def test_leverandoer_med_andet_navn_er_forkert():
    assert sammenlign_felt("leverandoer", FACIT["leverandoer"], "Christiansen ApS") == "forkert"


def test_cvr_med_dk_er_forkert():
    # Kun mellemrum fjernes. "DK" foran er en fejl i udtrækket.
    assert sammenlign_felt("cvr", "43890832", "DK43890832") == "forkert"


def test_fakturanummer_skelner_store_og_smaa_bogstaver():
    assert sammenlign_felt("fakturanummer", "INV-7482", "inv-7482") == "forkert"


def test_dato_skal_vaere_praecis():
    assert sammenlign_felt("dato", "2026-01-13", "2026-01-13") == "korrekt"
    assert sammenlign_felt("dato", "2026-01-13", "2026-01-14") == "forkert"
    assert sammenlign_felt("dato", "2026-01-13", "13-01-2026") == "forkert"


@pytest.mark.parametrize("faaet, udfald", [
    (463.75, "korrekt"), ("463.75", "korrekt"), (463.74, "forkert"), (463.76, "forkert"),
])
def test_beloeb_skal_passe_paa_oeret(faaet, udfald):
    assert sammenlign_felt("total", 463.75, faaet) == udfald


def test_beloeb_der_ikke_er_et_tal_er_forkert():
    assert sammenlign_felt("total", 463.75, "463,75 kr.") == "forkert"


def test_manglende_felt():
    assert sammenlign_felt("cvr", "43890832", None) == "mangler"
    assert sammenlign_felt("cvr", "43890832", "") == "mangler"


# ---------- sammenligning af en hel faktura ----------

def test_hel_faktura_korrekt():
    udtraek = {k: v for k, v in FACIT.items() if k != "_layout"} | {"sikkerhed": 0.9}
    assert set(sammenlign_faktura(FACIT, udtraek).values()) == {"korrekt"}


def test_layout_sammenlignes_ikke():
    udfald = sammenlign_faktura(FACIT, {k: v for k, v in FACIT.items() if k != "_layout"})
    assert "_layout" not in udfald
    assert list(udfald) == FELTER


def test_fejlet_udtraek_giver_mangler_i_alle_felter():
    assert set(sammenlign_faktura(FACIT, None).values()) == {"mangler"}


def test_blandet_udfald():
    udtraek = dict(FACIT, cvr="12345678", total=None)
    udfald = sammenlign_faktura(FACIT, udtraek)
    assert udfald["cvr"] == "forkert"
    assert udfald["total"] == "mangler"
    assert udfald["leverandoer"] == "korrekt"
