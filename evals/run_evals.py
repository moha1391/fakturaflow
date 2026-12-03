"""Kør evals: udtræk alle fakturaer med en eller flere modeller og sammenlign med facit.

Kør fra projektets rod:
    python -m evals.run_evals --models claude-opus-5-5,claude-sonnet-5-5,claude-haiku-5-5

Resultaterne caches i evals/cache/<model>/<faktura>.json, så en ny kørsel kun
betaler for de fakturaer, der mangler. Databasen bliver ikke rørt.
"""

import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

from evals.compare import sammenlign_faktura
from evals.report import FakturaEval, lav_rapport, skriv_results_md
from fakturaflow.extract import (STANDARD_MODEL, UkendtModelError, beregn_pris, extract_invoice,
                                 tjek_model_har_pris)

log = logging.getLogger("evals")

EVALS_MAPPE = Path(__file__).resolve().parent
CACHE_MAPPE = EVALS_MAPPE / "cache"
RESULTAT_MAPPE = EVALS_MAPPE / "results"

# Konservativt skøn, når en model ikke har nogen resultater i cachen endnu.
# En faktura bruger typisk ca. 3.200 input- og 300 output-tokens.
SKOEN_INPUT_TOKENS = 4000
SKOEN_OUTPUT_TOKENS = 1000


def cache_fil(model: str, pdf: Path) -> Path:
    return CACHE_MAPPE / model / f"{pdf.stem}.json"


def laes_cache(model: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((CACHE_MAPPE / model).glob("*.json"))]


def prisoverslag(model: str, antal_kald: int) -> tuple[float, str]:
    """(USD for antal_kald, hvordan prisen er fundet)."""
    tidligere = laes_cache(model)
    if tidligere:
        snit = sum(r["pris_usd"] for r in tidligere) / len(tidligere)
        return antal_kald * snit, f"snit af {len(tidligere)} tidligere kald"
    skoen = float(beregn_pris(model, SKOEN_INPUT_TOKENS, SKOEN_OUTPUT_TOKENS))
    return antal_kald * skoen, "konservativt skøn"


def koer_udtraek(model: str, pdfer: list[Path]) -> None:
    for pdf in pdfer:
        fil = cache_fil(model, pdf)
        fil.unlink(missing_ok=True)  # et gammelt resultat må ikke stå tilbage, hvis kaldet fejler
        try:
            resultat = extract_invoice(pdf, model=model)
        except Exception as e:
            log.error("%s / %s: fejlede: %s", model, pdf.name, e)
            continue
        fil.parent.mkdir(parents=True, exist_ok=True)
        fil.write_text(resultat.model_dump_json(indent=2), encoding="utf-8")


def evaluer(model: str, pdfer: list[Path], facit_mappe: Path) -> list[FakturaEval]:
    evals = []
    for pdf in pdfer:
        facit = json.loads((facit_mappe / f"{pdf.stem}.json").read_text(encoding="utf-8"))
        fil = cache_fil(model, pdf)
        resultat = json.loads(fil.read_text(encoding="utf-8")) if fil.exists() else None
        udfald = sammenlign_faktura(facit, resultat["faktura"] if resultat else None)
        evals.append(FakturaEval(pdf.stem, facit["_layout"], facit, udfald, resultat))
    return evals


def main():
    parser = argparse.ArgumentParser(description="Mål nøjagtighed, pris og tid for udtrækket.")
    parser.add_argument("--models", default=STANDARD_MODEL,
                        help="Kommasepareret liste af model-ID'er fra pristabellen")
    parser.add_argument("--invoices", type=Path, default=Path("data/invoices"))
    parser.add_argument("--facit", type=Path, default=Path("data/ground_truth"))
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

    pdfer = sorted(args.invoices.glob("*.pdf"))
    mangler = {m: [p for p in pdfer if args.no_cache or not cache_fil(m, p).exists()]
               for m in modeller}

    # ---------- prisoverslag og bekræftelse ----------
    antal_kald = sum(len(v) for v in mangler.values())
    if antal_kald:
        print("\nPrisoverslag:")
        samlet = 0.0
        for model, liste in mangler.items():
            usd, kilde = prisoverslag(model, len(liste))
            samlet += usd
            print(f"  {model:<20} {len(liste):>3} kald   ca. ${usd:.4f}   ({kilde})")
        print(f"  {'I alt':<20} {antal_kald:>3} kald   ca. ${samlet:.4f}\n")
        if not args.yes and input("Fortsæt? [j/N] ").strip().lower() not in ("j", "ja", "y"):
            print("Afbrudt.")
            sys.exit(1)
        for model, liste in mangler.items():
            if liste:
                log.info("Kører %d fakturaer med %s", len(liste), model)
                koer_udtraek(model, liste)
    else:
        log.info("Alle resultater findes i cachen - ingen API-kald")

    # ---------- rapport ----------
    dato = date.today().isoformat()
    RESULTAT_MAPPE.mkdir(parents=True, exist_ok=True)
    rapporter = []
    for model in modeller:
        rapport = lav_rapport(model, evaluer(model, pdfer, args.facit))
        rapporter.append(rapport)
        (RESULTAT_MAPPE / f"{dato}_{model}.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        log.info("%s: %.1f %% fakturaer helt korrekte, %d fejl i alt, $%.4f pr. faktura",
                 model, rapport["andel_7_af_7"] * 100, len(rapport["fejl"]),
                 rapport["pris_usd_snit"] or 0)

    (EVALS_MAPPE / "RESULTS.md").write_text(skriv_results_md(rapporter, dato), encoding="utf-8")
    log.info("Rapport skrevet til evals/RESULTS.md")


if __name__ == "__main__":
    main()
