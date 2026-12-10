"""Read-only Gemini Decision Intelligence service with deterministic fallback.

INVARIANT: This module has ZERO database connections and ZERO imports from
ledger or mutation services. It only explains pre-computed deterministic DTOs.
"""

import json
import re
from typing import Any

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.models.ai import AIResponse


_SYSTEM_PROMPT = """You are MediSync AI Decision Intelligence, a strictly read-only healthcare supply analyst.
Rules:
1. ONLY cite quantities, facilities, medicines, dates, and metrics explicitly present in the provided JSON payload.
2. NEVER invent stock quantities, batch IDs, dates, or facility names.
3. NEVER claim you have modified inventory, approved transfers, or placed orders.
4. Return valid JSON with keys: "summary" (string), "key_findings" (list of strings), "recommended_actions" (list of strings).
"""


def _extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"\b\d+(?:\.\d+)?\b", text))


def _verify_grounded(response_obj: dict[str, Any], source_payload: dict[str, Any]) -> bool:
    """Verify that numbers cited in AI text exist in the deterministic payload (ignoring trivial 0/1/2/30/60/90)."""
    source_nums = _extract_numbers(json.dumps(source_payload))
    trivial = {"0", "1", "2", "3", "7", "14", "30", "60", "90", "100"}
    text = " ".join(
        [
            str(response_obj.get("summary", "")),
            *[str(x) for x in response_obj.get("key_findings", [])],
            *[str(x) for x in response_obj.get("recommended_actions", [])],
        ]
    )
    cited = _extract_numbers(text)
    for num in cited:
        if num in trivial:
            continue
        if num not in source_nums and num.rstrip("0").rstrip(".") not in source_nums:
            return False
    return True


def _deterministic_fallback(
    module: str,
    payload: dict[str, Any],
    user_question: str | None,
    model_name: str,
) -> AIResponse:
    """Generate a deterministic, 100% grounded explanation when Gemini is unavailable."""
    findings: list[str] = []
    actions: list[str] = []

    if module == "stockouts":
        crit = payload.get("critical_count", 0)
        high = payload.get("high_count", 0)
        low_conf = payload.get("low_confidence_count", 0)
        top_items = payload.get("top_items", [])
        findings.append(f"Detected {crit} CRITICAL and {high} HIGH stockout risk items across the selected scope.")
        if low_conf:
            findings.append(f"{low_conf} item(s) have low/none forecast confidence due to sparse, missing, or erratic consumption history.")
        for item in top_items[:3]:
            doi = item.get("doi_days")
            doi_txt = f"{doi} days" if doi is not None else "N/A (no/zero demand)"
            findings.append(
                f"{item['facility_name']} — {item['medicine_name']}: {item['usable_stock']} usable units, DOI {doi_txt}, confidence '{item['forecast_confidence']}'."
            )
        actions.append("Prioritize safe redistribution from depots with surplus above ROP before issuing new emergency POs.")
        actions.append("Review any 'no_data' or 'insufficient_data' items manually before committing automated orders.")
        summary = f"Deterministic stockout brief: {crit} critical and {high} high-risk items require attention."

    elif module == "expiry":
        val = payload.get("total_value_at_risk_usd", 0.0)
        units = payload.get("total_projected_waste_units", 0)
        buckets = payload.get("bucket_totals", {})
        findings.append(f"Total projected FEFO waste: {units} units (${val} at risk).")
        findings.append(f"0-30d expiring stock: {buckets.get('0-30d', 0)} units; 31-60d: {buckets.get('31-60d', 0)} units.")
        actions.append("Evaluate near-expiry lots for safe redistribution only where recipient demand and post-transit shelf life allow.")
        summary = f"Deterministic expiry brief: {units} units (${val}) projected at risk of expiry."

    elif module == "redistribution":
        prop_cnt = payload.get("auto_proposals_count", 0)
        active_cnt = payload.get("active_orders_count", 0)
        findings.append(f"{prop_cnt} safe automated redistribution proposal(s) satisfy donor safety-stock, cold-chain, and shelf-life checks.")
        findings.append(f"{active_cnt} persisted redistribution order(s) currently tracked.")
        for p in payload.get("top_proposals", [])[:2]:
            findings.append(
                f"Propose {p['recommended_qty']} units of {p['medicine_name']} from {p['source_facility_name']} to {p['target_facility_name']} ({p['distance_km']} km, {p['usable_days_at_recipient']}d usable at recipient)."
            )
        actions.append("Approve verified proposals to atomically reserve donor stock, then dispatch with custodian tracking.")
        summary = f"Deterministic redistribution brief: {prop_cnt} constraint-validated transfer proposals available."

    elif module == "procurement":
        rec_cnt = payload.get("recommendations_count", 0)
        tot_cost = payload.get("total_recommended_cost_usd", 0.0)
        findings.append(f"{rec_cnt} SKU(s) are at or below ROP after accounting for committed inbound transfers and open POs (total ${tot_cost}).")
        for r in payload.get("top_recommendations", [])[:2]:
            findings.append(
                f"{r['facility_name']} — {r['medicine_name']}: NetPosition {r['net_position']} vs ROP {r['reorder_point']}; recommend {r['recommended_qty']} units (${r['estimated_cost_usd']})."
            )
        actions.append("Create and approve POs for critical network-wide deficits where no safe donor surplus exists.")
        summary = f"Deterministic procurement brief: {rec_cnt} replenishment order(s) recommended totaling ${tot_cost}."

    else:
        summary = (
            f"Network Executive Brief: {payload.get('critical_stockouts', 0)} critical stockouts, "
            f"${payload.get('expiry_value_at_risk_usd', 0.0)} expiry risk, "
            f"{payload.get('safe_transfer_proposals', 0)} safe transfer proposals, and "
            f"{payload.get('procurement_recommendations', 0)} procurement recommendations."
        )
        findings.append(f"Quarantined lots pending resolution: {payload.get('quarantined_lots_count', 0)}.")
        findings.append(f"Active in-transit/carrier-held transfers: {payload.get('in_transit_orders_count', 0)}.")
        actions.append("Execute safe redistribution first for facility-specific shortages, and issue POs for network-wide deficits.")

    if user_question:
        findings.append(f"Question noted: '{user_question}' — answered strictly from computed deterministic metrics.")

    return AIResponse(
        source="deterministic_fallback",
        model=model_name,
        summary=summary,
        key_findings=findings,
        recommended_actions=actions,
        grounded_metrics=payload,
    )


def generate_grounded_explanation(
    module: str,
    payload: dict[str, Any],
    user_question: str | None = None,
    settings: Settings | None = None,
) -> AIResponse:
    """Generate a grounded Gemini explanation from pre-computed DTOs, with deterministic fallback."""
    cfg = settings or get_settings()
    if not cfg.gemini_api_key or not cfg.gemini_api_key.strip():
        return _deterministic_fallback(module, payload, user_question, "deterministic-template")

    prompt_body = {
        "module": module,
        "user_question": user_question,
        "computed_data": payload,
    }

    try:
        client = genai.Client(api_key=cfg.gemini_api_key)
        response = client.models.generate_content(
            model=cfg.gemini_model,
            contents=json.dumps(prompt_body),
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_PROMPT,
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )
        raw_text = (response.text or "").strip()
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict) or "summary" not in parsed:
            return _deterministic_fallback(module, payload, user_question, cfg.gemini_model)
        if not _verify_grounded(parsed, payload):
            return _deterministic_fallback(module, payload, user_question, cfg.gemini_model)

        return AIResponse(
            source="gemini",
            model=cfg.gemini_model,
            summary=str(parsed.get("summary", "")),
            key_findings=[str(x) for x in parsed.get("key_findings", [])],
            recommended_actions=[str(x) for x in parsed.get("recommended_actions", [])],
            grounded_metrics=payload,
        )
    except Exception:
        return _deterministic_fallback(module, payload, user_question, cfg.gemini_model)
