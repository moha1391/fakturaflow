# fakturaflow
AI-pipeline der automatiserer behandling af danske fakturaer med LLM, validering, n8n og AI-agent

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
python -m fakturaflow.cli data/invoices/faktura_001.pdf
python -m fakturaflow.cli data/invoices          # en hel mappe
```

Resultatet gemmes som JSON i `data/output/` med samme navn som PDF'en. Ud over fakturafelterne indeholder filen den model, der faktisk svarede, tokens, prisen i USD og varigheden.

Modellen vælges med `--model` (fx `--model claude-sonnet-5-5`) eller miljøvariablen `ANTHROPIC_MODEL`. Standard er `claude-opus-5-5`. Priserne pr. million tokens ligger i `PRISER_USD_PR_MTOK` i [src/fakturaflow/extract.py](src/fakturaflow/extract.py). Mangler en model i tabellen, stopper programmet med en fejl i stedet for at regne prisen forkert.

Tests (kalder ikke API'et):

```bash
pytest
```
