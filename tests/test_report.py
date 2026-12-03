"""Tests af nøgletallene i rapporten. Kalder ikke Claude API'et."""

from evals.compare import sammenlign_faktura
from evals.report import FakturaEval, lav_rapport, p95

FACIT = {"leverandoer": "A ApS", "cvr": "43890832", "fakturanummer": "1", "dato": "2026-01-13",
         "beloeb_ex_moms": 100.0, "moms": 25.0, "total": 125.0}


def lav_eval(navn, layout, kategori=None, total=125.0, sikkerhed=0.9):
    facit = FACIT | {"_layout": layout}
    if kategori:
        facit["_svaerhed"] = {"kategori": kategori, "beskrivelse": "test"}
    faktura = {k: v for k, v in FACIT.items()} | {"total": total, "sikkerhed": sikkerhed}
    resultat = {"faktura": faktura, "pris_usd": 0.01, "varighed_s": 2.0}
    return FakturaEval(navn, facit, sammenlign_faktura(facit, faktura), resultat)


def test_p95_nearest_rank():
    assert p95(list(range(1, 21))) == 19
    assert p95([3.0]) == 3.0


def test_opdeling_efter_kategori_og_layout():
    rapport = lav_rapport("test", [
        lav_eval("a", "klassisk", "skanning"),
        lav_eval("b", "moderne", "skanning", total=999.0, sikkerhed=0.5),
        lav_eval("c", "kundefaelde", "kunde-fælde"),
    ])
    assert list(rapport["pr_kategori"]) == ["skanning", "kunde-fælde"]
    assert rapport["pr_kategori"]["skanning"]["andel_7_af_7"] == 0.5
    assert rapport["pr_kategori"]["kunde-fælde"]["andel_7_af_7"] == 1.0
    assert rapport["pr_layout"]["moderne"]["felt_noejagtighed"] == 6 / 7
    assert rapport["sikkerhed_snit_korrekte"] == 0.9
    assert rapport["sikkerhed_snit_forkerte"] == 0.5
    assert [(f["faktura"], f["felt"], f["kategori"]) for f in rapport["fejl"]] == [
        ("b", "total", "skanning")]


def test_standard_saet_har_ingen_kategorier():
    rapport = lav_rapport("test", [lav_eval("a", "klassisk")])
    assert rapport["pr_kategori"] == {}


def test_fejlet_kald_taeller_som_mangler():
    facit = FACIT | {"_layout": "klassisk"}
    rapport = lav_rapport("test", [FakturaEval("a", facit, sammenlign_faktura(facit, None), None)])
    assert rapport["fejlede_kald"] == 1
    assert rapport["pris_usd_snit"] is None
    assert {f["udfald"] for f in rapport["fejl"]} == {"mangler"}
