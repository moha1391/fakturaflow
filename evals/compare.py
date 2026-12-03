"""Sammenligning af udtrukne felter med facit. Kun rene funktioner."""

from decimal import Decimal, InvalidOperation
from typing import Literal

FELTER = ["leverandoer", "cvr", "fakturanummer", "dato", "beloeb_ex_moms", "moms", "total"]
BELOEB_FELTER = {"beloeb_ex_moms", "moms", "total"}

Udfald = Literal["korrekt", "forkert", "mangler"]


def normaliser(felt: str, vaerdi) -> str | Decimal | None:
    """Gør en værdi klar til sammenligning. Tom værdi giver None."""
    if vaerdi is None:
        return None
    if felt in BELOEB_FELTER:
        return Decimal(str(vaerdi)).quantize(Decimal("0.01"))  # præcis på øret
    tekst = str(vaerdi)
    if felt == "leverandoer":
        tekst = " ".join(tekst.split()).casefold()  # store/små bogstaver og ekstra mellemrum
    elif felt in ("cvr", "fakturanummer"):
        tekst = "".join(tekst.split())  # ingen mellemrum
    return tekst or None  # dato sammenlignes præcist som ÅÅÅÅ-MM-DD


def sammenlign_felt(felt: str, forventet, faaet) -> Udfald:
    try:
        faaet_norm = normaliser(felt, faaet)
    except InvalidOperation:  # fx et beløb, der ikke er et tal
        return "forkert"
    if faaet_norm is None:
        return "mangler"
    return "korrekt" if faaet_norm == normaliser(felt, forventet) else "forkert"


def sammenlign_faktura(facit: dict, udtraek: dict | None) -> dict[str, Udfald]:
    """Udfald pr. felt. udtraek er None, hvis udtrækket fejlede helt."""
    udtraek = udtraek or {}
    return {felt: sammenlign_felt(felt, facit[felt], udtraek.get(felt)) for felt in FELTER}
