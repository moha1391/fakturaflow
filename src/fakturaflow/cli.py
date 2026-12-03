"""Kommandolinje til FakturaFlow.

Eksempler:
    python -m fakturaflow.cli extract data/invoices/faktura_001.pdf
    python -m fakturaflow.cli process data/invoices --model claude-sonnet-5-5
    python -m fakturaflow.cli status
"""

import argparse
import logging
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from fakturaflow.db import FakturaDB, get_engine
from fakturaflow.extract import UkendtModelError, extract_invoice, valgt_model
from fakturaflow.pipeline import process_invoice

log = logging.getLogger("fakturaflow")


def find_pdfer(stier: list[Path]) -> list[Path]:
    pdfer = []
    for sti in stier:
        pdfer += sorted(sti.glob("*.pdf")) if sti.is_dir() else [sti]
    return pdfer


# ---------- kommandoer ----------

def kommando_extract(args, model: str):
    """Kun udtræk: gemmer JSON i --output, rører ikke databasen."""
    args.output.mkdir(parents=True, exist_ok=True)
    pdfer = find_pdfer(args.stier)
    ok, fejl, samlet_pris, samlet_tid = 0, 0, 0.0, 0.0
    for pdf in pdfer:
        try:
            resultat = extract_invoice(pdf, model=model)
        except Exception as e:  # én dårlig faktura må ikke stoppe resten
            log.error("%s: fejlede: %s", pdf.name, e)
            fejl += 1
            continue
        (args.output / f"{pdf.stem}.json").write_text(
            resultat.model_dump_json(indent=2), encoding="utf-8")
        ok += 1
        samlet_pris += resultat.pris_usd
        samlet_tid += resultat.varighed_s

    if len(pdfer) > 1:
        snit = samlet_tid / ok if ok else 0.0
        log.info("Færdig: %d OK, %d fejl. Samlet pris $%.4f, gennemsnit %.1f s pr. faktura",
                 ok, fejl, samlet_pris, snit)


def kommando_process(args, model: str):
    """Udtræk, valider og gem i databasen."""
    pdfer = find_pdfer(args.stier)
    antal = Counter()
    koder = Counter()
    samlet_pris = 0.0
    with Session(get_engine()) as session:
        for pdf in pdfer:
            try:
                resultat = process_invoice(pdf, session, model=model)
            except Exception as e:
                session.rollback()
                log.error("%s: fejlede: %s", pdf.name, e)
                antal["fejlet"] += 1
                continue
            antal[resultat.validering.status] += 1
            koder.update(f.kode for f in resultat.validering.fund)
            samlet_pris += resultat.udtraek.pris_usd

    if len(pdfer) > 1:
        log.info("Færdig: %d godkendt, %d til_gennemsyn, %d fejlet. Samlet pris $%.4f",
                 antal["godkendt"], antal["til_gennemsyn"], antal["fejlet"], samlet_pris)
        if koder:
            log.info("Hyppigste fund: %s",
                     ", ".join(f"{kode} ({n})" for kode, n in koder.most_common(5)))


def kommando_status(args):
    """Viser fakturaerne i databasen som en tabel."""
    with Session(get_engine()) as session:
        fakturaer = session.scalars(
            select(FakturaDB).options(selectinload(FakturaDB.fund)).order_by(FakturaDB.id)
        ).all()
        if not fakturaer:
            print("Databasen er tom. Kør først: python -m fakturaflow.cli process <pdf/mappe>")
            return
        bredde = max(len("Filnavn"), *(len(f.filnavn) for f in fakturaer))
        print(f"{'Filnavn':<{bredde}}  {'Leverandør':<30} {'Total':>13}  {'Status':<14} {'Fund':>4}")
        print("-" * (bredde + 67))
        for f in fakturaer:
            print(f"{f.filnavn:<{bredde}}  {f.leverandoer[:30]:<30} {dansk_beloeb(f.total):>13}  "
                  f"{f.status:<14} {len(f.fund):>4}")


def dansk_beloeb(beloeb) -> str:
    """1234.5 -> '1.234,50'"""
    return f"{beloeb:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------- opsætning ----------

def main():
    parser = argparse.ArgumentParser(description="FakturaFlow: fakturadata med Claude.")
    under = parser.add_subparsers(dest="kommando", required=True)

    p_extract = under.add_parser("extract", help="Udtræk data og gem som JSON (ingen database)")
    p_process = under.add_parser("process", help="Udtræk, valider og gem i databasen")
    for p in (p_extract, p_process):
        p.add_argument("stier", nargs="+", type=Path, help="PDF-filer og/eller mapper med PDF'er")
        p.add_argument("--model",
                       help="Claude-model, fx claude-sonnet-5-5. Overskriver ANTHROPIC_MODEL.")
    p_extract.add_argument("--output", type=Path, default=Path("data/output"),
                           help="Mappe til JSON-resultaterne (standard: data/output)")
    under.add_parser("status", help="Vis fakturaerne i databasen")

    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    # HTTP-bibliotekets egne linjer pr. request er bare støj her
    for navn in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(navn).setLevel(logging.WARNING)

    if args.kommando == "status":
        kommando_status(args)
        return

    # Tjek modellen én gang, før der bruges penge på API-kald
    try:
        model = valgt_model(args.model)
    except UkendtModelError as e:
        parser.error(str(e))

    if args.kommando == "extract":
        kommando_extract(args, model)
    else:
        kommando_process(args, model)


if __name__ == "__main__":
    main()
