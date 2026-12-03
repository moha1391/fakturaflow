"""Beregner nøgletal pr. model og skriver RESULTS.md."""

import math
from dataclasses import dataclass
from statistics import mean

from evals.compare import FELTER

# Fast, omtrentlig kurs til at vise priser i kroner. Opdatér efter behov.
USD_TIL_DKK = 6.50

# Rækkefølge i rapporten. Ukendte layouts og kategorier kommer til sidst.
LAYOUT_ORDEN = ["klassisk", "moderne", "engelsk", "skannet",
                "kundefaelde", "mange_tal", "rabat_gebyr", "to_sider"]
KATEGORI_ORDEN = ["skanning", "kunde-fælde", "mange tal", "rabat/gebyr", "to sider"]


@dataclass
class FakturaEval:
    navn: str
    facit: dict
    udfald: dict[str, str]  # felt -> korrekt / forkert / mangler
    resultat: dict | None   # ExtractionResult som dict, None hvis udtrækket fejlede

    @property
    def layout(self) -> str:
        return self.facit["_layout"]

    @property
    def kategori(self) -> str | None:
        """Fælde-kategori fra det svære sæt, ellers None."""
        return self.facit.get("_svaerhed", {}).get("kategori")

    @property
    def alle_korrekte(self) -> bool:
        return all(u == "korrekt" for u in self.udfald.values())


def p95(vaerdier: list[float]) -> float:
    """95-percentilen efter nearest rank-metoden."""
    sorteret = sorted(vaerdier)
    return sorteret[math.ceil(0.95 * len(sorteret)) - 1]


def snit(vaerdier: list[float]) -> float | None:
    return mean(vaerdier) if vaerdier else None


def sorteret_efter(noegler: set[str], orden: list[str]) -> list[str]:
    return sorted(noegler, key=lambda k: (orden.index(k) if k in orden else len(orden), k))


def gruppe_tal(gruppe: list[FakturaEval]) -> dict:
    korrekte_felter = sum(u == "korrekt" for e in gruppe for u in e.udfald.values())
    return {
        "fakturaer": len(gruppe),
        "andel_7_af_7": sum(e.alle_korrekte for e in gruppe) / len(gruppe),
        "felt_noejagtighed": korrekte_felter / (len(gruppe) * len(FELTER)),
    }


def lav_rapport(model: str, evals: list[FakturaEval]) -> dict:
    koerte = [e for e in evals if e.resultat]
    priser = [e.resultat["pris_usd"] for e in koerte]
    tider = [e.resultat["varighed_s"] for e in koerte]

    layouts = sorteret_efter({e.layout for e in evals}, LAYOUT_ORDEN)
    kategorier = sorteret_efter({e.kategori for e in evals if e.kategori}, KATEGORI_ORDEN)

    fejl = [
        {"faktura": e.navn, "layout": e.layout, "kategori": e.kategori, "felt": felt,
         "udfald": udfald, "forventet": e.facit[felt],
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
        "pr_layout": {l: gruppe_tal([e for e in evals if e.layout == l]) for l in layouts},
        "pr_kategori": {k: gruppe_tal([e for e in evals if e.kategori == k]) for k in kategorier},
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


def _raekke(navn: str, vaerdier: list[str]) -> str:
    return f"| {navn} | " + " | ".join(vaerdier) + " |"


def _hoved(rapporter: list[dict]) -> list[str]:
    return [_raekke("", [f"`{r['model']}`" for r in rapporter]),
            "|---" * (len(rapporter) + 1) + "|"]


def konklusion(titel: str, rapporter: list[dict]) -> list[str]:
    n = rapporter[0]["fakturaer"]
    bedste_andel = max(r["andel_7_af_7"] for r in rapporter)
    bedste = [r["model"] for r in rapporter if r["andel_7_af_7"] == bedste_andel]
    billigst = min(rapporter, key=lambda r: r["pris_usd_snit"] or math.inf)
    hurtigst = min(rapporter, key=lambda r: r["tid_s_snit"] or math.inf)

    resultat = ", ".join(f"`{r['model']}` {round(r['andel_7_af_7'] * n)}/{n}" for r in rapporter)
    if len(bedste) == len(rapporter) > 1:
        vinder = "uafgjort"
    else:
        vinder = "bedst: " + " og ".join(f"`{m}`" for m in bedste)
    linjer = [
        f"**{titel}** ({n} fakturaer)",
        "",
        f"- **Helt korrekte fakturaer:** {resultat} ({vinder}).",
        f"- **Billigst:** `{billigst['model']}` med {_tal(billigst['pris_dkk_snit'], 3)} kr. "
        f"pr. faktura. **Hurtigst:** `{hurtigst['model']}` med "
        f"{_tal(hurtigst['tid_s_snit'], 1)} s i snit.",
    ]
    kategorier = list(rapporter[0]["pr_kategori"])
    if kategorier:
        def samlet(k):
            return mean(r["pr_kategori"][k]["andel_7_af_7"] for r in rapporter)
        svaerest = min(kategorier, key=samlet)
        if samlet(svaerest) < 1:
            linjer.append(f"- **Sværeste fælde:** {svaerest} "
                          f"({_pct(samlet(svaerest))} helt korrekte i snit over modellerne).")
        else:
            linjer.append("- **Fælder:** ingen af fælderne gav fejl hos nogen af modellerne.")
    return linjer + [""]


def sektion(titel: str, beskrivelse: str, rapporter: list[dict]) -> list[str]:
    n = rapporter[0]["fakturaer"]
    linjer = [f"## {titel}", "", beskrivelse, "", "### Sammenligning", "", *_hoved(rapporter),
              _raekke("**Fakturaer med 7/7 felter korrekte**",
                      [f"**{_pct(r['andel_7_af_7'])}** ({round(r['andel_7_af_7'] * n)}/{n})"
                       for r in rapporter])]
    for felt in FELTER:
        linjer.append(_raekke(f"Felt: {felt}", [_pct(r["felt_noejagtighed"][felt]) for r in rapporter]))
    for layout, tal in rapporter[0]["pr_layout"].items():
        linjer.append(_raekke(f"Layout: {layout} ({tal['fakturaer']})",
                              [_pct(r["pr_layout"][layout]["felt_noejagtighed"]) for r in rapporter]))
    linjer += [
        _raekke("Pris pr. faktura (USD)", [_tal(r["pris_usd_snit"], 4) for r in rapporter]),
        _raekke(f"Pris pr. faktura (kr., kurs {_tal(USD_TIL_DKK, 2)})",
                [_tal(r["pris_dkk_snit"], 3) for r in rapporter]),
        _raekke("Pris pr. 1.000 fakturaer (kr.)",
                [_tal(r["pris_dkk_snit"] and r["pris_dkk_snit"] * 1000, 0) for r in rapporter]),
        _raekke("Tid pr. faktura, gennemsnit (s)", [_tal(r["tid_s_snit"], 1) for r in rapporter]),
        _raekke("Tid pr. faktura, p95 (s)", [_tal(r["tid_s_p95"], 1) for r in rapporter]),
        _raekke("Sikkerhed, snit på helt korrekte fakturaer",
                [_tal(r["sikkerhed_snit_korrekte"], 2) for r in rapporter]),
        _raekke("Sikkerhed, snit på fakturaer med fejl",
                [_tal(r["sikkerhed_snit_forkerte"], 2) for r in rapporter]),
        _raekke("Fejlede API-kald", [str(r["fejlede_kald"]) for r in rapporter]),
        "",
        "Layout-rækkerne viser andelen af korrekte felter blandt alle felter i det layout.",
        "",
    ]

    if rapporter[0]["pr_kategori"]:
        linjer += ["### Nøjagtighed pr. fælde", "",
                   "Andel fakturaer med alle 7 felter korrekte.", "", *_hoved(rapporter)]
        for kategori, tal in rapporter[0]["pr_kategori"].items():
            linjer.append(_raekke(
                f"{kategori} ({tal['fakturaer']})",
                [f"{_pct(r['pr_kategori'][kategori]['andel_7_af_7'])} "
                 f"({round(r['pr_kategori'][kategori]['andel_7_af_7'] * tal['fakturaer'])}"
                 f"/{tal['fakturaer']})" for r in rapporter]))
        linjer.append("")

    linjer += ["### Fejl", ""]
    for r in rapporter:
        linjer += [f"**`{r['model']}`**", ""]
        if not r["fejl"]:
            linjer += ["Ingen fejl.", ""]
            continue
        linjer += ["| Faktura | Layout | Felt | Forventet | Fået |", "|---|---|---|---|---|"]
        for f in r["fejl"]:
            faaet = "*(mangler)*" if f["udfald"] == "mangler" else f"`{f['faaet']}`"
            linjer.append(f"| {f['faktura']} | {f['layout']} | {f['felt']} | "
                          f"`{f['forventet']}` | {faaet} |")
        linjer.append("")
    return linjer


def skriv_results_md(sektioner: list[tuple[str, str, list[dict]]], dato: str) -> str:
    """sektioner: (titel, beskrivelse, rapporter) for hvert test-sæt."""
    linjer = [
        "# Evals: nøjagtighed, pris og tid",
        "",
        "Udtræk af syntetiske danske og engelske fakturaer med Claude, sammenlignet felt for "
        f"felt med facit. Rapporten er lavet {dato}. Alle modeller bruger samme system-prompt.",
        "",
        "## Konklusion",
        "",
    ]
    for titel, _, rapporter in sektioner:
        linjer += konklusion(titel, rapporter)
    for titel, beskrivelse, rapporter in sektioner:
        linjer += sektion(titel, beskrivelse, rapporter)
    linjer += [
        "## Begrænsninger",
        "",
        "- **Standard-sættet** er for nemt: alle PDF'er, også de \"skannede\", har et tekstlag, "
        "og alle modeller rammer 100 %.",
        "- **Det svære sæt** er også syntetisk. Skanningerne er simuleret (rotation, sløring, "
        "støj, JPEG, lav DPI) og ikke lavet med en rigtig skanner, og fælderne er designet af os "
        "selv. Rigtige fakturaer kan fejle på andre måder.",
        "- Når alle modeller rammer 100 %, kan et sæt ikke skille dem ad på nøjagtighed - kun "
        "på pris og tid. Det kræver sværere eller rigtige fakturaer, fx dårlige "
        "mobilfotos, håndskrift, flere valutaer eller kreditnotaer.",
        "- Sættene er små. Med 20 fakturaer flytter én fejl andelen 5 procentpoint, og med 2-8 "
        "fakturaer pr. fælde er tallene pr. kategori kun pejlemærker.",
        "- Hver faktura er kørt én gang pr. model. Modellerne er ikke deterministiske, så en ny "
        "kørsel kan give lidt andre fejl.",
        "- Tider er målt fra én maskine og omfatter netværk.",
        "",
        "## Metode",
        "",
        "- Fakturaerne er lavet med `scripts/generate_invoices.py` (standard: seed 42, "
        "svær: `--svaer`, se `scripts/svaere_fakturaer.py`).",
        "- Leverandør sammenlignes uden forskel på store/små bogstaver og ekstra mellemrum. "
        "CVR og fakturanummer sammenlignes som tekst uden mellemrum, datoen præcist og beløb "
        "på øret.",
        "- Rådata ligger i `evals/cache/<sæt>/<model>/` og nøgletallene i "
        "`evals/results/<sæt>/`. Rapporten kan genskabes uden API-kald med "
        "`python -m evals.run_evals --set svaer --models ...`.",
        "",
    ]
    return "\n".join(linjer)
