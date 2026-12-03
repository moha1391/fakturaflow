# Evals: nøjagtighed, pris og tid

Udtræk af 30 syntetiske danske og engelske fakturaer med Claude, sammenlignet felt for felt med facit. Kørt 2026-12-03 med samme system-prompt for alle modeller.

## Konklusion

- **Nøjagtighed:** uafgjort - alle modeller fik 30/30 fakturaer helt korrekte (alle 7 felter).
- **Billigst:** `claude-haiku-5-5` med 0,0005 USD (0,003 kr.) pr. faktura.
- **Hurtigst:** `claude-haiku-5-5` med 2,2 s i gennemsnit pr. faktura.

## Sammenligning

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
| Layout: klassisk (12 fakturaer) | 100,0 % | 100,0 % | 100,0 % |
| Layout: moderne (10 fakturaer) | 100,0 % | 100,0 % | 100,0 % |
| Layout: engelsk (5 fakturaer) | 100,0 % | 100,0 % | 100,0 % |
| Layout: skannet (3 fakturaer) | 100,0 % | 100,0 % | 100,0 % |
| Pris pr. faktura (USD) | 0,0183 | 0,0090 | 0,0005 |
| Pris pr. faktura (kr., kurs 6,50) | 0,119 | 0,058 | 0,003 |
| Pris pr. 1.000 fakturaer (kr.) | 119 | 58 | 3 |
| Tid pr. faktura, gennemsnit (s) | 3,4 | 2,7 | 2,2 |
| Tid pr. faktura, p95 (s) | 4,0 | 3,4 | 2,7 |
| Sikkerhed, snit på helt korrekte fakturaer | 0,97 | 0,97 | 0,97 |
| Sikkerhed, snit på fakturaer med fejl | – | – | – |
| Fejlede API-kald | 0 | 0 | 0 |

Feltnøjagtighed pr. layout er andelen af korrekte felter blandt alle felter i det layout.

## Fejl

### `claude-opus-5-5`

Ingen fejl.

### `claude-sonnet-5-5`

Ingen fejl.

### `claude-haiku-5-5`

Ingen fejl.

## Begrænsninger

- Fakturaerne er syntetiske og pænt opstillede. Alle PDF'er, også de "skannede", har et tekstlag, så de tester ikke rigtig OCR af billeder. Et sæt, hvor alle modeller rammer tæt på 100 %, er for nemt til at skille dem ad på nøjagtighed.
- 30 fakturaer er et lille sæt. Én fejl flytter andelen med 3,3 procentpoint.
- Tider er målt fra én maskine og omfatter netværk. De svinger fra kørsel til kørsel.

## Metode

- Fakturaerne er lavet med `scripts/generate_invoices.py` (seed 42) i fire layouts: klassisk, moderne, engelsk og "skannet" (skæv side med støj).
- Leverandør sammenlignes uden forskel på store/små bogstaver og ekstra mellemrum. CVR og fakturanummer sammenlignes som tekst uden mellemrum, datoen præcist og beløb på øret.
- Rådata ligger i `evals/cache/` og nøgletallene i `evals/results/`. Rapporten kan genskabes uden API-kald med `python -m evals.run_evals --models ... --yes`.
