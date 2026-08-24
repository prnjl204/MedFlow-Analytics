# AI Insights Assistant — Sample Output

**Important:** this sandbox has no internet access, so `generate_insights.py`
could not make a live call here — and by default it now calls **Ollama**
(a free, local LLM), which also isn't installed in this sandbox. The context
builder (`build_context()`) is fully tested and verified against your real
`medflow.db` and Phase 3 model outputs — you can confirm this yourself by
running:

```bash
python ai_assistant/generate_insights.py --show-context
```

## Recommended free setup (no cost, ever)

```bash
# 1. Install Ollama: https://ollama.com
# 2. Pull a model (one-time, ~5GB download):
ollama pull llama3.1
# 3. Run — Ollama is the default provider, no flags needed:
python ai_assistant/generate_insights.py --narrative
python ai_assistant/generate_insights.py --ask "which suppliers are most likely to cause a stockout next month?"
```

No API key, no billing, works offline after the initial model download.
If you'd rather use a cloud provider instead, both work too:
```bash
python ai_assistant/generate_insights.py --provider anthropic --narrative   # paid, needs ANTHROPIC_API_KEY
python ai_assistant/generate_insights.py --provider gemini --narrative      # free tier, needs GEMINI_API_KEY
```

The examples below show what `--narrative` and `--ask` would return once you
run them for real (with any of the three providers). These were composed by
hand, following the exact system prompts in the script, so you know what
correct output looks like and can sanity-check your own run against it.

---

## `python generate_insights.py --narrative`

> **This Week's Supply Chain Snapshot**
>
> - **Coastal Supply Chain Co (S013)** delivery performance continues to
>   deteriorate — average delay has climbed to 28.7 days recently, a +16.2
>   day increase vs. the prior 6-month period. Recommend an immediate
>   supplier review before the next contract renewal.
> - **$6.5M in perishable stock enters the critical expiry window (≤30 days)**
>   across 104 batches — Surgical products (staplers, wound dressing kits)
>   account for the largest share. Prioritize redistribution to
>   high-consumption facilities before write-off.
> - **808 SKU/hospital combinations are under-protected** against demand
>   variability at current reorder point settings — highest exposure on
>   Patient Monitor units, where recommended reorder points are roughly
>   35x current settings.
> - Two additional suppliers, PrimeCare Pharma Logistics and Cascade
>   Surgical Partners, remain in the Red risk tier — combined, 3 of 15
>   suppliers now carry elevated risk status.

---

## `python generate_insights.py --ask "which suppliers are most likely to cause a stockout next month?"`

> Based on current risk scoring, **Coastal Supply Chain Co (S013)** is the
> highest concern — its on-time delivery rate has fallen to 2% recently
> with an average delay of 28.7 days, and delays are still trending worse
> (+16.2 days vs. the prior period). PrimeCare Pharma Logistics (S003) and
> Cascade Surgical Partners (S009) are also Red-tier, with average delays
> of 10.5 and 15.8 days respectively. All three supply products flagged as
> Critical or High criticality, so a delay from any of them has a higher
> chance of translating into an actual hospital-facing stockout than a
> delay from a Yellow- or Green-tier supplier.

---

## `python generate_insights.py --ask "how much money is tied up in overstock?"`

> The data context provided covers under-protected reorder points (808
> SKU/hospital combos) and over-protected ones (476 combos, ~$1.81M/year
> in excess carrying cost) — but doesn't include a separate "overstock"
> definition distinct from the reorder-point calibration flags. If you
> mean stock significantly above reorder point, that figure isn't in this
> context; I'd recommend adding an `Overstock Value` measure (see
> `dashboard/dax_measures.md`) if you want a direct answer to this
> specific framing.

*(This third example is included deliberately — it shows the assistant
correctly declining to guess when the data context genuinely doesn't cover
the question, per the QA system prompt's explicit instruction. This is a
good thing to point out in an interview: you designed the assistant to say
"I don't know" rather than hallucinate a number, which is exactly the
behavior you'd want from a production tool handling financial figures.)*
