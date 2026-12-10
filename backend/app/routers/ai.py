"""Read-only AI Decision Intelligence router."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.database import get_connection
from app.models.ai import AIExecutiveBriefRequest, AIExplainRequest, AIResponse
from app.security.auth import enforce_ai_rate_limit
from app.services.expiry import compute_expiry_intelligence
from app.services.forecasting import compute_stockout_forecasts
from app.services.gemini_service import generate_grounded_explanation
from app.services.procurement import compute_procurement_view
from app.services.redistribution import generate_redistribution_view

router = APIRouter(prefix="/ai", tags=["ai"], dependencies=[Depends(enforce_ai_rate_limit)])


@router.post("/explain", response_model=AIResponse)
def explain_module(
    req: AIExplainRequest,
    settings: Settings = Depends(get_settings),
) -> AIResponse:
    """Explain deterministic analytics for a module without modifying state."""
    conn = get_connection(settings.db_path)
    try:
        if req.module == "stockouts":
            items = compute_stockout_forecasts(conn, facility_id=req.facility_id, medicine_id=req.medicine_id)
            payload = {
                "critical_count": sum(1 for x in items if x.risk_level == "CRITICAL"),
                "high_count": sum(1 for x in items if x.risk_level == "HIGH"),
                "low_confidence_count": sum(1 for x in items if x.forecast_confidence in ("low", "none")),
                "top_items": [x.model_dump(exclude={"history_series"}) for x in items[:5]],
            }
        elif req.module == "expiry":
            exp = compute_expiry_intelligence(conn, facility_id=req.facility_id, medicine_id=req.medicine_id)
            payload = {
                "total_value_at_risk_usd": exp.total_value_at_risk_usd,
                "total_projected_waste_units": exp.total_projected_waste_units,
                "bucket_totals": exp.bucket_totals,
                "top_items": [x.model_dump() for x in exp.items[:5]],
            }
        elif req.module == "redistribution":
            red = generate_redistribution_view(conn, facility_id=req.facility_id, settings=settings)
            payload = {
                "auto_proposals_count": len(red.auto_proposals),
                "active_orders_count": len(red.orders),
                "top_proposals": [p.model_dump() for p in red.auto_proposals[:5]],
            }
        else:
            proc = compute_procurement_view(conn, facility_id=req.facility_id, settings=settings)
            payload = {
                "recommendations_count": len(proc.recommendations),
                "total_recommended_cost_usd": round(sum(r.estimated_cost_usd for r in proc.recommendations), 2),
                "top_recommendations": [r.model_dump() for r in proc.recommendations[:5]],
            }
    finally:
        conn.close()

    return generate_grounded_explanation(
        module=req.module,
        payload=payload,
        user_question=req.user_question,
        settings=settings,
    )


@router.post("/executive-brief", response_model=AIResponse)
def executive_brief(
    req: AIExecutiveBriefRequest,
    settings: Settings = Depends(get_settings),
) -> AIResponse:
    """Generate a network-wide executive brief strictly from deterministic KPIs."""
    conn = get_connection(settings.db_path)
    try:
        stockouts = compute_stockout_forecasts(conn, facility_id=req.facility_id)
        expiry = compute_expiry_intelligence(conn, facility_id=req.facility_id, forecasts=stockouts)
        red = generate_redistribution_view(conn, facility_id=req.facility_id, settings=settings)
        proc = compute_procurement_view(conn, facility_id=req.facility_id, settings=settings)
        quar_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM quarantined_inventory WHERE status = 'quarantined'"
        ).fetchone()["c"]
        in_transit_cnt = sum(
            1 for o in red.orders if o.status in ("in_transit", "failed_delivery", "return_in_transit")
        )

        payload = {
            "critical_stockouts": sum(1 for s in stockouts if s.risk_level == "CRITICAL"),
            "high_stockouts": sum(1 for s in stockouts if s.risk_level == "HIGH"),
            "expiry_value_at_risk_usd": expiry.total_value_at_risk_usd,
            "expiry_waste_units": expiry.total_projected_waste_units,
            "safe_transfer_proposals": len(red.auto_proposals),
            "in_transit_orders_count": in_transit_cnt,
            "procurement_recommendations": len(proc.recommendations),
            "quarantined_lots_count": int(quar_cnt),
        }
    finally:
        conn.close()

    return generate_grounded_explanation(
        module="executive_brief",
        payload=payload,
        user_question=req.user_question,
        settings=settings,
    )
