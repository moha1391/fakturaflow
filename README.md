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

Resultatet gemmes som JSON i `data/output/` med samme navn som PDF'en. Ud over fakturafelterne indeholder filen den brugte model, tokens, prisen i USD og varigheden. Modellen kan ændres med miljøvariablen `ANTHROPIC_MODEL`, og priserne pr. million tokens ligger i `PRISER_USD_PR_MTOK` i [src/fakturaflow/extract.py](src/fakturaflow/extract.py).

Tests (kalder ikke API'et):

```bash
pytest
```
