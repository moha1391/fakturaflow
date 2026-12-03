"""Forretningsregler for udtrukne fakturaer.

Hver regel er en ren funktion, der får de værdier, den skal bruge, og
returnerer et Fund eller None. validate() kører alle reglerne og samler
resultatet. Kun DUBLET-reglen kræver et opslag i databasen, og det opslag
sker i validate(), så selve reglen stadig er ren.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from fakturaflow.db import find_original
from fakturaflow.schema import Faktura

STANDARD_SIKKERHED_TAERSKEL = 0.85
TOLERANCE = Decimal("0.01")  # kr.
MOMSSATS = Decimal("0.25")
CVR_VAEGTE = [2, 7, 6, 5, 4, 3, 2, 1]


@dataclass
class Fund:
    kode: str
    alvorlighed: Literal["fejl", "advarsel"]
    besked: str


@dataclass
class ValidationResult:
    status: Literal["godkendt", "til_gennemsyn"]
    fund: list[Fund] = field(default_factory=list)
    dublet_af_id: int | None = None  # id på originalen, hvis fakturaen er en dublet


# ---------- reglerne ----------

def tjek_cvr(cvr: str) -> Fund | None:
    gyldigt = (len(cvr) == 8 and cvr.isdigit()
               and sum(int(c) * v for c, v in zip(cvr, CVR_VAEGTE)) % 11 == 0)
    if gyldigt:
        return None
    return Fund("CVR_UGYLDIG", "fejl", f"CVR-nummeret {cvr} består ikke modulus 11-kontrollen.")


def tjek_sum(beloeb_ex_moms: Decimal, moms: Decimal, total: Decimal) -> Fund | None:
    if abs(beloeb_ex_moms + moms - total) <= TOLERANCE:
        return None
    return Fund("SUM_PASSER_IKKE", "fejl",
                f"Beløb ekskl. moms ({beloeb_ex_moms}) + moms ({moms}) = "
                f"{beloeb_ex_moms + moms}, men total er {total}.")


def tjek_moms(beloeb_ex_moms: Decimal, moms: Decimal) -> Fund | None:
    forventet = (beloeb_ex_moms * MOMSSATS).quantize(TOLERANCE)
    if abs(moms - forventet) <= TOLERANCE:
        return None
    return Fund("MOMS_IKKE_25", "advarsel",
                f"Momsen er {moms}, men 25 % af {beloeb_ex_moms} er {forventet}.")


def tjek_dato_fremtid(dato: date, idag: date) -> Fund | None:
    if dato <= idag:
        return None
    return Fund("DATO_I_FREMTIDEN", "fejl", f"Fakturadatoen {dato} ligger efter i dag ({idag}).")


def tjek_dato_gammel(dato: date, idag: date) -> Fund | None:
    try:
        for_to_aar_siden = idag.replace(year=idag.year - 2)
    except ValueError:  # 29. februar
        for_to_aar_siden = idag.replace(year=idag.year - 2, day=28)
    if dato >= for_to_aar_siden:
        return None
    return Fund("DATO_GAMMEL", "advarsel", f"Fakturadatoen {dato} er mere end 2 år gammel.")


def tjek_dublet(cvr: str, fakturanummer: str, original_id: int | None) -> Fund | None:
    if original_id is None:
        return None
    return Fund("DUBLET", "fejl",
                f"Faktura {fakturanummer} fra CVR {cvr} findes allerede (id {original_id}).")


def tjek_sikkerhed(sikkerhed: float, taerskel: float) -> Fund | None:
    if sikkerhed >= taerskel:
        return None
    return Fund("LAV_SIKKERHED", "advarsel",
                f"Modellens sikkerhed er {sikkerhed:.2f}, under tærsklen {taerskel:.2f}.")


# ---------- samlet validering ----------

def validate(faktura: Faktura, db_session: Session, *,
             idag: date | None = None,
             sikkerhed_taerskel: float = STANDARD_SIKKERHED_TAERSKEL) -> ValidationResult:
    idag = idag or date.today()
    original = find_original(db_session, faktura.cvr, faktura.fakturanummer)
    original_id = original.id if original else None

    resultater = [
        tjek_cvr(faktura.cvr),
        tjek_sum(faktura.beloeb_ex_moms, faktura.moms, faktura.total),
        tjek_moms(faktura.beloeb_ex_moms, faktura.moms),
        tjek_dato_fremtid(faktura.dato, idag),
        tjek_dato_gammel(faktura.dato, idag),
        tjek_dublet(faktura.cvr, faktura.fakturanummer, original_id),
        tjek_sikkerhed(faktura.sikkerhed, sikkerhed_taerskel),
    ]
    fund = [f for f in resultater if f is not None]
    status = "til_gennemsyn" if fund else "godkendt"
    return ValidationResult(status=status, fund=fund, dublet_af_id=original_id)
