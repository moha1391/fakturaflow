"""Hele forløbet for én faktura: udtræk -> validering -> gem i databasen."""

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from fakturaflow.db import FakturaDB, ValideringsfundDB, get_engine
from fakturaflow.extract import ExtractionResult, extract_invoice
from fakturaflow.validate import STANDARD_SIKKERHED_TAERSKEL, ValidationResult, validate

log = logging.getLogger(__name__)


@dataclass
class ProcessResult:
    faktura_id: int
    udtraek: ExtractionResult
    validering: ValidationResult


def process_invoice(pdf_path: str | Path, session: Session | None = None,
                    model: str | None = None) -> ProcessResult:
    """Udtræk, valider og gem én faktura. Uden session åbnes en ny forbindelse."""
    if session is None:
        with Session(get_engine()) as ny_session:
            return process_invoice(pdf_path, ny_session, model)

    udtraek = extract_invoice(pdf_path, model)
    taerskel = float(os.getenv("SIKKERHED_TAERSKEL", STANDARD_SIKKERHED_TAERSKEL))
    validering = validate(udtraek.faktura, session, sikkerhed_taerskel=taerskel)

    f = udtraek.faktura
    raekke = FakturaDB(
        filnavn=udtraek.fil,
        leverandoer=f.leverandoer, cvr=f.cvr, fakturanummer=f.fakturanummer, dato=f.dato,
        beloeb_ex_moms=f.beloeb_ex_moms, moms=f.moms, total=f.total, sikkerhed=f.sikkerhed,
        status=validering.status,
        dublet_af_id=validering.dublet_af_id,
        model=udtraek.model,
        input_tokens=udtraek.input_tokens, output_tokens=udtraek.output_tokens,
        pris_usd=udtraek.pris_usd, varighed_s=udtraek.varighed_s,
        raa_svar=udtraek.raa_svar,
        fund=[ValideringsfundDB(kode=x.kode, alvorlighed=x.alvorlighed, besked=x.besked)
              for x in validering.fund],
    )
    session.add(raekke)
    session.commit()

    koder = ", ".join(x.kode for x in validering.fund) or "ingen fund"
    log.info("%s: %s (%s)", udtraek.fil, validering.status, koder)
    return ProcessResult(faktura_id=raekke.id, udtraek=udtraek, validering=validering)
