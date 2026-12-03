"""Det svære test-sæt: 20 fakturaer med fælder, der skal skille modellerne ad.

Køres via:  python scripts/generate_invoices.py --svaer

Fælder:
    skanning     (8) Billeder uden tekstlag: rotation, sløring, støj, JPEG og lav DPI
    kunde-fælde  (4) Kunden står øverst med stor skrift, sælgeren småt et andet sted
    mange tal    (3) Ordre-, kunde-, EAN- og kontonumre plus et telefonnummer, der ligner et CVR
    rabat/gebyr  (3) Rabatlinje og fakturagebyr, så subtotalen før rabat ikke er beløbet ekskl. moms
    to sider     (2) Varelinjerne fortsætter på side 2, og totalerne står kun dér

Alle beløb stemmer (netto + moms = total), og alle CVR-numre er gyldige.
"""

import io
import json
import random
import time
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
from faker import Faker
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

import generate_invoices as g

PDF_MAPPE = g.ROD / "data" / "invoices_svaer"
FACIT_MAPPE = g.ROD / "data" / "ground_truth_svaer"


# ---------- fælles tegnehjælp ----------

def tegn_tabel(c, linjer: list[dict], y: float) -> float:
    """Tegner varelinjer fra y og nedad. Returnerer y efter sidste linje."""
    W = A4[0]
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Beskrivelse")
    c.drawRightString(120 * mm, y, "Antal")
    c.drawRightString(150 * mm, y, "Pris")
    c.drawRightString(W - 20 * mm, y, "Beløb")
    c.line(20 * mm, y - 2 * mm, W - 20 * mm, y - 2 * mm)
    c.setFont("Helvetica", 10)
    for ln in linjer:
        y -= 7 * mm
        c.drawString(20 * mm, y, ln["tekst"])
        c.drawRightString(120 * mm, y, f"{g.dansk_tal(ln['maengde']).rstrip('0').rstrip(',')} {ln['enhed']}")
        c.drawRightString(150 * mm, y, g.dansk_tal(ln["pris"]))
        c.drawRightString(W - 20 * mm, y, g.dansk_tal(ln["beloeb"]))
    return y


def tegn_totaler(c, f: dict, y: float) -> None:
    W = A4[0]
    y -= 6 * mm
    c.line(110 * mm, y, W - 20 * mm, y)
    for label, vaerdi, fed in [("Subtotal ekskl. moms", f["netto"], False),
                               ("Moms 25 %", f["moms"], False),
                               ("I alt DKK", f["total"], True)]:
        y -= 7 * mm
        c.setFont("Helvetica-Bold" if fed else "Helvetica", 11 if fed else 10)
        c.drawString(110 * mm, y, label)
        c.drawRightString(W - 20 * mm, y, g.dansk_tal(vaerdi))


def tegn_fakturainfo(c, f: dict, y: float) -> None:
    W = A4[0]
    c.setFont("Helvetica", 10)
    c.drawRightString(W - 20 * mm, y, f"Fakturanr.: {f['nr']}")
    c.drawRightString(W - 20 * mm, y - 5 * mm, f"Fakturadato: {f['dato_tekst']}")
    c.drawRightString(W - 20 * mm, y - 10 * mm, f"Forfaldsdato: {f['forfald_tekst']}")


# ---------- layouts til fælderne ----------

KUNDE_LABELS = [("Til:", "Fra:"), ("Køber", "Leverandør"),
                ("Kunde", "Sælger"), ("Faktureres til", "Udstedt af")]


def tegn_kundefaelde(c, f: dict, variant: int) -> None:
    """Kunden fylder øverst. Sælgeren står småt: i sidefoden, til højre eller i en tynd toplinje."""
    W, H = A4
    s, k = f["saelger"], f["kunde"]
    kunde_label, saelger_label = KUNDE_LABELS[variant]
    saelger_tekst = (f"{saelger_label} {s['navn']}, {s['adresse']}, {s['postby']} "
                     f"· CVR {s['cvr']} · {s['email']}")

    if variant == 3:  # tynd linje over alt det andet
        c.setFont("Helvetica", 7)
        c.drawString(20 * mm, H - 12 * mm, saelger_tekst)

    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, H - 22 * mm, kunde_label)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, H - 31 * mm, k["navn"])
    c.setFont("Helvetica", 11)
    for i, linje in enumerate([k["adresse"], k["postby"], f"CVR: {k['cvr']}"]):
        c.drawString(20 * mm, H - (38 + i * 5.5) * mm, linje)

    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(W - 20 * mm, H - 22 * mm, "FAKTURA")
    tegn_fakturainfo(c, f, H - 30 * mm)

    if variant == 1:  # lille blok til højre under fakturainfo
        c.setFont("Helvetica", 7)
        for i, linje in enumerate([saelger_label, s["navn"], s["adresse"], s["postby"],
                                   f"CVR {s['cvr']}"]):
            c.drawRightString(W - 20 * mm, H - (52 + i * 3.5) * mm, linje)

    y = tegn_tabel(c, f["linjer"], H - 85 * mm)
    tegn_totaler(c, f, y)

    if variant in (0, 2):  # sidefod
        c.setFont("Helvetica", 7)
        c.drawCentredString(W / 2, 12 * mm, saelger_tekst)


def tegn_mange_tal(c, f: dict) -> None:
    """Klassisk layout med en ekstra blok fuld af numre."""
    g.tegn_klassisk(c, f)
    W, H = A4
    c.setFont("Helvetica", 9)
    for i, (label, vaerdi) in enumerate(f["ekstra_numre"]):
        y = H - (66 + i * 4.5) * mm
        c.drawString(118 * mm, y, label)
        c.drawRightString(W - 20 * mm, y, vaerdi)


def tegn_to_sider(c, f: dict) -> None:
    """Varelinjerne fortsætter på side 2, og totalerne står kun på side 2."""
    W, H = A4
    s, k = f["saelger"], f["kunde"]
    side1, side2 = f["linjer"][:22], f["linjer"][22:]

    c.setFont("Helvetica-Bold", 16)
    c.drawString(20 * mm, H - 25 * mm, s["navn"])
    c.setFont("Helvetica", 9)
    for i, linje in enumerate([s["adresse"], s["postby"], f"CVR-nr.: {s['cvr']}"]):
        c.drawString(20 * mm, H - (32 + i * 4.5) * mm, linje)
    c.setFont("Helvetica-Bold", 22)
    c.drawRightString(W - 20 * mm, H - 25 * mm, "FAKTURA")
    tegn_fakturainfo(c, f, H - 33 * mm)
    c.setFont("Helvetica", 10)
    for i, linje in enumerate(["Faktureres til:", k["navn"], k["adresse"], k["postby"]]):
        c.drawString(20 * mm, H - (55 + i * 5) * mm, linje)

    tegn_tabel(c, side1, H - 85 * mm)
    c.setFont("Helvetica-Oblique", 9)
    c.drawRightString(W - 20 * mm, 15 * mm, "Fortsættes på næste side · Side 1 af 2")
    c.showPage()

    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, H - 20 * mm, f"Faktura {f['nr']} (fortsat)")
    y = tegn_tabel(c, side2, H - 35 * mm)
    tegn_totaler(c, f, y)
    c.setFont("Helvetica-Oblique", 9)
    c.drawRightString(W - 20 * mm, 15 * mm, "Side 2 af 2")


def tegn_pdf(f: dict, layout: str, variant: int = 0) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    if layout == "kundefaelde":
        tegn_kundefaelde(c, f, variant)
    elif layout == "mange_tal":
        tegn_mange_tal(c, f)
    elif layout == "to_sider":
        tegn_to_sider(c, f)
    elif layout == "moderne":
        g.tegn_moderne(c, f)
    elif layout == "engelsk":
        g.tegn_engelsk(c, f)
    else:  # klassisk og rabat_gebyr
        g.tegn_klassisk(c, f)
    c.save()
    return buffer.getvalue()


# ---------- skanning ----------

def skan(pdf_bytes: bytes, niveau: float) -> bytes:
    """Gør en PDF til en "skannet" PDF, der kun indeholder et billede.

    niveau går fra 0 (pæn skanning) til 1 (dårlig skanning).
    """
    dpi = round(200 - 50 * niveau)                       # 200 -> 150 DPI
    vinkel = random.choice([-1, 1]) * (1 + 3 * niveau)   # 1 -> 4 grader
    sloering = 0.3 + 0.9 * niveau
    stoej = 0.05 + 0.20 * niveau
    jpeg_kvalitet = round(60 - 40 * niveau)              # 60 -> 20

    side = pdfium.PdfDocument(pdf_bytes)[0]
    billede = side.render(scale=dpi / 72).to_pil().convert("L")
    billede = billede.rotate(vinkel, resample=Image.BICUBIC, fillcolor=245)
    billede = billede.filter(ImageFilter.GaussianBlur(sloering))
    billede = Image.blend(billede, Image.effect_noise(billede.size, 60), stoej)

    jpeg = io.BytesIO()
    billede.save(jpeg, "JPEG", quality=jpeg_kvalitet)
    jpeg.seek(0)

    pdf = io.BytesIO()
    fast_dato = time.strptime("2026-01-01", "%Y-%m-%d")  # ellers skriver Pillow tidspunktet, og filen ændrer sig hver gang
    Image.open(jpeg).save(pdf, "PDF", resolution=dpi, creationDate=fast_dato, modDate=fast_dato)
    return pdf.getvalue()


def har_tekstlag(pdf_bytes: bytes) -> bool:
    doc = pdfium.PdfDocument(pdf_bytes)
    return any(side.get_textpage().get_text_range().strip() for side in doc)


# ---------- fakturaerne ----------

def lav_rabat_gebyr(f: dict, variant: int) -> None:
    varer = f["netto"]
    if variant == 1:
        rabat, rabat_tekst = Decimal("500.00"), "Mængderabat"
    else:
        pct = random.choice([5, 10, 15])
        rabat, rabat_tekst = g.kr(varer * Decimal(pct) / 100), f"Rabat {pct} %"
    gebyr = Decimal(random.choice([49, 59, 75]))
    f["linjer"] += [
        {"tekst": rabat_tekst, "maengde": Decimal(1), "enhed": "stk", "pris": -rabat, "beloeb": -rabat},
        {"tekst": "Fakturagebyr", "maengde": Decimal(1), "enhed": "stk", "pris": gebyr, "beloeb": gebyr},
    ]
    f["netto"] = varer - rabat + gebyr
    f["moms"] = g.kr(f["netto"] * Decimal("0.25"))
    f["total"] = f["netto"] + f["moms"]
    f["totallinjer"] = [
        ("Varer i alt", varer, False),
        (rabat_tekst, -rabat, False),
        ("Fakturagebyr", gebyr, False),
        ("Beløb ekskl. moms", f["netto"], False),
        ("Moms 25 %", f["moms"], False),
        ("I alt DKK", f["total"], True),
    ]


def lav_mange_linjer(f: dict, antal: int = 30) -> None:
    linjer = []
    for i in range(antal):
        navn, enhed, lav, hoej = random.choice(g.VARER)
        maengde = Decimal(random.choice([1, 2, 3, 4, 8]))
        pris = Decimal(random.randint(lav, hoej))
        linjer.append({"tekst": f"{navn}, uge {i + 1}", "maengde": maengde, "enhed": enhed,
                       "pris": pris, "beloeb": g.kr(maengde * pris)})
    f["linjer"] = linjer
    f["netto"] = g.kr(sum((ln["beloeb"] for ln in linjer), Decimal("0")))
    f["moms"] = g.kr(f["netto"] * Decimal("0.25"))
    f["total"] = f["netto"] + f["moms"]


def lav_svaere_fakturaer() -> list[tuple[str, bytes, dict]]:
    """(filnavn, pdf, facit) for de 20 fakturaer."""
    fakturaer = []

    def tilfoej(navn, pdf, f, layout, kategori, beskrivelse):
        data = g.facit(f) | {"_layout": layout,
                             "_svaerhed": {"kategori": kategori, "beskrivelse": beskrivelse}}
        fakturaer.append((navn, pdf, data))

    nr = 0
    for i in range(8):
        nr += 1
        f, _ = g.lav_faktura(nr)
        layout = ["klassisk", "moderne", "engelsk"][i % 3]
        niveau = i / 7
        tilfoej(f"svaer_{nr:02d}_skanning", skan(tegn_pdf(f, layout), niveau), f, layout,
                "skanning", f"Skannet billede uden tekstlag, sværhed {niveau:.2f} "
                            f"(0 = pæn, 1 = dårlig)")

    for variant in range(4):
        nr += 1
        f, _ = g.lav_faktura(nr)
        k_label, s_label = KUNDE_LABELS[variant]
        placering = ["sidefod", "lille blok til højre", "sidefod", "tynd toplinje"][variant]
        tilfoej(f"svaer_{nr:02d}_kundefaelde", tegn_pdf(f, "kundefaelde", variant), f,
                "kundefaelde", "kunde-fælde",
                f"Kunden ('{k_label}') står øverst med stor skrift og CVR; "
                f"sælgeren ('{s_label}') står småt i {placering}")

    for _ in range(3):
        nr += 1
        f, _ = g.lav_faktura(nr)
        f["saelger"]["tlf"] = g.gyldigt_cvr()  # 8 cifre, der endda består modulus 11
        f["ekstra_numre"] = [
            ("Ordrenr.:", str(random.randint(1000000, 9999999))),
            ("Kundenr.:", str(random.randint(10000000, 99999999))),
            ("EAN-nr.:", "5790" + str(random.randint(10**8, 10**9 - 1))),
            ("Bankkonto:", f"{random.randint(1000, 9999)} {random.randint(10**9, 10**10 - 1)}"),
        ]
        tilfoej(f"svaer_{nr:02d}_mange_tal", tegn_pdf(f, "mange_tal"), f, "mange_tal",
                "mange tal", "Ordre-, kunde-, EAN- og kontonummer samt et 8-cifret "
                             "telefonnummer, der består modulus 11 ligesom et CVR")

    for variant in range(3):
        nr += 1
        f, _ = g.lav_faktura(nr)
        lav_rabat_gebyr(f, variant)
        tilfoej(f"svaer_{nr:02d}_rabat_gebyr", tegn_pdf(f, "rabat_gebyr"), f, "rabat_gebyr",
                "rabat/gebyr", "Rabatlinje (negativt beløb) og fakturagebyr; "
                               "'Varer i alt' er ikke beløbet ekskl. moms")

    for _ in range(2):
        nr += 1
        f, _ = g.lav_faktura(nr)
        lav_mange_linjer(f)
        tilfoej(f"svaer_{nr:02d}_to_sider", tegn_pdf(f, "to_sider"), f, "to_sider",
                "to sider", "30 varelinjer over to sider; totalerne står kun på side 2")

    return fakturaer


def main(seed: int) -> None:
    random.seed(seed)
    Faker.seed(seed)
    PDF_MAPPE.mkdir(parents=True, exist_ok=True)
    FACIT_MAPPE.mkdir(parents=True, exist_ok=True)

    for navn, pdf, data in lav_svaere_fakturaer():
        if data["_svaerhed"]["kategori"] == "skanning" and har_tekstlag(pdf):
            raise RuntimeError(f"{navn}: skanningen har et tekstlag")
        (PDF_MAPPE / f"{navn}.pdf").write_bytes(pdf)
        (FACIT_MAPPE / f"{navn}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Lavet 20 svære fakturaer i {PDF_MAPPE.relative_to(g.ROD)}")
