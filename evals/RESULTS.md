# Evals: nøjagtighed, pris og tid

Udtræk af syntetiske danske og engelske fakturaer med Claude, sammenlignet felt for felt med facit. Rapporten er lavet 2026-12-03. Alle modeller bruger samme system-prompt.

## Konklusion

**Standard-sættet** (30 fakturaer)

- **Helt korrekte fakturaer:** `claude-opus-5-5` 30/30, `claude-sonnet-5-5` 30/30, `claude-haiku-5-5` 30/30 (uafgjort).
- **Billigst:** `claude-haiku-5-5` med 0,003 kr. pr. faktura. **Hurtigst:** `claude-haiku-5-5` med 2,2 s i snit.

**Det svære sæt** (20 fakturaer)

- **Helt korrekte fakturaer:** `claude-opus-5-5` 20/20, `claude-sonnet-5-5` 20/20, `claude-haiku-5-5` 20/20 (uafgjort).
- **Billigst:** `claude-haiku-5-5` med 0,004 kr. pr. faktura. **Hurtigst:** `claude-haiku-5-5` med 2,7 s i snit.
- **Fælder:** ingen af fælderne gav fejl hos nogen af modellerne.

## Standard-sættet

30 pænt opstillede fakturaer i fire layouts. Alle har et tekstlag.

### Sammenligning

|  | `claude-opus-5-5` | `claude-sonnet-5-5` | `claude-haiku-5-5` |
|---|---|---|---|
| **Fakturaer med 7/7 felter korrekte** | **100,0 %** (30/30) | **100,0 %** (30/30) | **100,0 %** (30/30) |
| Felt: leverandoer | 100,0 % | 100,0 % | 100,0 % |
| Felt: cvr | 100,0 % | 100,0 % | 100,0 % |
| Felt: fakturanummer | 100,0 % | 100,0 % | 100,0 % |
| Felt: dato | 100,0 % | 100,0 % | 100,0 % |
| Felt: beloeb_ex_moms | 100,0 % | 100,0 % | 100,0 % |
| Felt: moms | 100,0 % | 100,0 % | 100,0 % |
| Felt: total | 100,0 % | 100,0 % | 100,0 % |
| Layout: klassisk (12) | 100,0 % | 100,0 % | 100,0 % |
| Layout: moderne (10) | 100,0 % | 100,0 % | 100,0 % |
| Layout: engelsk (5) | 100,0 % | 100,0 % | 100,0 % |
| Layout: skannet (3) | 100,0 % | 100,0 % | 100,0 % |
| Pris pr. faktura (USD) | 0,0183 | 0,0090 | 0,0005 |
| Pris pr. faktura (kr., kurs 6,50) | 0,119 | 0,058 | 0,003 |
| Pris pr. 1.000 fakturaer (kr.) | 119 | 58 | 3 |
| Tid pr. faktura, gennemsnit (s) | 3,4 | 2,7 | 2,2 |
| Tid pr. faktura, p95 (s) | 4,0 | 3,4 | 2,7 |
| Sikkerhed, snit på helt korrekte fakturaer | 0,97 | 0,97 | 0,97 |
| Sikkerhed, snit på fakturaer med fejl | – | – | – |
| Fejlede API-kald | 0 | 0 | 0 |

Layout-rækkerne viser andelen af korrekte felter blandt alle felter i det layout.

### Fejl

**`claude-opus-5-5`**

Ingen fejl.

**`claude-sonnet-5-5`**

Ingen fejl.

**`claude-haiku-5-5`**

Ingen fejl.

## Det svære sæt

20 fakturaer med fælder: 8 skanninger uden tekstlag (rotation, sløring, støj, JPEG og 150-200 DPI i stigende grad), 4 hvor kunden står øverst og sælgeren småt, 3 med mange numre (bl.a. et telefonnummer, der ligner et CVR), 3 med rabat og gebyr, og 2 på to sider med totalerne kun på side 2.

### Sammenligning

|  | `claude-opus-5-5` | `claude-sonnet-5-5` | `claude-haiku-5-5` |
|---|---|---|---|
| **Fakturaer med 7/7 felter korrekte** | **100,0 %** (20/20) | **100,0 %** (20/20) | **100,0 %** (20/20) |
| Felt: leverandoer | 100,0 % | 100,0 % | 100,0 % |
| Felt: cvr | 100,0 % | 100,0 % | 100,0 % |
| Felt: fakturanummer | 100,0 % | 100,0 % | 100,0 % |
| Felt: dato | 100,0 % | 100,0 % | 100,0 % |
| Felt: beloeb_ex_moms | 100,0 % | 100,0 % | 100,0 % |
| Felt: moms | 100,0 % | 100,0 % | 100,0 % |
| Felt: total | 100,0 % | 100,0 % | 100,0 % |
| Layout: klassisk (3) | 100,0 % | 100,0 % | 100,0 % |
| Layout: moderne (3) | 100,0 % | 100,0 % | 100,0 % |
| Layout: engelsk (2) | 100,0 % | 100,0 % | 100,0 % |
| Layout: kundefaelde (4) | 100,0 % | 100,0 % | 100,0 % |
| Layout: mange_tal (3) | 100,0 % | 100,0 % | 100,0 % |
| Layout: rabat_gebyr (3) | 100,0 % | 100,0 % | 100,0 % |
| Layout: to_sider (2) | 100,0 % | 100,0 % | 100,0 % |
| Pris pr. faktura (USD) | 0,0202 | 0,0093 | 0,0006 |
| Pris pr. faktura (kr., kurs 6,50) | 0,131 | 0,061 | 0,004 |
| Pris pr. 1.000 fakturaer (kr.) | 131 | 61 | 4 |
| Tid pr. faktura, gennemsnit (s) | 3,8 | 2,7 | 2,7 |
| Tid pr. faktura, p95 (s) | 5,1 | 3,1 | 3,8 |
| Sikkerhed, snit på helt korrekte fakturaer | 0,96 | 0,96 | 0,96 |
| Sikkerhed, snit på fakturaer med fejl | – | – | – |
| Fejlede API-kald | 0 | 0 | 0 |

Layout-rækkerne viser andelen af korrekte felter blandt alle felter i det layout.

### Nøjagtighed pr. fælde

Andel fakturaer med alle 7 felter korrekte.

|  | `claude-opus-5-5` | `claude-sonnet-5-5` | `claude-haiku-5-5` |
|---|---|---|---|
| skanning (8) | 100,0 % (8/8) | 100,0 % (8/8) | 100,0 % (8/8) |
| kunde-fælde (4) | 100,0 % (4/4) | 100,0 % (4/4) | 100,0 % (4/4) |
| mange tal (3) | 100,0 % (3/3) | 100,0 % (3/3) | 100,0 % (3/3) |
| rabat/gebyr (3) | 100,0 % (3/3) | 100,0 % (3/3) | 100,0 % (3/3) |
| to sider (2) | 100,0 % (2/2) | 100,0 % (2/2) | 100,0 % (2/2) |

### Fejl

**`claude-opus-5-5`**

Ingen fejl.

**`claude-sonnet-5-5`**

Ingen fejl.

**`claude-haiku-5-5`**

Ingen fejl.

## Begrænsninger

- **Standard-sættet** er for nemt: alle PDF'er, også de "skannede", har et tekstlag, og alle modeller rammer 100 %.
- **Det svære sæt** er også syntetisk. Skanningerne er simuleret (rotation, sløring, støj, JPEG, lav DPI) og ikke lavet med en rigtig skanner, og fælderne er designet af os selv. Rigtige fakturaer kan fejle på andre måder.
- Når alle modeller rammer 100 %, kan et sæt ikke skille dem ad på nøjagtighed - kun på pris og tid. Det kræver sværere eller rigtige fakturaer, fx dårlige mobilfotos, håndskrift, flere valutaer eller kreditnotaer.
- Sættene er små. Med 20 fakturaer flytter én fejl andelen 5 procentpoint, og med 2-8 fakturaer pr. fælde er tallene pr. kategori kun pejlemærker.
- Hver faktura er kørt én gang pr. model. Modellerne er ikke deterministiske, så en ny kørsel kan give lidt andre fejl.
- Tider er målt fra én maskine og omfatter netværk.

## Metode

- Fakturaerne er lavet med `scripts/generate_invoices.py` (standard: seed 42, svær: `--svaer`, se `scripts/svaere_fakturaer.py`).
- Leverandør sammenlignes uden forskel på store/små bogstaver og ekstra mellemrum. CVR og fakturanummer sammenlignes som tekst uden mellemrum, datoen præcist og beløb på øret.
- Rådata ligger i `evals/cache/<sæt>/<model>/` og nøgletallene i `evals/results/<sæt>/`. Rapporten kan genskabes uden API-kald med `python -m evals.run_evals --set svaer --models ...`.
