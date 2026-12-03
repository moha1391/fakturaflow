"""Udtræk af fakturadata fra en PDF med Claude API.

Flow:
1. PDF'en sendes som base64-dokument sammen med en dansk system-prompt.
2. Claude skal svare ved at kalde værktøjet "gem_faktura", hvis JSON-skema
   kommer fra Pydantic-modellen Faktura (strict, så argumenterne følger skemaet).
3. Svaret valideres med Pydantic. Fejler valideringen, sendes fejlen tilbage
   til Claude, som får ét forsøg mere.
"""

import base64
import logging
import os
import time
from decimal import Decimal
from functools import cache
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from fakturaflow.schema import Faktura, tool_schema

log = logging.getLogger(__name__)

STANDARD_MODEL = "claude-opus-5-5"

# USD pr. million tokens: (input, output). Kilde: Anthropics prisside.
# Indeholder også de modeller, en eventuel fallback kan ende på.
PRISER_USD_PR_MTOK = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

VAERKTOEJ = "gem_faktura"

SYSTEM_PROMPT = f"""Du udtrækker data fra danske og engelske fakturaer.

Læs den vedlagte faktura, og kald værktøjet {VAERKTOEJ} præcis én gang med felterne udfyldt. Svar ikke med almindelig tekst.

Regler:
- leverandoer er SÆLGEREN, altså virksomheden der har udstedt fakturaen og skal have pengene. Det er ikke kunden ("Faktureres til", "Kunde", "Bill to"), selvom kunden også har et CVR-nummer.
- cvr er sælgerens CVR-nummer som præcis 8 cifre uden "DK", mellemrum eller andre tegn.
- dato er fakturadatoen (ikke forfaldsdatoen) i ISO-format ÅÅÅÅ-MM-DD.
- beloeb_ex_moms, moms og total er tal med punktum som decimaltegn og uden tusindtalsseparator, uanset om fakturaen bruger dansk (1.234,50) eller engelsk (1,234.50) format.
- sikkerhed er din egen vurdering fra 0 til 1 af, hvor sikker du er på, at alle felter er korrekte.
"""


class ExtractionError(Exception):
    """Claude gav ikke et gyldigt svar, heller ikke efter et nyt forsøg."""


class ExtractionResult(BaseModel):
    fil: str
    faktura: Faktura
    model: str
    input_tokens: int
    output_tokens: int
    pris_usd: float
    varighed_s: float


@cache
def _client() -> anthropic.Anthropic:
    load_dotenv()  # læser ANTHROPIC_API_KEY (og evt. ANTHROPIC_MODEL) fra .env
    # SDK'et prøver selv igen med exponential backoff ved rate limits (429),
    # serverfejl (5xx) og netværksfejl. max_retries=2 giver højst 3 forsøg.
    return anthropic.Anthropic(max_retries=2)


def beregn_pris(model: str, input_tokens: int, output_tokens: int) -> float:
    if model not in PRISER_USD_PR_MTOK:
        log.warning("Ingen pris for model %s - prisen sættes til 0", model)
        return 0.0
    pris_input, pris_output = PRISER_USD_PR_MTOK[model]
    pris = (Decimal(input_tokens) * Decimal(str(pris_input))
            + Decimal(output_tokens) * Decimal(str(pris_output))) / 1_000_000
    return float(round(pris, 6))


def extract_invoice(pdf_path: str | Path) -> ExtractionResult:
    pdf_path = Path(pdf_path)
    model = os.getenv("ANTHROPIC_MODEL", STANDARD_MODEL)
    start = time.perf_counter()

    pdf_b64 = base64.standard_b64encode(pdf_path.read_bytes()).decode("ascii")
    messages = [{
        "role": "user",
        "content": [
            {"type": "document",
             "source": {"type": "base64", "media_type": "application/pdf", "data": pdf_b64}},
            {"type": "text", "text": f"Udtræk fakturaens data med {VAERKTOEJ}."},
        ],
    }]
    tool = {
        "name": VAERKTOEJ,
        "description": "Gemmer de udtrukne fakturadata.",
        "input_schema": tool_schema(),
        "strict": True,  # garanterer, at argumenterne følger skemaet
    }

    input_tokens = output_tokens = 0
    for forsoeg in (1, 2):
        # tool_choice "auto": de nyeste modeller (bl.a. claude-opus-5-5) afviser
        # et tvunget værktøjskald, så system-prompten beder om kaldet i stedet.
        svar = _client().beta.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=[tool],
            tool_choice={"type": "auto"},
            output_config={"effort": "medium"},
            # Afviser modellen af sikkerhedshensyn, prøver API'et selv en anden model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=messages,
        )
        input_tokens += svar.usage.input_tokens
        output_tokens += svar.usage.output_tokens
        model = svar.model  # den model, der faktisk svarede

        if svar.stop_reason == "refusal":
            raise ExtractionError(f"{pdf_path.name}: modellen afviste opgaven")

        kald = next((b for b in svar.content
                     if b.type == "tool_use" and b.name == VAERKTOEJ), None)
        if kald is None:
            fejl = f"Du kaldte ikke værktøjet {VAERKTOEJ}."
            feedback = [{"type": "text", "text": f"{fejl} Kald det nu med fakturaens data."}]
        else:
            try:
                faktura = Faktura.model_validate(kald.input)
                break
            except ValidationError as e:
                fejl = str(e)
                feedback = [{"type": "tool_result", "tool_use_id": kald.id, "is_error": True,
                             "content": f"Valideringsfejl - ret felterne og kald igen:\n{fejl}"}]

        log.warning("%s: ugyldigt svar i forsøg %d: %s", pdf_path.name, forsoeg, fejl)
        if forsoeg == 2:
            raise ExtractionError(f"{pdf_path.name}: ugyldigt svar efter 2 forsøg: {fejl}")
        messages += [{"role": "assistant", "content": svar.content},
                     {"role": "user", "content": feedback}]

    resultat = ExtractionResult(
        fil=pdf_path.name,
        faktura=faktura,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        pris_usd=beregn_pris(model, input_tokens, output_tokens),
        varighed_s=round(time.perf_counter() - start, 2),
    )
    log.info("%s: %d input + %d output tokens, $%.4f, %.1f s",
             resultat.fil, input_tokens, output_tokens, resultat.pris_usd, resultat.varighed_s)
    return resultat
