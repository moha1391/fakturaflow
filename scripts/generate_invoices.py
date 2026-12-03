"""
Genererer testfakturaer (PDF) og en facitliste (JSON) til FakturaFlow.

Kør fra projektets rod:
    python scripts/generate_invoices.py            # 30 fakturaer
    python scripts/generate_invoices.py --antal 50
    python scripts/generate_invoices.py --fejl     # 6 fakturaer med bevidste fejl
    python scripts/generate_invoices.py --svaer    # 20 svære fakturaer (se svaere_fakturaer.py)

Output:
    data/invoices/faktura_001.pdf ...
    data/ground_truth/faktura_001.json ...

Fakturaerne er fiktive. Alle CVR-numre er gyldige efter modulus 11,
men tilhører ikke nødvendigvis rigtige virksomheder.
"""

import argparse
import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from faker import Faker
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ROD = Path(__file__).resolve().parent.parent
PDF_MAPPE = ROD / "data" / "invoices"
FACIT_MAPPE = ROD / "data" / "ground_truth"
FEJL_PDF_MAPPE = ROD / "data" / "invoices_fejl"
FEJL_FACIT_MAPPE = ROD / "data" / "ground_truth_fejl"

fake = Faker("da_DK")

MAANEDER = ["januar", "februar", "marts", "april", "maj", "juni", "juli",
            "august", "september", "oktober", "november", "december"]

VARER = [
    ("Konsulentbistand", "timer", 650, 1250),
    ("Rengøring af byggeplads", "timer", 320, 450),
    ("Kontorartikler", "stk", 25, 400),
    ("Licens, softwareabonnement", "mdr", 199, 2500),
    ("Transport og levering", "stk", 350, 1800),
    ("Serviceaftale", "mdr", 900, 4500),
    ("Montage", "timer", 450, 725),
    ("Kaffe og frugt", "stk", 85, 320),
    ("Leje af lift", "dage", 950, 2400),
    ("IT-support", "timer", 595, 995),
]

VARER_EN = [
    ("Consulting services", "hours", 650, 1250),
    ("Software licence", "months", 199, 2500),
    ("Cloud hosting", "months", 400, 3000),
    ("Data migration", "hours", 800, 1400),
]


# ---------- hjælpefunktioner ----------

def gyldigt_cvr() -> str:
    """Laver et 8-cifret CVR-nummer, der består modulus 11-kontrollen."""
    vaegte = [2, 7, 6, 5, 4, 3, 2, 1]
    while True:
        cifre = [random.randint(1, 9)] + [random.randint(0, 9) for _ in range(6)]
        rest = sum(c * v for c, v in zip(cifre, vaegte[:7])) % 11
        kontrol = (11 - rest) % 11
        if kontrol < 10:
            return "".join(map(str, cifre + [kontrol]))


def kr(beloeb: Decimal) -> Decimal:
    return beloeb.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def dansk_tal(beloeb: Decimal) -> str:
    """8000.5 -> '8.000,50'"""
    s = f"{beloeb:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def engelsk_tal(beloeb: Decimal) -> str:
    return f"{beloeb:,.2f}"


def dansk_dato(d: date, stil: int) -> str:
    if stil == 0:
        return d.strftime("%d-%m-%Y")
    if stil == 1:
        return d.strftime("%d.%m.%Y")
    return f"{d.day}. {MAANEDER[d.month - 1]} {d.year}"


def firma() -> dict:
    return {
        "navn": fake.company(),
        "adresse": fake.street_address(),
        "postby": f"{fake.postcode()} {fake.city()}",
        "cvr": gyldigt_cvr(),
        "tlf": fake.phone_number(),
        "email": fake.company_email(),
    }


def lav_linjer(engelsk: bool) -> list[dict]:
    katalog = VARER_EN if engelsk else VARER
    antal = random.choices([1, 2, 3, 4, 6], weights=[3, 3, 3, 2, 1])[0]
    linjer = []
    for navn, enhed, lav, hoej in random.sample(katalog, min(antal, len(katalog))):
        maengde = random.choice([1, 1, 2, 3, 5, 8, 10, 12, 20, 37.5])
        pris = Decimal(random.randint(lav, hoej))
        linjer.append({
            "tekst": navn,
            "maengde": Decimal(str(maengde)),
            "enhed": enhed,
            "pris": pris,
            "beloeb": kr(Decimal(str(maengde)) * pris),
        })
    return linjer


# ---------- layouts ----------

def tegn_klassisk(c, f, skannet=False):
    W, H = A4
    blaek = colors.Color(0.15, 0.15, 0.15) if skannet else colors.black

    if skannet:
        # Grålig baggrund, små pletter og en let skæv side
        c.setFillColor(colors.Color(0.95, 0.94, 0.91))
        c.rect(0, 0, W, H, stroke=0, fill=1)
        c.setFillColor(colors.Color(0.6, 0.6, 0.6))
        for _ in range(400):
            c.circle(random.uniform(0, W), random.uniform(0, H),
                     random.uniform(0.2, 0.9), stroke=0, fill=1)
        c.translate(W / 2, H / 2)
        c.rotate(random.choice([-1.8, -1.1, 0.9, 1.6]))
        c.translate(-W / 2, -H / 2)

    s, k = f["saelger"], f["kunde"]
    c.setFillColor(blaek)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(20 * mm, H - 25 * mm, s["navn"])
    c.setFont("Helvetica", 9)
    for i, linje in enumerate([s["adresse"], s["postby"], f"CVR-nr.: {s['cvr']}",
                               f"Tlf.: {s['tlf']}", s["email"]]):
        c.drawString(20 * mm, H - (32 + i * 4.5) * mm, linje)

    c.setFont("Helvetica-Bold", 22)
    c.drawRightString(W - 20 * mm, H - 25 * mm, "FAKTURA")
    c.setFont("Helvetica", 10)
    c.drawRightString(W - 20 * mm, H - 33 * mm, f"Fakturanr.: {f['nr']}")
    c.drawRightString(W - 20 * mm, H - 38 * mm, f"Fakturadato: {f['dato_tekst']}")
    c.drawRightString(W - 20 * mm, H - 43 * mm, f"Forfaldsdato: {f['forfald_tekst']}")

    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, H - 65 * mm, "Faktureres til:")
    c.setFont("Helvetica", 10)
    for i, linje in enumerate([k["navn"], k["adresse"], k["postby"], f"CVR: {k['cvr']}"]):
        c.drawString(20 * mm, H - (71 + i * 5) * mm, linje)

    y = H - 105 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Beskrivelse")
    c.drawRightString(120 * mm, y, "Antal")
    c.drawRightString(150 * mm, y, "Pris")
    c.drawRightString(W - 20 * mm, y, "Beløb")
    c.setStrokeColor(blaek)
    c.line(20 * mm, y - 2 * mm, W - 20 * mm, y - 2 * mm)

    c.setFont("Helvetica", 10)
    for ln in f["linjer"]:
        y -= 7 * mm
        c.drawString(20 * mm, y, ln["tekst"])
        c.drawRightString(120 * mm, y, f"{dansk_tal(ln['maengde']).rstrip('0').rstrip(',')} {ln['enhed']}")
        c.drawRightString(150 * mm, y, dansk_tal(ln["pris"]))
        c.drawRightString(W - 20 * mm, y, dansk_tal(ln["beloeb"]))

    y -= 6 * mm
    c.line(110 * mm, y, W - 20 * mm, y)
    # Fakturaer med rabat og gebyr har deres egne totallinjer (se svaere_fakturaer.py)
    totallinjer = f.get("totallinjer") or [("Subtotal ekskl. moms", f["netto"], False),
                                           (f"Moms {f['momssats']} %", f["moms"], False),
                                           ("I alt DKK", f["total"], True)]
    for label, vaerdi, fed in totallinjer:
        y -= 7 * mm
        c.setFont("Helvetica-Bold" if fed else "Helvetica", 11 if fed else 10)
        c.drawString(110 * mm, y, label)
        c.drawRightString(W - 20 * mm, y, dansk_tal(vaerdi))

    c.setFont("Helvetica", 8)
    c.drawString(20 * mm, 25 * mm, f"Betaling: Reg.nr. {random.randint(1000, 9999)} "
                                   f"Kontonr. {random.randint(1000000, 9999999)}. "
                                   f"Angiv fakturanr. ved betaling.")


def tegn_moderne(c, f):
    W, H = A4
    accent = random.choice([colors.HexColor("#1F4E79"), colors.HexColor("#2E7D32"),
                            colors.HexColor("#6A1B9A"), colors.HexColor("#C62828")])
    s, k = f["saelger"], f["kunde"]

    c.setFillColor(accent)
    c.rect(0, H - 40 * mm, W, 40 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, H - 22 * mm, s["navn"])
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, H - 30 * mm, f"{s['adresse']}, {s['postby']}  |  CVR {s['cvr']}")

    # Kunden står øverst til højre – sælgeren står i banneret
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, H - 55 * mm, "KUNDE")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, H - 61 * mm, k["navn"])
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, H - 66 * mm, k["adresse"])
    c.drawString(20 * mm, H - 71 * mm, k["postby"])

    bx = 120 * mm
    c.setStrokeColor(accent)
    c.roundRect(bx, H - 80 * mm, W - bx - 20 * mm, 30 * mm, 3 * mm, stroke=1, fill=0)
    c.setFont("Helvetica", 9)
    for i, (label, vaerdi) in enumerate([("Faktura", f["nr"]), ("Dato", f["dato_tekst"]),
                                         ("Betales senest", f["forfald_tekst"])]):
        c.drawString(bx + 4 * mm, H - (58 + i * 7) * mm, label)
        c.drawRightString(W - 24 * mm, H - (58 + i * 7) * mm, vaerdi)

    y = H - 100 * mm
    c.setFillColor(colors.Color(0.93, 0.93, 0.93))
    c.rect(20 * mm, y - 3 * mm, W - 40 * mm, 9 * mm, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(23 * mm, y, "VARE / YDELSE")
    c.drawRightString(W - 23 * mm, y, "BELØB")

    c.setFont("Helvetica", 10)
    for ln in f["linjer"]:
        y -= 9 * mm
        c.drawString(23 * mm, y, f"{ln['tekst']} ({dansk_tal(ln['maengde']).rstrip('0').rstrip(',')} × {dansk_tal(ln['pris'])})")
        c.drawRightString(W - 23 * mm, y, f"{dansk_tal(ln['beloeb'])} kr.")

    y -= 15 * mm
    c.setFont("Helvetica", 10)
    c.drawString(120 * mm, y, "Netto")
    c.drawRightString(W - 23 * mm, y, f"{dansk_tal(f['netto'])} kr.")
    y -= 6 * mm
    c.drawString(120 * mm, y, f"{f['momssats']}% moms")
    c.drawRightString(W - 23 * mm, y, f"{dansk_tal(f['moms'])} kr.")
    y -= 10 * mm
    c.setFillColor(accent)
    c.rect(118 * mm, y - 3 * mm, W - 138 * mm, 10 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(120 * mm, y, "At betale")
    c.drawRightString(W - 23 * mm, y, f"{dansk_tal(f['total'])} kr.")

    c.setFillColor(colors.grey)
    c.setFont("Helvetica", 8)
    c.drawCentredString(W / 2, 15 * mm, f"{s['navn']} · {s['email']} · {s['tlf']}")


def tegn_engelsk(c, f):
    W, H = A4
    s, k = f["saelger"], f["kunde"]

    c.setFont("Helvetica-Bold", 26)
    c.drawString(20 * mm, H - 28 * mm, "INVOICE")
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, H - 36 * mm, f"Invoice no. {f['nr']}")
    c.drawString(20 * mm, H - 41 * mm, f"Issue date: {f['dato'].strftime('%d/%m/%Y')}")
    c.drawString(20 * mm, H - 46 * mm, f"Due date: {f['forfald'].strftime('%d/%m/%Y')}")

    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(W - 20 * mm, H - 28 * mm, s["navn"])
    c.setFont("Helvetica", 9)
    for i, linje in enumerate([s["adresse"], f"{s['postby']}, Denmark",
                               f"Company reg. no. (CVR): {s['cvr']}",
                               f"VAT no.: DK{s['cvr']}"]):
        c.drawRightString(W - 20 * mm, H - (34 + i * 4.5) * mm, linje)

    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, H - 65 * mm, "Bill to")
    c.setFont("Helvetica", 10)
    for i, linje in enumerate([k["navn"], k["adresse"], k["postby"], f"VAT: DK{k['cvr']}"]):
        c.drawString(20 * mm, H - (71 + i * 5) * mm, linje)

    y = H - 105 * mm
    c.setFont("Helvetica-Bold", 10)
    for x, t in [(20, "Description"), (110, "Qty"), (140, "Unit price")]:
        c.drawString(x * mm, y, t)
    c.drawRightString(W - 20 * mm, y, "Amount (DKK)")
    c.line(20 * mm, y - 2 * mm, W - 20 * mm, y - 2 * mm)
    c.setFont("Helvetica", 10)
    for ln in f["linjer"]:
        y -= 7 * mm
        c.drawString(20 * mm, y, ln["tekst"])
        c.drawString(110 * mm, y, f"{ln['maengde'].normalize():f}")
        c.drawString(140 * mm, y, engelsk_tal(ln["pris"]))
        c.drawRightString(W - 20 * mm, y, engelsk_tal(ln["beloeb"]))

    y -= 12 * mm
    for label, vaerdi in [("Subtotal", f["netto"]), (f"VAT {f['momssats']}%", f["moms"]),
                          ("Total DKK", f["total"])]:
        c.setFont("Helvetica-Bold" if label.startswith("Total") else "Helvetica", 10)
        c.drawString(120 * mm, y, label)
        c.drawRightString(W - 20 * mm, y, engelsk_tal(vaerdi))
        y -= 6 * mm


# ---------- samling ----------

def lav_faktura(nr: int) -> tuple[dict, str]:
    layout = random.choices(["klassisk", "moderne", "engelsk", "skannet"],
                            weights=[10, 10, 4, 6])[0]
    engelsk = layout == "engelsk"
    dato = date(2026, 1, 1) + timedelta(days=random.randint(0, 330))
    forfald = dato + timedelta(days=random.choice([8, 14, 30]))
    datostil = random.randint(0, 2)

    linjer = lav_linjer(engelsk)
    netto = kr(sum((ln["beloeb"] for ln in linjer), Decimal("0")))
    moms = kr(netto * Decimal("0.25"))

    f = {
        "saelger": firma(),
        "kunde": firma(),
        "nr": random.choice([f"2026-{random.randint(100, 999)}",
                             str(random.randint(10000, 99999)),
                             f"INV-{random.randint(1000, 9999)}"]),
        "dato": dato,
        "forfald": forfald,
        "dato_tekst": dansk_dato(dato, datostil),
        "forfald_tekst": dansk_dato(forfald, datostil),
        "linjer": linjer,
        "netto": netto,
        "moms": moms,
        "momssats": 25,
        "total": netto + moms,
    }
    return f, layout


def facit(f: dict) -> dict:
    return {
        "leverandoer": f["saelger"]["navn"],
        "cvr": f["saelger"]["cvr"],
        "fakturanummer": f["nr"],
        "dato": f["dato"].isoformat(),
        "beloeb_ex_moms": float(f["netto"]),
        "moms": float(f["moms"]),
        "total": float(f["total"]),
    }


def gem_faktura(f: dict, layout: str, navn: str, pdf_mappe: Path, facit_mappe: Path,
                ekstra_facit: dict | None = None) -> None:
    c = canvas.Canvas(str(pdf_mappe / f"{navn}.pdf"), pagesize=A4)
    c.setTitle(navn)
    if layout == "moderne":
        tegn_moderne(c, f)
    elif layout == "engelsk":
        tegn_engelsk(c, f)
    else:
        tegn_klassisk(c, f, skannet=(layout == "skannet"))
    c.save()

    data = facit(f) | {"_layout": layout} | (ekstra_facit or {})
    (facit_mappe / f"{navn}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- fakturaer med bevidste fejl ----------

def ugyldigt_cvr() -> str:
    """Et gyldigt CVR med ændret kontrolciffer, så modulus 11-kontrollen fejler."""
    cvr = gyldigt_cvr()
    return cvr[:7] + str((int(cvr[7]) + 1) % 10)


def lav_fejl_fakturaer() -> list[tuple[str, dict, str, dict]]:
    """6 fakturaer: 1 korrekt original og 5 med hver sin bevidste fejl.

    Fakturaen med dato i fremtiden har en fast dato langt ude i fremtiden, så
    den altid fanges, uanset hvornår scriptet køres.
    """
    fakturaer = []

    def tilfoej(navn, f, layout, status, koder):
        fakturaer.append((navn, f, layout, {"forventet_status": status,
                                            "forventede_koder": koder}))

    # 1. Korrekt faktura, der senere bliver sendt igen som dublet
    original, layout = lav_faktura(1)
    tilfoej("fejl_01_original", original, layout, "godkendt", [])

    # 2. Sælgerens CVR består ikke modulus 11
    f, layout = lav_faktura(2)
    f["saelger"]["cvr"] = ugyldigt_cvr()
    tilfoej("fejl_02_ugyldigt_cvr", f, layout, "til_gennemsyn", ["CVR_UGYLDIG"])

    # 3. Totalen er 100 kr. for høj
    f, layout = lav_faktura(3)
    f["total"] += Decimal("100.00")
    tilfoej("fejl_03_total_passer_ikke", f, layout, "til_gennemsyn", ["SUM_PASSER_IKKE"])

    # 4. 20 % moms i stedet for 25 % (totalen passer med de 20 %)
    f, layout = lav_faktura(4)
    f["momssats"] = 20
    f["moms"] = kr(f["netto"] * Decimal("0.20"))
    f["total"] = f["netto"] + f["moms"]
    tilfoej("fejl_04_moms_20", f, layout, "til_gennemsyn", ["MOMS_IKKE_25"])

    # 5. Fakturadato langt ude i fremtiden
    f, layout = lav_faktura(5)
    f["dato"] = date(2099, 6, 15)
    f["forfald"] = f["dato"] + timedelta(days=14)
    f["dato_tekst"] = dansk_dato(f["dato"], 0)
    f["forfald_tekst"] = dansk_dato(f["forfald"], 0)
    tilfoej("fejl_05_dato_i_fremtiden", f, layout, "til_gennemsyn", ["DATO_I_FREMTIDEN"])

    # 6. Samme sælger og fakturanummer som nr. 1, men andre varelinjer
    f, layout = lav_faktura(6)
    f["saelger"] = original["saelger"]
    f["nr"] = original["nr"]
    tilfoej("fejl_06_dublet", f, layout, "til_gennemsyn", ["DUBLET"])

    return fakturaer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--antal", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42,
                        help="Samme seed giver de samme fakturaer hver gang")
    parser.add_argument("--fejl", action="store_true",
                        help="Lav i stedet 6 fakturaer med bevidste fejl i data/invoices_fejl/")
    parser.add_argument("--svaer", action="store_true",
                        help="Lav i stedet 20 svære fakturaer i data/invoices_svaer/")
    args = parser.parse_args()

    if args.svaer:
        import svaere_fakturaer  # ligger ved siden af dette script
        svaere_fakturaer.main(seed=args.seed + 2000)
        return

    # Fejl-sættet får sit eget seed, så det ikke bliver kopier af de normale fakturaer
    seed = args.seed + 1000 if args.fejl else args.seed
    random.seed(seed)
    Faker.seed(seed)

    if args.fejl:
        FEJL_PDF_MAPPE.mkdir(parents=True, exist_ok=True)
        FEJL_FACIT_MAPPE.mkdir(parents=True, exist_ok=True)
        fakturaer = lav_fejl_fakturaer()
        for navn, f, layout, ekstra in fakturaer:
            gem_faktura(f, layout, navn, FEJL_PDF_MAPPE, FEJL_FACIT_MAPPE, ekstra)
        print(f"Lavet {len(fakturaer)} fejl-fakturaer i {FEJL_PDF_MAPPE.relative_to(ROD)}")
        return

    PDF_MAPPE.mkdir(parents=True, exist_ok=True)
    FACIT_MAPPE.mkdir(parents=True, exist_ok=True)

    optaelling = {}
    for i in range(1, args.antal + 1):
        f, layout = lav_faktura(i)
        gem_faktura(f, layout, f"faktura_{i:03d}", PDF_MAPPE, FACIT_MAPPE)
        optaelling[layout] = optaelling.get(layout, 0) + 1

    print(f"Lavet {args.antal} fakturaer i {PDF_MAPPE.relative_to(ROD)}")
    print("Fordeling:", ", ".join(f"{k}: {v}" for k, v in sorted(optaelling.items())))


if __name__ == "__main__":
    main()
