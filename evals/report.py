"""Beregner nøgletal pr. model og skriver RESULTS.md."""

import math
from dataclasses import dataclass
from statistics import mean

from evals.compare import FELTER

# Fast, omtrentlig kurs til at vise priser i kroner. Opdatér efter behov.
USD_TIL_DKK = 6.50

LAYOUTS = ["klassisk", "moderne", "engelsk", "skannet"]


@dataclass
class FakturaEval:
    navn: str
    layout: str
    facit: dict
    udfald: dict[str, str]  # felt -> korrekt / forkert / mangler
    resultat: dict | None   # ExtractionResult som dict, None hvis udtrækket fejlede

    @property
    def alle_korrekte(self) -> bool:
        return all(u == "korrekt" for u in self.udfald.values())


def p95(vaerdier: list[float]) -> float:
    """95-percentilen efter nearest rank-metoden."""
    sorteret = sorted(vaerdier)
    return sorteret[math.ceil(0.95 * len(sorteret)) - 1]


def snit(vaerdier: list[float]) -> float | None:
    return mean(vaerdier) if vaerdier else None


def lav_rapport(model: str, evals: list[FakturaEval]) -> dict:
    koerte = [e for e in evals if e.resultat]
    priser = [e.resultat["pris_usd"] for e in koerte]
    tider = [e.resultat["varighed_s"] for e in koerte]

    pr_layout = {}
    for layout in LAYOUTS:
        gruppe = [e for e in evals if e.layout == layout]
        if gruppe:
            korrekte = sum(u == "korrekt" for e in gruppe for u in e.udfald.values())
            pr_layout[layout] = {"fakturaer": len(gruppe),
                                 "felt_noejagtighed": korrekte / (len(gruppe) * len(FELTER))}

    fejl = [
        {"faktura": e.navn, "layout": e.layout, "felt": felt, "udfald": udfald,
         "forventet": e.facit[felt],
         "faaet": e.resultat["faktura"].get(felt) if e.resultat else None}
        for e in evals for felt, udfald in e.udfald.items() if udfald != "korrekt"
    ]

    return {
        "model": model,
        "fakturaer": len(evals),
        "fejlede_kald": len(evals) - len(koerte),
        "andel_7_af_7": sum(e.alle_korrekte for e in evals) / len(evals),
        "felt_noejagtighed": {
            felt: sum(e.udfald[felt] == "korrekt" for e in evals) / len(evals) for felt in FELTER},
        "pr_layout": pr_layout,
        "pris_usd_snit": snit(priser),
        "pris_dkk_snit": snit(priser) * USD_TIL_DKK if priser else None,
        "pris_usd_samlet": sum(priser),
        "tid_s_snit": snit(tider),
        "tid_s_p95": p95(tider) if tider else None,
        "sikkerhed_snit_korrekte": snit(
            [e.resultat["faktura"]["sikkerhed"] for e in koerte if e.alle_korrekte]),
        "sikkerhed_snit_forkerte": snit(
            [e.resultat["faktura"]["sikkerhed"] for e in koerte if not e.alle_korrekte]),
        "fejl": fejl,
    }


# ---------- RESULTS.md ----------

def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:.1f} %".replace(".", ",")


def _tal(x: float | None, decimaler: int) -> str:
    return "–" if x is None else f"{x:.{decimaler}f}".replace(".", ",")


def konklusion(rapporter: list[dict]) -> list[str]:
    n = rapporter[0]["fakturaer"]
    bedste_andel = max(r["andel_7_af_7"] for r in rapporter)
    bedste = [r["model"] for r in rapporter if r["andel_7_af_7"] == bedste_andel]
    billigst = min(rapporter, key=lambda r: r["pris_usd_snit"] or math.inf)
    hurtigst = min(rapporter, key=lambda r: r["tid_s_snit"] or math.inf)

    antal = f"{round(bedste_andel * n)}/{n} fakturaer helt korrekte (alle 7 felter)"
    if len(bedste) == len(rapporter) > 1:
        noejagtighed = f"- **Nøjagtighed:** uafgjort - alle modeller fik {antal}."
    else:
        navne = " og ".join(f"`{m}`" for m in bedste)
        noejagtighed = f"- **Mest nøjagtig:** {navne} med {antal}."
    linjer = [
        noejagtighed,
        f"- **Billigst:** `{billigst['model']}` med {_tal(billigst['pris_usd_snit'], 4)} USD "
        f"({_tal(billigst['pris_dkk_snit'], 3)} kr.) pr. faktura.",
        f"- **Hurtigst:** `{hurtigst['model']}` med {_tal(hurtigst['tid_s_snit'], 1)} s "
        f"i gennemsnit pr. faktura.",
    ]
    return linjer


def skriv_results_md(rapporter: list[dict], dato: str) -> str:
    modeller = [r["model"] for r in rapporter]
    n = rapporter[0]["fakturaer"]

    def raekke(navn: str, vaerdier: list[str]) -> str:
        return f"| {navn} | " + " | ".join(vaerdier) + " |"

    linjer = [
        "# Evals: nøjagtighed, pris og tid",
        "",
        f"Udtræk af {n} syntetiske danske og engelske fakturaer med Claude, sammenlignet felt "
        f"for felt med facit. Kørt {dato} med samme system-prompt for alle modeller.",
        "",
        "## Konklusion",
        "",
        *konklusion(rapporter),
        "",
        "## Sammenligning",
        "",
        raekke("", [f"`{m}`" for m in modeller]),
        "|---" * (len(modeller) + 1) + "|",
        raekke("**Fakturaer med 7/7 felter korrekte**",
               [f"**{_pct(r['andel_7_af_7'])}** ({round(r['andel_7_af_7'] * n)}/{n})"
                for r in rapporter]),
    ]
    for felt in FELTER:
        linjer.append(raekke(f"Felt: {felt}", [_pct(r["felt_noejagtighed"][felt]) for r in rapporter]))
    for layout in LAYOUTS:
        if layout in rapporter[0]["pr_layout"]:
            antal = rapporter[0]["pr_layout"][layout]["fakturaer"]
            linjer.append(raekke(f"Layout: {layout} ({antal} fakturaer)",
                                 [_pct(r["pr_layout"][layout]["felt_noejagtighed"]) for r in rapporter]))
    linjer += [
        raekke("Pris pr. faktura (USD)", [_tal(r["pris_usd_snit"], 4) for r in rapporter]),
        raekke(f"Pris pr. faktura (kr., kurs {_tal(USD_TIL_DKK, 2)})",
               [_tal(r["pris_dkk_snit"], 3) for r in rapporter]),
        raekke("Pris pr. 1.000 fakturaer (kr.)",
               [_tal(r["pris_dkk_snit"] and r["pris_dkk_snit"] * 1000, 0) for r in rapporter]),
        raekke("Tid pr. faktura, gennemsnit (s)", [_tal(r["tid_s_snit"], 1) for r in rapporter]),
        raekke("Tid pr. faktura, p95 (s)", [_tal(r["tid_s_p95"], 1) for r in rapporter]),
        raekke("Sikkerhed, snit på helt korrekte fakturaer",
               [_tal(r["sikkerhed_snit_korrekte"], 2) for r in rapporter]),
        raekke("Sikkerhed, snit på fakturaer med fejl",
               [_tal(r["sikkerhed_snit_forkerte"], 2) for r in rapporter]),
        raekke("Fejlede API-kald", [str(r["fejlede_kald"]) for r in rapporter]),
        "",
        "Feltnøjagtighed pr. layout er andelen af korrekte felter blandt alle felter i det layout.",
        "",
        "## Fejl",
        "",
    ]
    for r in rapporter:
        linjer.append(f"### `{r['model']}`")
        linjer.append("")
        if not r["fejl"]:
            linjer += ["Ingen fejl.", ""]
            continue
        linjer += ["| Faktura | Layout | Felt | Forventet | Fået |", "|---|---|---|---|---|"]
        for f in r["fejl"]:
            faaet = "*(mangler)*" if f["udfald"] == "mangler" else f"`{f['faaet']}`"
            linjer.append(f"| {f['faktura']} | {f['layout']} | {f['felt']} | "
                          f"`{f['forventet']}` | {faaet} |")
        linjer.append("")
    linjer += [
        "## Begrænsninger",
        "",
        "- Fakturaerne er syntetiske og pænt opstillede. Alle PDF'er, også de \"skannede\", "
        "har et tekstlag, så de tester ikke rigtig OCR af billeder. Et sæt, hvor alle modeller "
        "rammer tæt på 100 %, er for nemt til at skille dem ad på nøjagtighed.",
        "- 30 fakturaer er et lille sæt. Én fejl flytter andelen med 3,3 procentpoint.",
        "- Tider er målt fra én maskine og omfatter netværk. De svinger fra kørsel til kørsel.",
        "",
        "## Metode",
        "",
        "- Fakturaerne er lavet med `scripts/generate_invoices.py` (seed 42) i fire layouts: "
        "klassisk, moderne, engelsk og \"skannet\" (skæv side med støj).",
        "- Leverandør sammenlignes uden forskel på store/små bogstaver og ekstra mellemrum. "
        "CVR og fakturanummer sammenlignes som tekst uden mellemrum, datoen præcist og beløb "
        "på øret.",
        "- Rådata ligger i `evals/cache/` og nøgletallene i `evals/results/`. "
        "Rapporten kan genskabes uden API-kald med `python -m evals.run_evals --models ... --yes`.",
        "",
    ]
    return "\n".join(linjer)
