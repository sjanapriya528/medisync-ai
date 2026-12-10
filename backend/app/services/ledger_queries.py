"""Read-only projection queries for ledger entities."""

import sqlite3

from fastapi import HTTPException, status

from app.models.analytics import ProcurementOrderOut, RedistributionOrderOut
from app.models.inventory import QuarantinedInventoryOut


def fetch_order_out(conn: sqlite3.Connection, order_id: str) -> RedistributionOrderOut:
    """Fetch a joined RedistributionOrderOut DTO by order_id."""
    r = conn.execute(
        """
        SELECT o.*, sf.name AS source_facility_name, tf.name AS target_facility_name,
               m.name AS medicine_name, b.lot_number, b.expiry_date
        FROM redistribution_orders o
        JOIN facilities sf ON sf.id = o.source_facility_id
        JOIN facilities tf ON tf.id = o.target_facility_id
        JOIN medicines m ON m.id = o.medicine_id
        JOIN inventory_batches b ON b.id = o.source_batch_id
        WHERE o.id = ?
        """,
        (order_id,),
    ).fetchone()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Redistribution order not found.")
    return RedistributionOrderOut(
        id=r["id"],
        source_facility_id=r["source_facility_id"],
        source_facility_name=r["source_facility_name"],
        target_facility_id=r["target_facility_id"],
        target_facility_name=r["target_facility_name"],
        medicine_id=r["medicine_id"],
        medicine_name=r["medicine_name"],
        source_batch_id=r["source_batch_id"],
        destination_batch_id=r["destination_batch_id"],
        lot_number=r["lot_number"],
        expiry_date=r["expiry_date"],
        quantity=int(r["quantity"]),
        distance_km=float(r["distance_km"]),
        estimated_transit_days=float(r["estimated_transit_days"]),
        estimated_savings_usd=float(r["estimated_savings_usd"]),
        is_manual_override=bool(r["is_manual_override"]),
        donor_min_protected_qty=r["donor_min_protected_qty"],
        override_reason=r["override_reason"],
        excess_evidence_note=r["excess_evidence_note"],
        proposed_by=r["proposed_by"],
        approved_by=r["approved_by"],
        status=r["status"],
        physical_location=r["physical_location"],
        inspection_passed=bool(r["inspection_passed"]) if r["inspection_passed"] is not None else None,
        inspection_note=r["inspection_note"],
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )


def fetch_quarantine_out(conn: sqlite3.Connection, quarantine_id: str) -> QuarantinedInventoryOut:
    """Fetch a joined QuarantinedInventoryOut DTO by quarantine_id."""
    r = conn.execute(
        """
        SELECT q.*, f.name AS facility_name, m.name AS medicine_name
        FROM quarantined_inventory q
        JOIN facilities f ON f.id = q.facility_id
        JOIN medicines m ON m.id = q.medicine_id
        WHERE q.id = ?
        """,
        (quarantine_id,),
    ).fetchone()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quarantined lot not found.")
    return QuarantinedInventoryOut(
        id=r["id"],
        facility_id=r["facility_id"],
        facility_name=r["facility_name"],
        medicine_id=r["medicine_id"],
        medicine_name=r["medicine_name"],
        batch_id=r["batch_id"],
        lot_number=r["lot_number"],
        expiry_date=r["expiry_date"],
        quantity=int(r["quantity"]),
        quarantine_location=r["quarantine_location"],
        reason=r["reason"],
        source_transfer_id=r["source_transfer_id"],
        status=r["status"],
        resolution_note=r["resolution_note"],
        disposal_method=r["disposal_method"],
        resolved_by=r["resolved_by"],
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )


def fetch_procurement_out(conn: sqlite3.Connection, po_id: str) -> ProcurementOrderOut:
    """Fetch a joined ProcurementOrderOut DTO by po_id."""
    r = conn.execute(
        """
        SELECT p.*, f.name AS facility_name, m.name AS medicine_name
        FROM procurement_orders p
        JOIN facilities f ON f.id = p.facility_id
        JOIN medicines m ON m.id = p.medicine_id
        WHERE p.id = ?
        """,
        (po_id,),
    ).fetchone()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Procurement order not found.")
    return ProcurementOrderOut(
        id=r["id"],
        facility_id=r["facility_id"],
        facility_name=r["facility_name"],
        medicine_id=r["medicine_id"],
        medicine_name=r["medicine_name"],
        recommended_qty=int(r["recommended_qty"]),
        estimated_cost_usd=float(r["estimated_cost_usd"]),
        urgency=r["urgency"],
        status=r["status"],
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )
