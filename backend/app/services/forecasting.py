"""Predictive Stockout Intelligence using missing-data-aware EWMA & confidence matrix."""

from datetime import date, timedelta
import math
import sqlite3

import numpy as np
import pandas as pd

from app.models.analytics import DailyDemandPoint, RiskLevel, StockoutForecastItem

CRITICALITY_Z: dict[str, float] = {
    "V": 2.33,
    "E": 1.65,
    "N": 1.28,
}


def _ewma(values: np.ndarray, alpha: float = 0.15) -> np.ndarray:
    """Compute deterministic Exponentially Weighted Moving Average over an array."""
    out = np.empty_like(values, dtype=float)
    out[0] = float(values[0])
    for i in range(1, len(values)):
        out[i] = alpha * float(values[i]) + (1.0 - alpha) * out[i - 1]
    return out


def compute_stockout_forecasts(
    conn: sqlite3.Connection,
    facility_id: str | None = None,
    medicine_id: str | None = None,
    as_of_date: date | None = None,
) -> list[StockoutForecastItem]:
    """Compute deterministic stockout forecasts for all facility-medicine pairs."""
    today = as_of_date or date.today()
    today_str = today.isoformat()
    window_start = (today - timedelta(days=59)).isoformat()

    fac_rows = conn.execute(
        "SELECT id, name, lead_time_days FROM facilities"
        + (" WHERE id = ?" if facility_id else ""),
        (facility_id,) if facility_id else (),
    ).fetchall()
    med_rows = conn.execute(
        "SELECT id, name, criticality, unit FROM medicines"
        + (" WHERE id = ?" if medicine_id else ""),
        (medicine_id,) if medicine_id else (),
    ).fetchall()

    # Usable & reserved stock per (facility_id, medicine_id) from unexpired batches only
    batch_rows = conn.execute(
        """
        SELECT facility_id, medicine_id,
               COALESCE(SUM(CASE WHEN expiry_date > ? THEN quantity_on_hand - reserved_quantity ELSE 0 END), 0) AS usable_stock,
               COALESCE(SUM(CASE WHEN expiry_date > ? THEN reserved_quantity ELSE 0 END), 0) AS reserved_stock
        FROM inventory_batches
        GROUP BY facility_id, medicine_id
        """,
        (today_str, today_str),
    ).fetchall()
    stock_map: dict[tuple[str, str], tuple[int, int]] = {
        (r["facility_id"], r["medicine_id"]): (int(r["usable_stock"]), int(r["reserved_stock"]))
        for r in batch_rows
    }

    hist_rows = conn.execute(
        """
        SELECT facility_id, medicine_id, consumption_date, units_consumed
        FROM consumption_history
        WHERE consumption_date >= ? AND consumption_date <= ?
        ORDER BY consumption_date ASC
        """,
        (window_start, today_str),
    ).fetchall()

    hist_df = pd.DataFrame(
        [dict(r) for r in hist_rows],
        columns=["facility_id", "medicine_id", "consumption_date", "units_consumed"],
    )
    calendar_dates = [(today - timedelta(days=i)).isoformat() for i in range(59, -1, -1)]
    recent_14_set = set(calendar_dates[-14:])

    results: list[StockoutForecastItem] = []

    for fac in fac_rows:
        for med in med_rows:
            f_id = fac["id"]
            m_id = med["id"]
            usable_stock, reserved_stock = stock_map.get((f_id, m_id), (0, 0))

            # Skip pairs that have neither inventory nor consumption history
            if not hist_df.empty:
                sub = hist_df[(hist_df["facility_id"] == f_id) & (hist_df["medicine_id"] == m_id)]
            else:
                sub = hist_df

            if sub.empty and usable_stock == 0 and reserved_stock == 0:
                continue

            obs_map: dict[str, int] = {
                str(row["consumption_date"]): int(row["units_consumed"])
                for _, row in sub.iterrows()
            }

            observed_pairs = [(dt, obs_map[dt]) for dt in calendar_dates if dt in obs_map]
            observed_days = len(observed_pairs)
            missing_days = 60 - observed_days
            zero_days = sum(1 for _, v in observed_pairs if v == 0)
            completeness = round(observed_days / 60.0, 4)
            lead_time = int(fac["lead_time_days"])
            crit = str(med["criticality"])
            z_score = CRITICALITY_Z.get(crit, 1.65)

            # Branch 1: No Data
            if observed_days == 0:
                history_series = [
                    DailyDemandPoint(date=dt, observed_units=None, ewma_baseline=None, is_spike=False)
                    for dt in calendar_dates
                ]
                results.append(
                    StockoutForecastItem(
                        facility_id=f_id,
                        facility_name=fac["name"],
                        medicine_id=m_id,
                        medicine_name=med["name"],
                        criticality=crit,  # type: ignore[arg-type]
                        unit=med["unit"],
                        lead_time_days=lead_time,
                        usable_stock=usable_stock,
                        reserved_stock=reserved_stock,
                        predicted_daily_demand=None,
                        demand_std_dev=None,
                        safety_stock=None,
                        reorder_point=None,
                        doi_days=None,
                        projected_stockout_date=None,
                        risk_level="NO_DATA",
                        data_status="no_data",
                        demand_regime="no_data",
                        forecast_confidence="none",
                        forecast_method="static_safety_policy",
                        observed_days=0,
                        missing_days=60,
                        zero_consumption_days=0,
                        data_completeness_ratio=0.0,
                        spike_detected=False,
                        raw_peak_demand=None,
                        spike_dates=[],
                        history_series=history_series,
                    )
                )
                continue

            obs_values = np.array([v for _, v in observed_pairs], dtype=float)
            obs_dates = [dt for dt, _ in observed_pairs]
            raw_peak = int(np.max(obs_values))

            # Branch 2: Insufficient / Sparse Data (takes precedence over zero-demand & CV)
            if observed_days < 14 or completeness < 0.50:
                d_hat = round(float(np.mean(obs_values)), 2)
                std_dev = round(float(np.std(obs_values, ddof=1)) if observed_days > 1 else 0.0, 2)
                ss = int(math.ceil(d_hat * max(3.0, 0.75 * lead_time))) if d_hat > 0 else 0
                rop = int(math.ceil(d_hat * lead_time + ss)) if d_hat > 0 else 0
                doi = round(usable_stock / d_hat, 1) if d_hat > 0 else None
                stockout_dt = (today + timedelta(days=int(math.floor(doi)))).isoformat() if doi is not None else None
                risk = _classify_risk(doi, lead_time, d_hat)

                ewma_vals = _ewma(obs_values, alpha=0.15)
                ewma_map = {dt: round(float(val), 2) for dt, val in zip(obs_dates, ewma_vals)}
                history_series = [
                    DailyDemandPoint(
                        date=dt,
                        observed_units=obs_map.get(dt),
                        ewma_baseline=ewma_map.get(dt),
                        is_spike=False,
                    )
                    for dt in calendar_dates
                ]
                results.append(
                    StockoutForecastItem(
                        facility_id=f_id,
                        facility_name=fac["name"],
                        medicine_id=m_id,
                        medicine_name=med["name"],
                        criticality=crit,  # type: ignore[arg-type]
                        unit=med["unit"],
                        lead_time_days=lead_time,
                        usable_stock=usable_stock,
                        reserved_stock=reserved_stock,
                        predicted_daily_demand=d_hat,
                        demand_std_dev=std_dev,
                        safety_stock=ss,
                        reorder_point=rop,
                        doi_days=doi,
                        projected_stockout_date=stockout_dt,
                        risk_level=risk,
                        data_status="insufficient_data",
                        demand_regime="sparse_history",
                        forecast_confidence="low",
                        forecast_method="conservative_observed_fallback",
                        observed_days=observed_days,
                        missing_days=missing_days,
                        zero_consumption_days=zero_days,
                        data_completeness_ratio=completeness,
                        spike_detected=False,
                        raw_peak_demand=raw_peak,
                        spike_dates=[],
                        history_series=history_series,
                    )
                )
                continue

            # Branch 3: Actual-Zero Demand (evaluated BEFORE CV-based erratic classification)
            if float(np.sum(obs_values)) == 0.0:
                conf = "high" if completeness >= 0.85 else "medium"
                history_series = [
                    DailyDemandPoint(
                        date=dt,
                        observed_units=obs_map.get(dt),
                        ewma_baseline=0.0 if dt in obs_map else None,
                        is_spike=False,
                    )
                    for dt in calendar_dates
                ]
                results.append(
                    StockoutForecastItem(
                        facility_id=f_id,
                        facility_name=fac["name"],
                        medicine_id=m_id,
                        medicine_name=med["name"],
                        criticality=crit,  # type: ignore[arg-type]
                        unit=med["unit"],
                        lead_time_days=lead_time,
                        usable_stock=usable_stock,
                        reserved_stock=reserved_stock,
                        predicted_daily_demand=0.0,
                        demand_std_dev=0.0,
                        safety_stock=0,
                        reorder_point=0,
                        doi_days=None,
                        projected_stockout_date=None,
                        risk_level="LOW",
                        data_status="sufficient",
                        demand_regime="actual_zero_demand",
                        forecast_confidence=conf,  # type: ignore[arg-type]
                        forecast_method="actual_zero_demand",
                        observed_days=observed_days,
                        missing_days=missing_days,
                        zero_consumption_days=zero_days,
                        data_completeness_ratio=completeness,
                        spike_detected=False,
                        raw_peak_demand=0,
                        spike_dates=[],
                        history_series=history_series,
                    )
                )
                continue

            # Branch 4+: Sufficient observed non-zero series -> Spike & Conflict Analysis
            mean_obs = float(np.mean(obs_values))
            std_obs = float(np.std(obs_values, ddof=1))
            median_obs = float(np.median(obs_values))
            mad = float(np.median(np.abs(obs_values - median_obs)))

            spike_threshold = max(
                mean_obs + 2.5 * std_obs,
                median_obs + 3.0 * 1.4826 * mad,
                2.5 * mean_obs,
            )
            is_spike_arr = (obs_values > spike_threshold) & (std_obs > 0)
            spike_dates = [dt for dt, flag in zip(obs_dates, is_spike_arr) if flag]
            recent_spikes = sum(1 for dt in spike_dates if dt in recent_14_set)

            # Winsorize spikes for baseline EWMA
            damped_values = np.where(is_spike_arr, spike_threshold, obs_values)
            ewma_vals = _ewma(damped_values, alpha=0.15)
            d_hat = round(float(ewma_vals[-1]), 2)

            # Coefficient of variation & regime shift (first half vs second half)
            cv = (std_obs / mean_obs) if mean_obs > 0 else 0.0
            mid = len(obs_values) // 2
            first_mean = float(np.mean(obs_values[:mid])) if mid > 0 else mean_obs
            second_mean = float(np.mean(obs_values[mid:])) if mid > 0 else mean_obs
            regime_ratio = (second_mean / first_mean) if first_mean > 0 else (2.5 if second_mean > 0 else 1.0)
            conflicting = (cv > 1.0) or (regime_ratio > 2.0) or (regime_ratio < 0.5)

            if recent_spikes >= 2:
                confidence = "low"
                regime = "unmitigated_spikes"
            elif conflicting:
                confidence = "low"
                regime = "erratic_conflicting"
            elif completeness < 0.85:
                confidence = "medium"
                regime = "moderate_completeness"
            else:
                confidence = "high"
                regime = "stable"

            std_damped = float(np.std(damped_values, ddof=1))
            ss = int(math.ceil(z_score * std_damped * math.sqrt(lead_time)))
            rop = int(math.ceil(d_hat * lead_time + ss))
            doi = round(usable_stock / d_hat, 1) if d_hat > 0 else None
            stockout_dt = (today + timedelta(days=int(math.floor(doi)))).isoformat() if doi is not None else None
            risk = _classify_risk(doi, lead_time, d_hat)

            ewma_map = {dt: round(float(val), 2) for dt, val in zip(obs_dates, ewma_vals)}
            spike_set = set(spike_dates)
            history_series = [
                DailyDemandPoint(
                    date=dt,
                    observed_units=obs_map.get(dt),
                    ewma_baseline=ewma_map.get(dt),
                    is_spike=(dt in spike_set),
                )
                for dt in calendar_dates
            ]

            results.append(
                StockoutForecastItem(
                    facility_id=f_id,
                    facility_name=fac["name"],
                    medicine_id=m_id,
                    medicine_name=med["name"],
                    criticality=crit,  # type: ignore[arg-type]
                    unit=med["unit"],
                    lead_time_days=lead_time,
                    usable_stock=usable_stock,
                    reserved_stock=reserved_stock,
                    predicted_daily_demand=d_hat,
                    demand_std_dev=round(std_damped, 2),
                    safety_stock=ss,
                    reorder_point=rop,
                    doi_days=doi,
                    projected_stockout_date=stockout_dt,
                    risk_level=risk,
                    data_status="sufficient",
                    demand_regime=regime,
                    forecast_confidence=confidence,  # type: ignore[arg-type]
                    forecast_method="ewma_observed",
                    observed_days=observed_days,
                    missing_days=missing_days,
                    zero_consumption_days=zero_days,
                    data_completeness_ratio=completeness,
                    spike_detected=len(spike_dates) > 0,
                    raw_peak_demand=raw_peak,
                    spike_dates=spike_dates,
                    history_series=history_series,
                )
            )

    risk_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "NO_DATA": 3, "LOW": 4}
    results.sort(key=lambda r: (risk_order.get(r.risk_level, 9), r.doi_days if r.doi_days is not None else 9999.0))
    return results


def _classify_risk(doi: float | None, lead_time: int, d_hat: float) -> RiskLevel:
    if d_hat <= 0 or doi is None:
        return "LOW"
    if doi <= lead_time:
        return "CRITICAL"
    if doi <= lead_time + 7:
        return "HIGH"
    if doi <= 30:
        return "MEDIUM"
    return "LOW"
