"""Deterministic realistic multi-facility healthcare inventory seed generator."""

from datetime import date, datetime, timedelta, timezone
import random
import sqlite3

from app.database import begin_immediate, init_schema


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_database(conn: sqlite3.Connection, force_reset: bool = False) -> bool:
    """Populate SQLite with deterministic realistic healthcare data if empty (or when reset).

    Returns True if seeding was performed, False if data already existed.
    """
    init_schema(conn)

    if not force_reset:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM facilities").fetchone()
        if row and row["cnt"] > 0:
            return False

    rng = random.Random(42)
    now_dt = datetime.now(timezone.utc).replace(microsecond=0)
    today = now_dt.date()
    now_str = _iso_utc(now_dt)

    if force_reset:
        # Temporarily drop append-only triggers only during explicit demo reset
        for trig in (
            "prevent_movements_update",
            "prevent_movements_delete",
            "prevent_custody_update",
            "prevent_custody_delete",
            "prevent_quarantine_events_update",
            "prevent_quarantine_events_delete",
            "validate_quarantine_event_insert",
        ):
            conn.execute(f"DROP TRIGGER IF EXISTS {trig};")

        with begin_immediate(conn):
            for tbl in (
                "idempotency_keys",
                "procurement_orders",
                "quarantine_events",
                "quarantined_inventory",
                "custody_events",
                "inventory_movements",
                "redistribution_orders",
                "consumption_history",
                "inventory_batches",
                "medicines",
                "facilities",
            ):
                conn.execute(f"DELETE FROM {tbl};")
        init_schema(conn)

    with begin_immediate(conn):

        facilities = [
            ("FAC-001", "Central General Hospital", "hospital", "Central Metro", 37.7749, -122.4194, 1, 4),
            ("FAC-002", "Northside Community Clinic", "clinic", "North Metro", 37.8715, -122.2730, 1, 5),
            ("FAC-003", "East Valley Regional Depot", "depot", "East Valley", 37.6879, -121.7680, 1, 3),
            ("FAC-004", "Harborview Specialty Clinic", "clinic", "Harbor District", 37.6547, -122.4077, 0, 6),
        ]
        conn.executemany(
            """
            INSERT INTO facilities (id, name, facility_type, region, latitude, longitude, has_cold_chain, lead_time_days)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            facilities,
        )

        medicines = [
            ("MED-001", "Ceftriaxone 1g Injection", "Ceftriaxone Sodium", "Antibiotic", "vial", "V", 0, 8.50, 365),
            ("MED-002", "Human Insulin Regular", "Insulin Human", "Endocrine", "vial", "V", 1, 24.00, 180),
            ("MED-003", "Epinephrine 1mg/mL", "Epinephrine", "Emergency", "ampoule", "V", 0, 6.75, 365),
            ("MED-004", "Amoxicillin 500mg", "Amoxicillin Trihydrate", "Antibiotic", "capsule", "E", 0, 0.45, 540),
            ("MED-005", "Oxytocin 10 IU/mL", "Oxytocin", "Maternal Care", "ampoule", "V", 1, 4.20, 180),
            ("MED-006", "Paracetamol 500mg", "Acetaminophen", "Analgesic", "tablet", "N", 0, 0.12, 730),
        ]
        conn.executemany(
            """
            INSERT INTO medicines (id, name, generic_name, category, unit, criticality, requires_cold_chain, unit_cost_usd, shelf_life_days)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            medicines,
        )

        def d_str(offset_days: int) -> str:
            return (today + timedelta(days=offset_days)).isoformat()

        # Batches: (id, fac, med, lot, on_hand, reserved, received_offset, expiry_offset, origin_batch_id)
        batches = [
            # MED-001 Ceftriaxone: FAC-001 critically low (~3-4d DOI); FAC-003 has safe surplus + near-expiry lot
            ("BAT-1001", "FAC-001", "MED-001", "LOT-CEF-101", 72, 0, -45, 140, None),
            ("BAT-1002", "FAC-002", "MED-001", "LOT-CEF-102", 260, 0, -30, 190, None),
            ("BAT-1003", "FAC-003", "MED-001", "LOT-CEF-103A", 280, 0, -90, 26, None),
            ("BAT-1004", "FAC-003", "MED-001", "LOT-CEF-103B", 880, 0, -20, 220, None),
            ("BAT-1005", "FAC-004", "MED-001", "LOT-CEF-104", 180, 0, -60, 24, None),  # no_data donor near-expiry

            # MED-002 Insulin (Cold-chain): FAC-003 has near-expiry + surplus; FAC-002 needs it; FAC-004 lacks cold chain
            ("BAT-2001", "FAC-001", "MED-002", "LOT-INS-201", 320, 0, -40, 110, None),
            ("BAT-2002", "FAC-002", "MED-002", "LOT-INS-202", 45, 0, -50, 95, None),
            ("BAT-2003", "FAC-003", "MED-002", "LOT-INS-203A", 140, 0, -120, 22, None),
            ("BAT-2004", "FAC-003", "MED-002", "LOT-INS-203B", 460, 0, -15, 150, None),

            # MED-003 Epinephrine: Network-wide deficit -> triggers Procurement (no safe donor surplus)
            ("BAT-3001", "FAC-001", "MED-003", "LOT-EPI-301", 28, 0, -35, 200, None),
            ("BAT-3002", "FAC-002", "MED-003", "LOT-EPI-302", 18, 0, -40, 180, None),
            ("BAT-3003", "FAC-003", "MED-003", "LOT-EPI-303", 65, 0, -25, 210, None),

            # MED-004 Amoxicillin: Moderate completeness with missing gaps & zero days at FAC-002
            ("BAT-4001", "FAC-001", "MED-004", "LOT-AMX-401", 2400, 0, -30, 300, None),
            ("BAT-4002", "FAC-002", "MED-004", "LOT-AMX-402", 950, 0, -45, 240, None),
            ("BAT-4003", "FAC-003", "MED-004", "LOT-AMX-403", 5200, 0, -20, 420, None),

            # MED-005 Oxytocin (Cold-chain): Spike-distorted at FAC-001; pre-seeded in-transit from FAC-003 -> FAC-002
            ("BAT-5001", "FAC-001", "MED-005", "LOT-OXY-501", 190, 0, -30, 130, None),
            ("BAT-5002", "FAC-002", "MED-005", "LOT-OXY-502", 40, 0, -60, 80, None),
            ("BAT-5003", "FAC-003", "MED-005", "LOT-OXY-503", 520, 0, -25, 145, None),

            # MED-006 Paracetamol: Actual zero consumption at FAC-002; sparse (<14d) at FAC-004
            ("BAT-6001", "FAC-001", "MED-006", "LOT-PCM-601", 4500, 0, -30, 400, None),
            ("BAT-6002", "FAC-002", "MED-006", "LOT-PCM-602", 600, 0, -80, 52, None),
            ("BAT-6003", "FAC-004", "MED-006", "LOT-PCM-604", 350, 0, -10, 320, None),
        ]

        conn.executemany(
            """
            INSERT INTO inventory_batches (
                id, facility_id, medicine_id, lot_number, quantity_on_hand,
                reserved_quantity, received_date, expiry_date, origin_batch_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (b_id, fac, med, lot, qty, res, d_str(rec), d_str(exp), orig, now_str)
                for (b_id, fac, med, lot, qty, res, rec, exp, orig) in batches
            ],
        )

        # Initial receipt audit movements for every seeded batch
        movements = []
        for idx, (b_id, fac, med, lot, qty, _res, _rec, _exp, _orig) in enumerate(batches, start=1):
            movements.append(
                (
                    f"MOV-SEED-{idx:04d}",
                    fac,
                    med,
                    b_id,
                    "receipt",
                    qty,
                    qty,
                    None,
                    f"Initial facility receipt for lot {lot}",
                    "seed-system",
                    now_str,
                )
            )
        conn.executemany(
            """
            INSERT INTO inventory_movements (
                id, facility_id, medicine_id, batch_id, movement_type,
                quantity_delta, balance_after, reference_id, reason, actor, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            movements,
        )

        # Consumption history over trailing 60 days
        consumption_rows: list[tuple[str, str, str, int]] = []

        def add_series(fac: str, med: str, base: float, noise: int, days: int = 60, skip_mod: int | None = None, zero_days: set[int] | None = None, spike_days: dict[int, int] | None = None) -> None:
            for offset in range(days - 1, -1, -1):
                if skip_mod and offset % skip_mod == 0:
                    continue  # Missing record (absent row)
                dt = (today - timedelta(days=offset)).isoformat()
                if zero_days and offset in zero_days:
                    val = 0
                elif spike_days and offset in spike_days:
                    val = spike_days[offset]
                else:
                    val = max(0, int(round(base + rng.randint(-noise, noise))))
                consumption_rows.append((fac, med, dt, val))

        # MED-001 Ceftriaxone
        add_series("FAC-001", "MED-001", 20, 3)   # ~20/day -> 72 units = ~3.6d DOI (CRITICAL)
        add_series("FAC-002", "MED-001", 8, 2)    # ~8/day
        add_series("FAC-003", "MED-001", 10, 2)   # ~10/day -> 1160 units = huge safe surplus
        # FAC-004 + MED-001 intentionally omitted -> no_data

        # MED-002 Insulin
        add_series("FAC-001", "MED-002", 9, 2)
        add_series("FAC-002", "MED-002", 11, 2)   # 45 units = ~4.1d DOI (CRITICAL)
        add_series("FAC-003", "MED-002", 4, 1)    # 600 units -> safe surplus + 22d near-expiry lot

        # MED-003 Epinephrine (Network-wide deficit)
        add_series("FAC-001", "MED-003", 12, 2)   # 28 units = ~2.3d DOI
        add_series("FAC-002", "MED-003", 7, 1)    # 18 units = ~2.5d DOI
        add_series("FAC-003", "MED-003", 14, 2)   # 65 units = ~4.6d DOI (no safe surplus)

        # MED-004 Amoxicillin (missing gaps + explicit zero days at FAC-002)
        add_series("FAC-001", "MED-004", 55, 8)
        add_series("FAC-002", "MED-004", 24, 5, skip_mod=4, zero_days={3, 9, 17, 25, 34, 41})
        add_series("FAC-003", "MED-004", 40, 6)

        # MED-005 Oxytocin (2 recent spikes at FAC-001)
        add_series("FAC-001", "MED-005", 10, 2, spike_days={2: 52, 6: 48})
        add_series("FAC-002", "MED-005", 8, 2)
        add_series("FAC-003", "MED-005", 6, 1)

        # MED-006 Paracetamol (actual_zero_demand at FAC-002; sparse <14d at FAC-004)
        add_series("FAC-001", "MED-006", 80, 12)
        add_series("FAC-002", "MED-006", 0, 0, zero_days=set(range(60)))  # Actual zero consumption
        add_series("FAC-004", "MED-006", 18, 3, days=9)                   # Sparse (<14 observed days)

        conn.executemany(
            """
            INSERT INTO consumption_history (facility_id, medicine_id, consumption_date, units_consumed)
            VALUES (?, ?, ?, ?)
            """,
            consumption_rows,
        )

        # Pre-seed 1 active in-transit redistribution order + custody event + transfer_out movement
        conn.execute(
            """
            INSERT INTO redistribution_orders (
                id, source_facility_id, target_facility_id, medicine_id,
                source_batch_id, destination_batch_id, quantity, distance_km,
                estimated_transit_days, estimated_savings_usd, is_manual_override,
                donor_min_protected_qty, override_reason, excess_evidence_note,
                proposed_by, approved_by, status, physical_location,
                inspection_passed, inspection_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ORD-SEED-001",
                "FAC-003",
                "FAC-002",
                "MED-005",
                "BAT-5003",
                None,
                40,
                48.9,
                0.62,
                168.0,
                0,
                None,
                None,
                None,
                "auto-planner",
                "ops-coordinator",
                "in_transit",
                "in_transit_outbound",
                None,
                None,
                now_str,
                now_str,
            ),
        )
        conn.execute(
            """
            INSERT INTO custody_events (
                id, transfer_id, batch_id, medicine_id, quantity, custody_state,
                physical_location, responsible_custodian, event_notes, actor, event_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "CUST-SEED-001",
                "ORD-SEED-001",
                "BAT-5003",
                "MED-005",
                40,
                "in_transit_outbound",
                "Cold-Chain Van #CC-07 — Route I-580 West",
                "MedLogix Cold Carrier #CC-07",
                "Dispatched from East Valley Regional Depot to Northside Community Clinic",
                "ops-coordinator",
                now_str,
            ),
        )
        conn.execute(
            """
            INSERT INTO inventory_movements (
                id, facility_id, medicine_id, batch_id, movement_type,
                quantity_delta, balance_after, reference_id, reason, actor, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "MOV-SEED-TR01",
                "FAC-003",
                "MED-005",
                "BAT-5003",
                "transfer_out",
                -40,
                520,
                "ORD-SEED-001",
                "Dispatched outbound cold-chain transfer ORD-SEED-001",
                "ops-coordinator",
                now_str,
            ),
        )

        # Pre-seed 1 quarantined lot + quarantine_events ('created')
        conn.execute(
            """
            INSERT INTO quarantined_inventory (
                id, facility_id, medicine_id, batch_id, lot_number, expiry_date,
                quantity, quarantine_location, reason, source_transfer_id, status,
                resolution_note, disposal_method, resolved_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "QUAR-SEED-001",
                "FAC-001",
                "MED-002",
                "BAT-2001",
                "LOT-INS-201Q",
                d_str(45),
                12,
                "Central General — Quarantine Cage B",
                "Temperature excursion alert (9.4C) on returned cold-chain tote; pending QA reinspection",
                None,
                "quarantined",
                None,
                None,
                None,
                now_str,
                now_str,
            ),
        )
        conn.execute(
            """
            INSERT INTO quarantine_events (
                id, quarantine_id, event_type, quantity, reason, actor, event_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "QEVT-SEED-001",
                "QUAR-SEED-001",
                "created",
                12,
                "Temperature excursion alert (9.4C) on returned cold-chain tote; pending QA reinspection",
                "ops-coordinator",
                now_str,
            ),
        )

        # Pre-seed 1 open procurement order for Epinephrine at FAC-002
        conn.execute(
            """
            INSERT INTO procurement_orders (
                id, facility_id, medicine_id, recommended_qty, estimated_cost_usd,
                urgency, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "PO-SEED-001",
                "FAC-002",
                "MED-003",
                120,
                810.0,
                "critical",
                "ordered",
                now_str,
                now_str,
            ),
        )

    return True
