# fakturaflow
AI-pipeline der automatiserer behandling af danske fakturaer med LLM, validering, n8n og AI-agent

## Resultater

- Claude Opus 5.5, Sonnet 5.5 og Haiku 5.5 udtrak alle 7 felter korrekt på **50/50 fakturaer**: 30 pæne og 20 svære med fælder (skanninger uden tekstlag, kunden øverst, mange tal, rabat/gebyr og to sider).
- Prisen pr. 1.000 fakturaer er ca. **130 kr.** med Opus, **60 kr.** med Sonnet og **4 kr.** med Haiku. Haiku er også hurtigst.
- Selv det svære sæt kan altså ikke skille modellerne ad på nøjagtighed. Modellernes egen sikkerhed falder dog på de dårligste skanninger (0,85-0,90 mod 0,97).
- Alle tal, fejllister og begrænsninger: [evals/RESULTS.md](evals/RESULTS.md)

## Sådan kører du udtrækket

Kræver Python 3.11+ og en API-nøgle fra Anthropic.

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt   # installerer også selve pakken (src/fakturaflow)

cp .env.example .env              # og indsæt ANTHROPIC_API_KEY i .env
```

Lav testfakturaer (PDF + facit) og kør udtrækket:

```bash
python scripts/generate_invoices.py              # data/invoices + data/ground_truth
python -m fakturaflow.cli extract data/invoices/faktura_001.pdf
python -m fakturaflow.cli extract data/invoices  # en hel mappe
```

Resultatet gemmes som JSON i `data/output/` med samme navn som PDF'en. Ud over fakturafelterne indeholder filen den model, der faktisk svarede, tokens, prisen i USD og varigheden.

Modellen vælges med `--model` (fx `--model claude-sonnet-5-5`) eller miljøvariablen `ANTHROPIC_MODEL`. Standard er `claude-opus-5-5`. Priserne pr. million tokens ligger i `PRISER_USD_PR_MTOK` i [src/fakturaflow/extract.py](src/fakturaflow/extract.py). Mangler en model i tabellen, stopper programmet med en fejl i stedet for at regne prisen forkert.

## Validering og database

`process` gør hele forløbet: udtræk med Claude, validering med faste regler og lagring i databasen.

```bash
python scripts/generate_invoices.py --fejl       # 6 fakturaer med bevidste fejl i data/invoices_fejl
python -m fakturaflow.cli process data/invoices_fejl
python -m fakturaflow.cli status                 # tabel over fakturaerne i databasen
```

Hver faktura får status `godkendt` eller `til_gennemsyn`. Finder reglerne mindst én fejl eller advarsel, bliver status `til_gennemsyn`, og fundene gemmes med en dansk begrundelse.

| Kode | Alvorlighed | Regel |
|---|---|---|
| `CVR_UGYLDIG` | fejl | CVR-nummeret består ikke modulus 11-kontrollen (vægte 2, 7, 6, 5, 4, 3, 2, 1) |
| `SUM_PASSER_IKKE` | fejl | Beløb ekskl. moms + moms ≠ total (tolerance 0,01 kr.) |
| `MOMS_IKKE_25` | advarsel | Momsen afviger fra 25 % af beløbet ekskl. moms (tolerance 0,01 kr.). Kun en advarsel, fordi der findes momsfrie fakturaer |
| `DATO_I_FREMTIDEN` | fejl | Fakturadatoen ligger efter i dag |
| `DATO_GAMMEL` | advarsel | Fakturadatoen er mere end 2 år gammel |
| `DUBLET` | fejl | Samme CVR og fakturanummer findes allerede i databasen |
| `LAV_SIKKERHED` | advarsel | Modellens egen sikkerhed er under tærsklen (standard 0,85, kan ændres med `SIKKERHED_TAERSKEL`) |

Reglerne er rene funktioner i [src/fakturaflow/validate.py](src/fakturaflow/validate.py), så de kan testes hver for sig.

Databasen er som standard SQLite i `data/fakturaflow.db` og oprettes automatisk. Brug `DATABASE_URL` i `.env` for en anden database. En dublet gemmes med en reference (`dublet_af_id`) til originalen. Kombinationen af CVR og fakturanummer er unik for originaler, så databasen kan aldrig indeholde to originaler af samme faktura.

Tests (kalder ikke API'et):

```bash
pytest
```

## Evals

```bash
python scripts/generate_invoices.py --svaer      # 20 svære fakturaer i data/invoices_svaer
python -m evals.run_evals --set svaer --models claude-opus-5-5,claude-sonnet-5-5,claude-haiku-5-5
```

Kører udtrækket på alle fakturaer i et test-sæt (`--set standard` eller `--set svaer`) og sammenligner med facit. Før kørslen vises et prisoverslag, som skal bekræftes (`--yes` springer over). Resultaterne caches i `evals/cache/<sæt>/<model>/`, så kun manglende fakturaer koster penge (`--no-cache` kører alt igen). Rapporten skrives til [evals/RESULTS.md](evals/RESULTS.md).
