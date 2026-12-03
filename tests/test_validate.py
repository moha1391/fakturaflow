"""Tests af forretningsreglerne. Kalder ikke Claude API'et."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from fakturaflow.db import FakturaDB, get_engine
from fakturaflow.schema import Faktura
from fakturaflow.validate import (tjek_cvr, tjek_dato_fremtid, tjek_dato_gammel, tjek_dublet,
                                  tjek_moms, tjek_sikkerhed, tjek_sum, validate)

IDAG = date(2026, 12, 3)
D = Decimal


# ---------- de enkelte regler ----------

def test_cvr_gyldigt():
    assert tjek_cvr("43890832") is None


@pytest.mark.parametrize("cvr", ["43890833", "12345678"])
def test_cvr_ugyldigt(cvr):
    fund = tjek_cvr(cvr)
    assert fund.kode == "CVR_UGYLDIG" and fund.alvorlighed == "fejl"


def test_sum_passer():
    assert tjek_sum(D("371.00"), D("92.75"), D("463.75")) is None


def test_sum_inden_for_tolerance():
    assert tjek_sum(D("371.00"), D("92.75"), D("463.76")) is None


def test_sum_passer_ikke():
    fund = tjek_sum(D("371.00"), D("92.75"), D("563.75"))
    assert fund.kode == "SUM_PASSER_IKKE" and fund.alvorlighed == "fejl"


def test_moms_25_procent():
    assert tjek_moms(D("371.00"), D("92.75")) is None


def test_moms_afrundes_som_paa_fakturaen():
    # 75330,50 * 25 % = 18832,625, som står som 18832,63 på fakturaen
    assert tjek_moms(D("75330.50"), D("18832.63")) is None


def test_moms_20_procent_giver_advarsel():
    fund = tjek_moms(D("1000.00"), D("200.00"))
    assert fund.kode == "MOMS_IKKE_25" and fund.alvorlighed == "advarsel"


def test_dato_i_dag_er_ok():
    assert tjek_dato_fremtid(IDAG, IDAG) is None


def test_dato_i_fremtiden():
    fund = tjek_dato_fremtid(date(2026, 12, 4), IDAG)
    assert fund.kode == "DATO_I_FREMTIDEN" and fund.alvorlighed == "fejl"


def test_dato_praecis_2_aar_gammel_er_ok():
    assert tjek_dato_gammel(date(2024, 12, 3), IDAG) is None


def test_dato_over_2_aar_gammel():
    fund = tjek_dato_gammel(date(2024, 12, 2), IDAG)
    assert fund.kode == "DATO_GAMMEL" and fund.alvorlighed == "advarsel"


def test_dato_gammel_skudaar():
    # 29. februar 2028 minus 2 år findes ikke, så grænsen bliver 28. februar 2026
    assert tjek_dato_gammel(date(2026, 2, 28), date(2028, 2, 29)) is None


def test_ingen_dublet():
    assert tjek_dublet("43890832", "30926", original_id=None) is None


def test_dublet():
    fund = tjek_dublet("43890832", "30926", original_id=7)
    assert fund.kode == "DUBLET" and fund.alvorlighed == "fejl"


def test_sikkerhed_over_taerskel():
    assert tjek_sikkerhed(0.85, taerskel=0.85) is None


def test_lav_sikkerhed():
    fund = tjek_sikkerhed(0.6, taerskel=0.85)
    assert fund.kode == "LAV_SIKKERHED" and fund.alvorlighed == "advarsel"


# ---------- validate() med database ----------

@pytest.fixture
def session():
    engine = get_engine("sqlite://")  # in-memory SQLite, ny for hver test
    with Session(engine) as s:
        yield s


def lav_faktura(**aendringer) -> Faktura:
    data = {
        "leverandoer": "Christiansen & Søn A/S", "cvr": "43890832", "fakturanummer": "30926",
        "dato": "2026-01-13", "beloeb_ex_moms": 371.0, "moms": 92.75, "total": 463.75,
        "sikkerhed": 0.95,
    }
    return Faktura.model_validate(data | aendringer)


def gem(session: Session, faktura: Faktura, dublet_af_id: int | None = None) -> FakturaDB:
    raekke = FakturaDB(
        filnavn="test.pdf", **faktura.model_dump(), status="godkendt",
        dublet_af_id=dublet_af_id, model="test", input_tokens=0, output_tokens=0,
        pris_usd=0, varighed_s=0, raa_svar={})
    session.add(raekke)
    session.commit()
    return raekke


def test_gyldig_faktura_godkendes(session):
    resultat = validate(lav_faktura(), session, idag=IDAG)
    assert resultat.status == "godkendt"
    assert resultat.fund == []


def test_dublet_fanges_med_database(session):
    original = gem(session, lav_faktura())
    resultat = validate(lav_faktura(total=463.75), session, idag=IDAG)
    assert resultat.status == "til_gennemsyn"
    assert [f.kode for f in resultat.fund] == ["DUBLET"]
    assert resultat.dublet_af_id == original.id


def test_samme_fakturanummer_fra_anden_leverandoer_er_ikke_dublet(session):
    gem(session, lav_faktura())
    resultat = validate(lav_faktura(cvr="33430981"), session, idag=IDAG)
    assert resultat.status == "godkendt"


def test_advarsel_alene_giver_til_gennemsyn(session):
    resultat = validate(lav_faktura(sikkerhed=0.5), session, idag=IDAG)
    assert resultat.status == "til_gennemsyn"
    assert [f.kode for f in resultat.fund] == ["LAV_SIKKERHED"]


def test_sikkerhed_taerskel_kan_aendres(session):
    resultat = validate(lav_faktura(sikkerhed=0.5), session, idag=IDAG, sikkerhed_taerskel=0.4)
    assert resultat.status == "godkendt"


def test_flere_fund_paa_samme_faktura(session):
    resultat = validate(lav_faktura(cvr="12345678", total=500.0), session, idag=IDAG)
    assert {f.kode for f in resultat.fund} == {"CVR_UGYLDIG", "SUM_PASSER_IKKE"}


# ---------- databasens unikke indeks ----------

def test_dublet_kan_gemmes_med_reference_til_originalen(session):
    original = gem(session, lav_faktura())
    dublet = gem(session, lav_faktura(), dublet_af_id=original.id)
    assert dublet.dublet_af_id == original.id


def test_to_originaler_med_samme_cvr_og_nummer_afvises(session):
    gem(session, lav_faktura())
    with pytest.raises(IntegrityError):
        gem(session, lav_faktura())
