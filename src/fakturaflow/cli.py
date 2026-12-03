"""Kommandolinje til udtræk af fakturadata.

Eksempler:
    python -m fakturaflow.cli data/invoices/faktura_001.pdf
    python -m fakturaflow.cli data/invoices
"""

import argparse
import logging
from pathlib import Path

from fakturaflow.extract import extract_invoice

log = logging.getLogger("fakturaflow")


def find_pdfer(stier: list[Path]) -> list[Path]:
    pdfer = []
    for sti in stier:
        pdfer += sorted(sti.glob("*.pdf")) if sti.is_dir() else [sti]
    return pdfer


def main():
    parser = argparse.ArgumentParser(description="Træk data ud af faktura-PDF'er med Claude.")
    parser.add_argument("stier", nargs="+", type=Path, help="PDF-filer og/eller mapper med PDF'er")
    parser.add_argument("--output", type=Path, default=Path("data/output"),
                        help="Mappe til JSON-resultaterne (standard: data/output)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    # HTTP-bibliotekets egne linjer pr. request er bare støj her
    for navn in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(navn).setLevel(logging.WARNING)

    pdfer = find_pdfer(args.stier)
    args.output.mkdir(parents=True, exist_ok=True)

    ok, fejl, samlet_pris, samlet_tid = 0, 0, 0.0, 0.0
    for pdf in pdfer:
        try:
            resultat = extract_invoice(pdf)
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


if __name__ == "__main__":
    main()
