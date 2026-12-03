"""Kør evals: udtræk alle fakturaer i et test-sæt med en eller flere modeller og
sammenlign med facit.

Kør fra projektets rod:
    python -m evals.run_evals --set svaer --models claude-opus-5-5,claude-sonnet-5-5,claude-haiku-5-5

Resultaterne caches i evals/cache/<sæt>/<model>/<faktura>.json, så en ny kørsel
kun betaler for de fakturaer, der mangler. Databasen bliver ikke rørt.
"""

import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

import pypdfium2 as pdfium

from evals.compare import sammenlign_faktura
from evals.report import FakturaEval, lav_rapport, skriv_results_md
from fakturaflow.extract import (STANDARD_MODEL, UkendtModelError, beregn_pris, extract_invoice,
                                 tjek_model_har_pris)

log = logging.getLogger("evals")

EVALS_MAPPE = Path(__file__).resolve().parent
CACHE_MAPPE = EVALS_MAPPE / "cache"
RESULTAT_MAPPE = EVALS_MAPPE / "results"

SAET = {
    "standard": {
        "titel": "Standard-sættet",
        "invoices": Path("data/invoices"),
        "facit": Path("data/ground_truth"),
        "beskrivelse": "30 pænt opstillede fakturaer i fire layouts. Alle har et tekstlag.",
    },
    "svaer": {
        "titel": "Det svære sæt",
        "invoices": Path("data/invoices_svaer"),
        "facit": Path("data/ground_truth_svaer"),
        "beskrivelse": (
            "20 fakturaer med fælder: 8 skanninger uden tekstlag (rotation, sløring, støj, "
            "JPEG og 150-200 DPI i stigende grad), 4 hvor kunden står øverst og sælgeren småt, "
            "3 med mange numre (bl.a. et telefonnummer, der ligner et CVR), 3 med rabat og "
            "gebyr, og 2 på to sider med totalerne kun på side 2."),
    },
}

# Konservativt skøn pr. PDF-side, når en model ikke har resultater i cachen for sættet.
# En side bruger typisk ca. 3.200 input- og 300 output-tokens.
SKOEN_INPUT_TOKENS_PR_SIDE = 4000
SKOEN_OUTPUT_TOKENS = 1000


def cache_fil(saet: str, model: str, pdf: Path) -> Path:
    return CACHE_MAPPE / saet / model / f"{pdf.stem}.json"


def laes_cache(saet: str, model: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((CACHE_MAPPE / saet / model).glob("*.json"))]


def prisoverslag(saet: str, model: str, pdfer: list[Path]) -> tuple[float, str]:
    """(USD for at køre pdfer, hvordan prisen er fundet)."""
    tidligere = laes_cache(saet, model)
    if tidligere:
        snit = sum(r["pris_usd"] for r in tidligere) / len(tidligere)
        return len(pdfer) * snit, f"snit af {len(tidligere)} tidligere kald i sættet"
    usd = sum(float(beregn_pris(model, len(pdfium.PdfDocument(p)) * SKOEN_INPUT_TOKENS_PR_SIDE,
                                SKOEN_OUTPUT_TOKENS)) for p in pdfer)
    return usd, "konservativt skøn pr. side"


def koer_udtraek(saet: str, model: str, pdfer: list[Path]) -> None:
    for pdf in pdfer:
        fil = cache_fil(saet, model, pdf)
        fil.unlink(missing_ok=True)  # et gammelt resultat må ikke stå tilbage, hvis kaldet fejler
        try:
            resultat = extract_invoice(pdf, model=model)
        except Exception as e:
            log.error("%s / %s: fejlede: %s", model, pdf.name, e)
            continue
        fil.parent.mkdir(parents=True, exist_ok=True)
        fil.write_text(resultat.model_dump_json(indent=2), encoding="utf-8")


def evaluer(saet: str, model: str) -> list[FakturaEval]:
    evals = []
    for pdf in sorted(SAET[saet]["invoices"].glob("*.pdf")):
        facit = json.loads((SAET[saet]["facit"] / f"{pdf.stem}.json").read_text(encoding="utf-8"))
        fil = cache_fil(saet, model, pdf)
        resultat = json.loads(fil.read_text(encoding="utf-8")) if fil.exists() else None
        udfald = sammenlign_faktura(facit, resultat["faktura"] if resultat else None)
        evals.append(FakturaEval(pdf.stem, facit, udfald, resultat))
    return evals


def main():
    parser = argparse.ArgumentParser(description="Mål nøjagtighed, pris og tid for udtrækket.")
    parser.add_argument("--set", choices=list(SAET), default="standard", dest="saet",
                        help="Hvilket test-sæt der køres (standard: standard)")
    parser.add_argument("--models", default=STANDARD_MODEL,
                        help="Kommasepareret liste af model-ID'er fra pristabellen")
    parser.add_argument("--no-cache", action="store_true", help="Kald API'et for alle fakturaer")
    parser.add_argument("--yes", action="store_true", help="Spring bekræftelsen over")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    for navn in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(navn).setLevel(logging.WARNING)

    modeller = [m.strip() for m in args.models.split(",") if m.strip()]
    try:
        for model in modeller:
            tjek_model_har_pris(model)
    except UkendtModelError as e:
        parser.error(str(e))

    pdfer = sorted(SAET[args.saet]["invoices"].glob("*.pdf"))
    if not pdfer:
        parser.error(f"Ingen PDF'er i {SAET[args.saet]['invoices']}. Kør generatoren først.")
    mangler = {m: [p for p in pdfer if args.no_cache or not cache_fil(args.saet, m, p).exists()]
               for m in modeller}

    # ---------- prisoverslag og bekræftelse ----------
    antal_kald = sum(len(v) for v in mangler.values())
    if antal_kald:
        print(f"\nPrisoverslag for sættet '{args.saet}':")
        samlet = 0.0
        for model, liste in mangler.items():
            usd, kilde = prisoverslag(args.saet, model, liste) if liste else (0.0, "alt i cachen")
            samlet += usd
            print(f"  {model:<20} {len(liste):>3} kald   ca. ${usd:.4f}   ({kilde})")
        print(f"  {'I alt':<20} {antal_kald:>3} kald   ca. ${samlet:.4f}\n")
        if not args.yes and input("Fortsæt? [j/N] ").strip().lower() not in ("j", "ja", "y"):
            print("Afbrudt.")
            sys.exit(1)
        for model, liste in mangler.items():
            if liste:
                log.info("Kører %d fakturaer med %s", len(liste), model)
                koer_udtraek(args.saet, model, liste)
    else:
        log.info("Alle resultater findes i cachen - ingen API-kald")

    # ---------- rapport ----------
    dato = date.today().isoformat()
    resultat_mappe = RESULTAT_MAPPE / args.saet
    resultat_mappe.mkdir(parents=True, exist_ok=True)
    for model in modeller:
        rapport = lav_rapport(model, evaluer(args.saet, model))
        (resultat_mappe / f"{dato}_{model}.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        log.info("%s: %.1f %% fakturaer helt korrekte, %d fejl i alt, $%.4f pr. faktura",
                 model, rapport["andel_7_af_7"] * 100, len(rapport["fejl"]),
                 rapport["pris_usd_snit"] or 0)

    # RESULTS.md dækker alle sæt, som de valgte modeller har resultater for i cachen
    sektioner = [
        (info["titel"], info["beskrivelse"], [lav_rapport(m, evaluer(saet, m)) for m in modeller])
        for saet, info in SAET.items()
        if all(laes_cache(saet, m) for m in modeller)
    ]
    (EVALS_MAPPE / "RESULTS.md").write_text(skriv_results_md(sektioner, dato), encoding="utf-8")
    log.info("Rapport skrevet til evals/RESULTS.md")


if __name__ == "__main__":
    main()
