"""
MedFlow Analytics — Phase 5a: AI Insights Assistant
======================================================
Two capabilities, both backed by real query results from medflow.db + the
Phase 3 model outputs (not canned text):

  1. generate_narrative()  -> auto-generated executive summary, the text
     that would populate the "AI Insights" console panel on the dashboard.
  2. answer_question(q)    -> natural-language Q&A grounded in the same
     data context.

Supports three providers -- pick with --provider or the AI_PROVIDER env var:

  ollama     (default) -- FREE, runs locally, no API key, no internet
                           needed once the model is downloaded.
                           Setup: install https://ollama.com, then
                           `ollama pull llama3.1`
  anthropic  -- paid API, needs ANTHROPIC_API_KEY + billing enabled.
                Higher quality output if you have credits.
  gemini     -- Google's free tier, needs a free GEMINI_API_KEY from
                https://aistudio.google.com (no cost, but does need an
                account + is subject to Google's free-tier rate limits).

Usage:
    python generate_insights.py --narrative                  # uses Ollama by default
    python generate_insights.py --ask "..."
    python generate_insights.py --provider anthropic --narrative
    python generate_insights.py --provider gemini --ask "..."

Design note: the context sent to the model is a *compact, pre-aggregated
summary* (top-N tables, not raw rows) — this keeps token usage low and,
more importantly, means the model is reasoning over numbers you already
trust rather than being asked to do arithmetic over raw data itself.
"""

import sqlite3
import pandas as pd
import os
import json
import argparse
import requests

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, "..", "data", "medflow.db")
MODEL_DIR = os.path.join(BASE, "..", "models")

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")  # override: set OLLAMA_MODEL=llama3.2:3b for a much faster, smaller model on slower/CPU-only machines

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_MODEL = "claude-sonnet-4-6"

GEMINI_MODEL = "gemini-1.5-flash"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


# ------------------------------------------------------------------
# 1. Build a compact data context from the model outputs
# ------------------------------------------------------------------
def build_context() -> str:
    supplier_risk = pd.read_csv(os.path.join(MODEL_DIR, "supplier_risk_scores.csv"))
    expiry_summary = pd.read_csv(os.path.join(MODEL_DIR, "expiry_risk_summary.csv"))
    expiry_detail = pd.read_csv(os.path.join(MODEL_DIR, "expiry_risk_detail.csv"))
    inv_opt = pd.read_csv(os.path.join(MODEL_DIR, "inventory_optimization.csv"))

    red_suppliers = supplier_risk[supplier_risk.risk_tier == "Red"].sort_values("risk_score")
    top_expiry = expiry_detail.sort_values("value_at_risk", ascending=False).head(10)
    under_protected = inv_opt[inv_opt.calibration_flag.str.startswith("Under")].sort_values(
        "rop_gap_pct", ascending=False
    ).head(10)

    context = {
        "business_context": (
            "MedFlow Distribution is a regional healthcare product distributor "
            "serving 80 hospitals via 15 suppliers. Estimated annual loss from "
            "stockouts, expired inventory, and unreliable delivery: $2.3M."
        ),
        "supplier_risk_red_tier": red_suppliers[
            ["supplier_name", "risk_score", "on_time_rate_recent", "avg_delay_recent", "delay_trend"]
        ].round(2).to_dict(orient="records"),
        "supplier_risk_all_tiers_summary": supplier_risk.groupby("risk_tier").size().to_dict(),
        "expiry_risk_by_bucket": (
            # exclude "On Track" -- it's the not-at-risk bucket (correctly $0),
            # but a small local model can misread that row and wrongly
            # generalize "one bucket is $0" into "the total is $0"
            expiry_summary[expiry_summary["risk_bucket"] != "On Track"]
            .to_dict(orient="records")
        ),
        "expiry_risk_total_value_at_risk_all_buckets_combined": round(
            expiry_summary.loc[expiry_summary["risk_bucket"] != "On Track", "total_value_at_risk"].sum(), 2
        ),
        "top_10_expiry_at_risk_batches": top_expiry[
            ["product_name", "category", "hospital_id", "days_to_expiry", "value_at_risk"]
        ].round(0).to_dict(orient="records"),
        "inventory_under_protected_count": len(inv_opt[inv_opt.calibration_flag.str.startswith("Under")]),
        "inventory_over_protected_count": len(inv_opt[inv_opt.calibration_flag.str.startswith("Over")]),
        "top_10_under_protected_skus": under_protected[
            ["product_name", "hospital_id", "current_reorder_point", "recommended_reorder_point", "rop_gap_pct"]
        ].round(1).to_dict(orient="records"),
    }
    return json.dumps(context, indent=2, default=str)


# ------------------------------------------------------------------
# 2. Provider-agnostic LLM call
# ------------------------------------------------------------------
def call_ollama(system_prompt: str, user_prompt: str, show_progress: bool = True) -> str:
    """
    Streams the response instead of waiting for the whole thing at once.
    On a CPU-only machine, a full response can genuinely take a few
    minutes to generate -- streaming means you SEE it working (tokens
    appearing live) instead of staring at a blank terminal, and the
    timeout below only fires if the connection actually stalls between
    chunks, not just because the total generation is slow.
    """
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": True,
            },
            timeout=(10, 240),  # (connect timeout, read timeout PER CHUNK -- not total).
                                 # 240s per chunk because the FIRST call after `ollama pull`
                                 # or after Ollama has been idle includes loading the model
                                 # into memory from disk, which can itself take a minute or
                                 # more on a modest CPU -- that's on top of normal generation
                                 # time. Subsequent calls within a few minutes reuse the
                                 # already-loaded model and are much faster.
            stream=True,
        )
        resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Couldn't reach Ollama at http://localhost:11434 — is it running?\n"
            "  1. Install: https://ollama.com\n"
            f"  2. Pull the model: ollama pull {OLLAMA_MODEL}\n"
            "  3. Ollama runs as a background service automatically after install;\n"
            "     if not, start it with: ollama serve"
        )
    except requests.exceptions.ReadTimeout:
        raise RuntimeError(
            f"Ollama (model: {OLLAMA_MODEL}) stopped responding for 240+ seconds with no\n"
            "output at all -- genuinely stalled, not just slow. Things to check:\n"
            f"  1. Warm the model up first in a separate terminal: ollama run {OLLAMA_MODEL} \"hi\"\n"
            "     (the first load after a pull or idle period is the slowest part --\n"
            "      once it responds there, this script's calls will be much faster)\n"
            "  2. Is another heavy process competing for CPU/RAM right now?\n"
            "  3. Try an even smaller model: ollama pull llama3.2:1b\n"
            "     then: setx OLLAMA_MODEL llama3.2:1b   (Windows, new terminal needed after)\n"
            "     or:   export OLLAMA_MODEL=llama3.2:1b (macOS/Linux, same terminal)\n"
            "  4. Confirm Ollama itself is alive: ollama list"
        )

    full_content = ""
    if show_progress:
        print("(streaming response from Ollama -- this can take a minute or two on CPU)\n", flush=True)
    for line in resp.iter_lines():
        if not line:
            continue
        chunk = json.loads(line)
        token = chunk.get("message", {}).get("content", "")
        full_content += token
        if show_progress:
            print(token, end="", flush=True)
        if chunk.get("done"):
            break
    if show_progress:
        print("\n")
    return full_content


def call_anthropic(system_prompt: str, user_prompt: str, max_tokens: int = 1000) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set. Run: export ANTHROPIC_API_KEY='sk-ant-...'")
    resp = requests.post(
        ANTHROPIC_API_URL,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": ANTHROPIC_MODEL,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return "".join(block["text"] for block in data["content"] if block["type"] == "text")


def call_gemini(system_prompt: str, user_prompt: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY not set. Get a free key at https://aistudio.google.com "
            "then run: export GEMINI_API_KEY='...'"
        )
    resp = requests.post(
        f"{GEMINI_API_URL}?key={api_key}",
        json={
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


PROVIDERS = {"ollama": call_ollama, "anthropic": call_anthropic, "gemini": call_gemini}


def call_llm(system_prompt: str, user_prompt: str, provider: str = None) -> str:
    provider = provider or os.environ.get("AI_PROVIDER", "ollama")
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider '{provider}'. Choose from: {list(PROVIDERS)}")
    return PROVIDERS[provider](system_prompt, user_prompt)


# ------------------------------------------------------------------
# 3. Narrative generation
# ------------------------------------------------------------------
NARRATIVE_SYSTEM_PROMPT = """You are a supply chain analytics assistant for MedFlow \
Distribution, a healthcare product distributor. You write concise, operationally \
useful executive summaries for a VP of Supply Chain Operations. Ground every claim \
in the JSON data context you're given -- never invent numbers. Write in plain \
English, use specific figures, and keep total output under 200 words. Structure as \
3-4 short bullet-point recommendations, each naming the specific supplier, product, \
or SKU involved and the dollar or percentage impact. No preamble, no generic advice."""


def generate_narrative(provider: str = None) -> str:
    context = build_context()
    user_prompt = f"Here is this week's supply chain data snapshot:\n\n{context}\n\nWrite the executive summary."
    return call_llm(NARRATIVE_SYSTEM_PROMPT, user_prompt, provider)


# ------------------------------------------------------------------
# 4. Natural-language Q&A
# ------------------------------------------------------------------
QA_SYSTEM_PROMPT = """You are a supply chain analytics assistant for MedFlow \
Distribution. Answer questions using ONLY the JSON data context provided. If the \
question asks about something with no reasonable proxy in the data (e.g. a metric \
that isn't tracked at all), say so explicitly rather than guessing. But if a close, \
reasonable proxy DOES exist in the context -- for example, "which supplier is most \
likely to cause a stockout" can reasonably be answered using supplier_risk_red_tier \
(worst on-time rate + worsening delay trend), even though there's no literal \
stockout-probability field -- answer using that proxy, and briefly note that it's a \
proxy rather than a direct measurement. Don't refuse a question just because no field \
matches its exact wording; reason one step from the data you do have, the way a \
careful analyst would. Be direct, specific, and cite actual numbers/names from the \
context. Keep answers under 120 words unless the question needs a list."""


def answer_question(question: str, provider: str = None) -> str:
    context = build_context()
    user_prompt = f"Data context:\n\n{context}\n\nQuestion: {question}"
    return call_llm(QA_SYSTEM_PROMPT, user_prompt, provider)


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--narrative", action="store_true", help="Generate the executive narrative")
    parser.add_argument("--ask", type=str, help="Ask a natural-language question")
    parser.add_argument("--show-context", action="store_true", help="Print the raw context sent to the model")
    parser.add_argument(
        "--provider", type=str, choices=list(PROVIDERS), default=None,
        help="ollama (free, local, default) | anthropic (paid) | gemini (free tier)"
    )
    args = parser.parse_args()

    if args.show_context:
        print(build_context())
    elif args.narrative:
        resolved_provider = args.provider or os.environ.get("AI_PROVIDER", "ollama")
        result = generate_narrative(args.provider)
        if resolved_provider != "ollama":  # ollama already streamed it live
            print(result)
    elif args.ask:
        resolved_provider = args.provider or os.environ.get("AI_PROVIDER", "ollama")
        result = answer_question(args.ask, args.provider)
        if resolved_provider != "ollama":
            print(result)
    else:
        parser.print_help()